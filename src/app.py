import asyncio
import logging

from fastapi import FastAPI, WebSocket, WebSocketDisconnect, Request
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from playwright.async_api import async_playwright

from modules.helpers import Helpers
from modules.playwright import PWAsyncCrawler

# -------------------- Logging --------------------
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger("crawler")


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
        "tree": Helpers.build_tree(current_crawler.visited, current_crawler.start_url),
        "total": len(current_crawler.visited),
    })
