import re
from urllib.parse import urlparse, urljoin, urlunparse

class Helpers:
    """Набор статических хелперов для работы с проектом."""

    @staticmethod
    def normalize_url(url: str, base: str = None, strip_query: bool = False) -> str:
        """
        Нормализация URL в форму которую использует краулер.

        Этот метод:
        - Разрешает относительный ссылки относительно ``base``
        - Добавляет схему (http, https), если она отсутствует
        - Удаляет стандартные порты (80, 443)
        - Сворачивает повторяющиеся косые черты в пути
        - Улаяет query параметры при включеном ``strip_query`` флаге

        Args:
            url: Ссылка которую нужно нормализировать.
            base: Базовый URL, используется для разрешения относительных ссылок.
            strip_query: Следует ли удалять query параметры из результата.

        Returns:
            Нормализированная абсолютная URL строка.
        """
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

    @staticmethod
    def strip_www(netloc: str) -> str:
        """
        Удаляет www. префикс из имени хоста, если он присутствует.

        Args:
            netloc: Часть хоста в пропарсенном URL-адресе.

        Returns:
            Имя хоста без ``www.`` префикса, или оригинальную строку если префикс не найден.
        """
        return netloc[4:] if netloc.startswith("www.") else netloc

    @staticmethod
    def is_within_start_scope(url: str, start_url: str) -> bool:
        """
        Проверяет принадлежит ли URL-адрес к той же области сканирования что и начальный URL-адрес.

        Сравнение игнорирует префикс ``www.`` в именах хостов и рассматривает дочерние пути начального URL-адреса как находящиеся в пределах области сканирования.

        Args:
            url: URL-адрес для проверки.
            start_url: Корневой URL-адрес, определяющий разрешенную область сканирования.

        Returns:
            ``True``, если проверяемый URL указывает на то же поддерево хостов и путей, что и ``start_url``, иначе ``False``.
        """
        candidate = urlparse(url)
        start = urlparse(start_url)

        if Helpers.strip_www(candidate.netloc) != Helpers.strip_www(start.netloc):
            return False

        start_path = re.sub(r"/+", "/", start.path or "/").rstrip("/") or "/"
        candidate_path = re.sub(r"/+", "/", candidate.path or "/").rstrip("/") or "/"

        if start_path == "/":
            return True

        return candidate_path == start_path or candidate_path.startswith(start_path + "/")

    @staticmethod
    def path_depth(url: str) -> int:
        """
        Считает количество непустых сегментов пути в URL-адресе.

        Args:
            url: URL-адрес, глубину которого необходимо измерить.

        Returns:
            Количество компонентов пути после разделения URL-пути по ``/``.
        """
        return len([s for s in urlparse(url).path.split("/") if s])

    def __find_or_create(children, url):
            """
            Возвращает дочерний узел для URL-адреса или создает его.

            Args:
                children: Изменяемый список дочерних узлов для текущего уровня дерева.
                url: URL-адрес представленный дочерним узлом.

            Returns:
                Словарь существующих или новосозданных узлов для заданного URL-адреса. 
            """
            for node in children:
                if node["url"] == url:
                    return node
            node = {"url": url, "children": []}
            children.append(node)
            return node

    @staticmethod
    def build_tree(urls, base_url):
        """
        Строит струкутуру дерева из URL-ссылок.

        Финальное дерево стартует в хоста из ``base_url`` и добавляет по одной ветви за каждый уникальный префикс, найденный в ``urls``.

        Args:
            urls: Словарь URL-адресов, собранных через краулер.
            base_url: Базовый URL-адрес используемый для определения начала ветвей дерева.

        Returns:
            Дерево на основе словаря с ``url`` и ``children`` ключами в каждой ветви.
        """
        parsed = urlparse(base_url)
        base_root = f"{parsed.scheme}://{parsed.netloc}"
        unique = sorted({u.rstrip("/") for u in urls}, key=Helpers.path_depth)

        root = {"url": base_root, "children": []}

        for u in unique:
            p = urlparse(u)
            segs = [s for s in p.path.split("/") if s]
            curr = root["children"]
            prefix = base_root
            for seg in segs:
                prefix += "/" + seg
                node = Helpers.__find_or_create(curr, prefix)
                curr = node["children"]

        return root
