import asyncio
import logging
import os
import threading
import re
from urllib.parse import urlparse, urljoin, urlunparse

from fastapi import FastAPI, WebSocket, WebSocketDisconnect, Request
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from playwright.async_api import async_playwright

# -------------------- Logging --------------------
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger("crawler")


# -------------------- URL Utilities --------------------
def normalize_url(url: str, base: str = None, strip_query: bool = False) -> str:
    url = url.strip()
    if base:
        url = urljoin(base, url)
    elif url.startswith("//"):
        url = "http:" + url
    elif not urlparse(url).scheme:
        url = "http://" + url
    parsed = urlparse(url)
    scheme = (parsed.scheme or "http").lower()
    netloc = parsed.netloc.lower()
    netloc = re.sub(r":(80|443)$", "", netloc)
    path = parsed.path or "/"
    path = re.sub(r"/+", "/", path)
    query = "" if strip_query else parsed.query
    normalized = urlunparse((scheme, netloc, path.rstrip("/") or "/", "", query, ""))
    if normalized.endswith("/") and urlparse(normalized).path != "/":
        normalized = normalized.rstrip("/")
    return normalized


def strip_www(netloc: str) -> str:
    return netloc[4:] if netloc.startswith("www.") else netloc


def is_within_start_scope(url: str, start_url: str) -> bool:
    candidate = urlparse(url)
    start = urlparse(start_url)

    if strip_www(candidate.netloc) != strip_www(start.netloc):
        return False

    start_path = re.sub(r"/+", "/", start.path or "/").rstrip("/") or "/"
    candidate_path = re.sub(r"/+", "/", candidate.path or "/").rstrip("/") or "/"

    if start_path == "/":
        return True

    return candidate_path == start_path or candidate_path.startswith(start_path + "/")


def path_depth(u: str) -> int:
    return len([s for s in urlparse(u).path.split("/") if s])


def build_tree(urls, base_url):
    parsed = urlparse(base_url)
    base_root = f"{parsed.scheme}://{parsed.netloc}"
    unique = sorted({u.rstrip("/") for u in urls}, key=path_depth)

    root = {"url": base_root, "children": []}

    def find_or_create(children, url):
        for node in children:
            if node["url"] == url:
                return node
        node = {"url": url, "children": []}
        children.append(node)
        return node

    for u in unique:
        p = urlparse(u)
        segs = [s for s in p.path.split("/") if s]
        curr = root["children"]
        prefix = base_root
        for seg in segs:
            prefix += "/" + seg
            node = find_or_create(curr, prefix)
            curr = node["children"]

    return root


# -------------------- Playwright Crawler --------------------
class PWAsyncCrawler:
    def __init__(
        self,
        start_url: str,
        max_workers: int = 8,
        max_depth: int | None = None,
        max_pages: int | None = None,
        timeout: int = 15,
        delay: float = 0.0,
        strip_query: bool = False,
        same_domain_only: bool = True,
        headless: bool = True,
        ws: WebSocket | None = None,
    ):
        self.start_url = start_url.rstrip("/")
        self.max_workers = max(1, max_workers)
        self.max_depth = max_depth
        self.max_pages = max_pages if max_pages and max_pages > 0 else None
        self.timeout = max(1, timeout)
        self.delay = max(0.0, delay)
        self.strip_query = strip_query
        self.same_domain_only = same_domain_only
        self.headless = headless
        self.ws = ws

        self.visited: set[str] = set()
        self.visited_lock = asyncio.Lock()
        self._stop_flag = threading.Event()
        self._finished_event = asyncio.Event()
        self._queue: asyncio.Queue | None = None
        self._worker_resize_queue: asyncio.Queue[int] | None = None

    async def _send_ws(self, payload: dict):
        if not self.ws:
            return
        try:
            await self.ws.send_json(payload)
        except Exception as e:
            logger.warning(f"Failed to send WS message: {e}")

    def request_stop(self):
        logger.warning("Stop requested")
        self._stop_flag.set()
        if self._queue:
            drained = 0
            while True:
                try:
                    self._queue.get_nowait()
                    self._queue.task_done()
                    drained += 1
                except asyncio.QueueEmpty:
                    break
            if drained:
                logger.warning("Pending crawler queue cleared: %s items", drained)

    async def update_settings(self, data: dict):
        old_workers = self.max_workers
        self.max_workers = max(1, int(data.get("max_workers", self.max_workers)))
        self.max_depth = data.get("max_depth", self.max_depth)
        self.max_pages = data.get("max_pages", self.max_pages)
        self.max_pages = self.max_pages if self.max_pages and self.max_pages > 0 else None
        self.timeout = max(1, int(data.get("timeout", self.timeout)))
        self.delay = max(0.0, float(data.get("delay", self.delay)))
        self.same_domain_only = bool(data.get("same_domain_only", self.same_domain_only))

        workers_delta = self.max_workers - old_workers
        if workers_delta and self._worker_resize_queue:
            await self._worker_resize_queue.put(workers_delta)

        logger.info(
            "Crawler settings updated: workers=%s depth=%s max_pages=%s timeout=%s delay=%s same_domain=%s",
            self.max_workers,
            self.max_depth,
            self.max_pages,
            self.timeout,
            self.delay,
            self.same_domain_only,
        )
        await self._send_ws({
            "type": "settings",
            "message": f"Settings updated. Workers: {old_workers} -> {self.max_workers}",
            "settings": {
                "max_workers": self.max_workers,
                "max_depth": self.max_depth,
                "max_pages": self.max_pages,
                "timeout": self.timeout,
                "delay": self.delay,
                "same_domain_only": self.same_domain_only,
            },
        })

    async def _gather_links(self, page, base_url: str) -> set[str]:
        js = """
        (base) => {
            const out = new Set();
            document.querySelectorAll('a[href], area[href], iframe[src]').forEach(el => {
                const v = el.getAttribute('href') || el.getAttribute('src');
                if (!v) return;
                try { out.add(new URL(v, base).href); } catch(e){}
            });
            return Array.from(out);
        }
        """
        try:
            return set(await page.evaluate(js, base_url))
        except Exception as e:
            logger.error(f"Link extraction failed on {base_url}: {e}")
            return set()

    async def _crawl_async(self):
        start_norm = normalize_url(self.start_url, strip_query=self.strip_query)
        start_domain = strip_www(urlparse(start_norm).netloc)
        logger.info(
            "Crawler started: url=%s workers=%s depth=%s max_pages=%s timeout=%s delay=%s same_domain=%s headless=%s",
            start_norm,
            self.max_workers,
            self.max_depth,
            self.max_pages,
            self.timeout,
            self.delay,
            self.same_domain_only,
            self.headless,
        )

        q = asyncio.Queue()
        self._queue = q
        await q.put((start_norm, 0))
        async with self.visited_lock:
            self.visited.add(start_norm)

        async with async_playwright() as p:
            self._worker_resize_queue = asyncio.Queue()
            browser_headless = self.headless
            if not browser_headless and not os.environ.get("DISPLAY"):
                browser_headless = True
                logger.warning("Headed browser requested without DISPLAY; falling back to headless mode")
                await self._send_ws({
                    "type": "warning",
                    "message": "Headed browser is unavailable in this environment. Using headless mode.",
                })

            browser = await p.chromium.launch(
                headless=browser_headless,
                args=[
                    "--disable-dev-shm-usage",
                    "--no-sandbox",
                    "--disable-gpu",
                ],
            )

            SKIP_EXTENSIONS = (
                ".jpg", ".jpeg", ".png", ".gif", ".svg", ".webp", ".css", ".js",
                ".ico", ".woff", ".woff2", ".ttf", ".eot", ".pdf", ".zip", ".rar",
                ".7z", ".mp4", ".avi", ".mov", ".mkv", ".webm", ".mp3", ".wav", ".ogg",
            )

            async def is_valid(url: str) -> bool:
                if not url:
                    return False
                low = url.lower()
                if low.startswith(("mailto:", "tel:", "javascript:", "data:")):
                    return False
                if "<" in url or "%3c" in low:
                    return False
                parsed = urlparse(url)
                if parsed.scheme not in ("http", "https"):
                    return False
                if not is_within_start_scope(url, start_norm):
                    return False
                if self.same_domain_only and strip_www(parsed.netloc) != start_domain:
                    return False
                if any(parsed.path.lower().endswith(ext) for ext in SKIP_EXTENSIONS):
                    return False
                return bool(parsed.netloc)

            async def worker(worker_id: int):
                context = await browser.new_context(
                    ignore_https_errors=True,
                    viewport={"width": 1920, "height": 1080},
                )
                await context.route(
                    "**/*",
                    lambda route, request: (
                        route.abort()
                        if request.resource_type in ("image", "media", "font", "stylesheet")
                        else route.continue_()
                    ),
                )

                while True:
                    try:
                        item = await asyncio.wait_for(q.get(), timeout=5)
                        if item is None:
                            q.task_done()
                            break
                    except asyncio.TimeoutError:
                        continue

                    url, depth = item
                    try:
                        if self._stop_flag.is_set():
                            continue

                        page = await context.new_page()
                        try:
                            try:
                                await page.goto(url, wait_until="domcontentloaded", timeout=self.timeout * 1000)
                                try:
                                    await page.wait_for_load_state("networkidle", timeout=self.timeout * 1000)
                                except Exception as e:
                                    logger.warning(f"Network idle timeout on {url}: {e}")
                                links = await self._gather_links(page, url)
                            except Exception as e:
                                logger.error(f"Load error {url}: {e}")
                                links = set()
                        finally:
                            await page.close()

                        new_links = []
                        page_limit_reached = False
                        for link in links:
                            try:
                                norm = normalize_url(link, base=url, strip_query=self.strip_query)
                            except Exception:
                                continue
                            if not await is_valid(norm):
                                continue
                            async with self.visited_lock:
                                if norm in self.visited:
                                    continue
                                if self.max_pages and len(self.visited) >= self.max_pages:
                                    page_limit_reached = True
                                    break
                                self.visited.add(norm)
                                new_links.append(norm)

                        if self.max_depth is None or depth < self.max_depth:
                            for nl in new_links:
                                await q.put((nl, depth + 1))

                        await self._send_ws({
                            "type": "progress",
                            "url": url,
                            "count": len(self.visited),
                            "flat_urls": list(self.visited),
                        })

                        logger.info(
                            "Worker-%s: %s | depth=%s links=%s new=%s visited=%s queue=%s limit_reached=%s",
                            worker_id,
                            url,
                            depth,
                            len(links),
                            len(new_links),
                            len(self.visited),
                            q.qsize(),
                            page_limit_reached,
                        )
                        if self.delay:
                            await asyncio.sleep(self.delay)
                    finally:
                        q.task_done()

                await context.close()

            workers: list[asyncio.Task] = []
            next_worker_id = 0

            async def add_workers(count: int):
                nonlocal next_worker_id
                for _ in range(count):
                    worker_id = next_worker_id
                    next_worker_id += 1
                    workers.append(asyncio.create_task(worker(worker_id)))
                logger.info("Worker pool increased by %s, total created=%s", count, len(workers))

            async def resize_workers():
                while True:
                    delta = await self._worker_resize_queue.get()
                    if delta == 0:
                        break
                    if delta > 0:
                        await add_workers(delta)
                    else:
                        for _ in range(abs(delta)):
                            await q.put(None)
                        logger.info("Worker pool decrease requested by %s", abs(delta))

            await add_workers(self.max_workers)
            resize_task = asyncio.create_task(resize_workers())
            await q.join()
            await self._worker_resize_queue.put(0)
            await resize_task

            # Оповещаем всех воркеров об окончании
            for _ in workers:
                await q.put(None)

            await asyncio.gather(*workers)
            await browser.close()
            await self._send_ws({
                "type": "done",
                "flat_urls": list(self.visited)
            })
            self._finished_event.set()
            logger.info("Crawler finished!")
            self._queue = None
            self._worker_resize_queue = None

    async def run(self):
        try:
            await self._crawl_async()
        except Exception as e:
            logger.exception("Crawler failed")
            await self._send_ws({
                "type": "error",
                "message": str(e),
            })
        finally:
            self._finished_event.set()

    async def wait_finished(self):
        await self._finished_event.wait()


# -------------------- FastAPI --------------------
app = FastAPI()
templates = Jinja2Templates(directory="templates")
app.mount("/static", StaticFiles(directory="static"), name="static")

current_crawler: PWAsyncCrawler | None = None


@app.get("/", response_class=HTMLResponse)
async def index(request: Request):
    return templates.TemplateResponse("index.html", {"request": request})


@app.websocket("/ws")
async def ws_endpoint(ws: WebSocket):
    await ws.accept()
    global current_crawler

    try:
        while True:
            msg = await ws.receive_json()
            if msg["action"] == "start":
                data = msg["data"]
                crawler = PWAsyncCrawler(
                    start_url=data["start_url"],
                    max_workers=data["max_workers"],
                    max_depth=data["max_depth"],
                    max_pages=data["max_pages"],
                    timeout=data["timeout"],
                    delay=data["delay"],
                    same_domain_only=data["same_domain_only"],
                    headless=data["headless"],
                    ws=ws,
                )
                current_crawler = crawler
                asyncio.create_task(crawler.run())

            elif msg["action"] == "stop" and current_crawler:
                current_crawler.request_stop()

            elif msg["action"] == "update_settings" and current_crawler:
                await current_crawler.update_settings(msg["data"])

    except WebSocketDisconnect:
        logger.warning("WebSocket disconnected; emergency crawler stop requested")
        if current_crawler:
            current_crawler.ws = None
            current_crawler.request_stop()
    except Exception as e:
        logger.error(f"WS error: {e}")
        if current_crawler:
            current_crawler.ws = None
            current_crawler.request_stop()


@app.get("/export/json")
async def export_json():
    if not current_crawler or not current_crawler.visited:
        return JSONResponse({"error": "No data"}, status_code=404)

    return JSONResponse({
        "start_url": current_crawler.start_url,
        "visited": sorted(current_crawler.visited),
        "tree": build_tree(current_crawler.visited, current_crawler.start_url),
        "total": len(current_crawler.visited),
    })
