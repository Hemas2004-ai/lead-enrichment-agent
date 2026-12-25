"""Headless crawling and token-efficient content extraction."""
import logging
import re
from dataclasses import dataclass, field
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup
from markdownify import markdownify
from playwright.sync_api import Browser, Error as PlaywrightError

log = logging.getLogger(__name__)

# Ordered by priority: people pages matter most.
KEYWORDS = ("team", "about", "company", "leadership", "contact", "pricing")
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
BAD_SUFFIXES = (".png", ".jpg", ".jpeg", ".svg", ".webp", ".gif", ".js", ".css")
BLOCK_MARKERS = ("just a moment", "attention required", "access denied", "verify you are human")
MAX_PAGES = 5
CHARS_PER_PAGE = 3000
CHARS_PEOPLE_PAGE = 6000  # leadership often sits far down these pages
SKIP = ("career", "job", "press", "blog", "news", "legal", "customer", "solutions")


@dataclass
class CrawlResult:
    pages: dict[str, str] = field(default_factory=dict)
    emails: set[str] = field(default_factory=set)
    linkedin_urls: set[str] = field(default_factory=set)
    errors: list[str] = field(default_factory=list)


def find_emails(text: str) -> set[str]:
    text = re.sub(r"\\u[0-9a-fA-F]{4}", " ", text)  # escaped markup inside page scripts
    found = {e.lower().rstrip(".") for e in EMAIL_RE.findall(text)}
    return {e for e in found
            if not e.endswith(BAD_SUFFIXES)
            and not e.split("@")[1].startswith(("example.", "sentry", "domain."))}


def clean_html(html: str) -> str:
    """Turn HTML into compact markdown, keeping only LinkedIn link targets."""
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["script", "style", "svg", "noscript", "iframe", "form",
                     "nav", "footer", "img", "video"]):
        tag.decompose()
    for a in soup.find_all("a"):
        if "linkedin.com/" not in a.get("href", ""):
            a.unwrap()
    text = markdownify(str(soup.body or soup), heading_style="ATX")
    lines = (line.strip() for line in text.splitlines())
    return "\n".join(dict.fromkeys(l for l in lines if l))  # drop repeated lines


def rank_links(base_url: str, html: str) -> list[str]:
    """Return same-site subpages matching KEYWORDS, best first."""
    host = urlparse(base_url).netloc.removeprefix("www.")
    ranked: dict[str, tuple[int, int]] = {}
    for a in BeautifulSoup(html, "html.parser").find_all("a", href=True):
        url = urljoin(base_url, a["href"]).split("#")[0].split("?")[0].rstrip("/")
        parsed = urlparse(url)
        if parsed.scheme not in ("http", "https") or parsed.netloc.removeprefix("www.") != host:
            continue
        path = parsed.path.lower()
        if any(word in path for word in SKIP):
            continue
        for priority, keyword in enumerate(KEYWORDS):
            if keyword in path:
                ranked[url] = (priority, len(path))
                break
    return sorted(ranked, key=ranked.__getitem__)


def _fetch(browser: Browser, url: str, result: CrawlResult) -> tuple[str, str] | None:
    """Return (final_url, html), or None after recording why it failed."""
    page = browser.new_page()
    try:
        response = page.goto(url, wait_until="domcontentloaded", timeout=30_000)
        try:
            page.wait_for_load_state("networkidle", timeout=5_000)
        except PlaywrightError:
            pass  # some sites never go idle; use what has rendered
        if response and response.status >= 400:
            result.errors.append(f"{url}: HTTP {response.status}")
            return None
        if any(m in page.title().lower() for m in BLOCK_MARKERS):
            result.errors.append(f"{url}: blocked by bot protection")
            return None
        return page.url, page.content()
    except PlaywrightError as exc:
        result.errors.append(f"{url}: {str(exc).splitlines()[0]}")
        return None
    finally:
        page.close()


def crawl(browser: Browser, domain: str) -> CrawlResult:
    result = CrawlResult()
    base = domain if "://" in domain else f"https://{domain}"
    home = _fetch(browser, base, result)
    if home:
        base = home[0]
        queue = rank_links(*home)
    else:
        queue = []
    # Guess common paths too, in case links are hidden or the homepage failed.
    guesses = [urljoin(base, f"/{p}") for p in ("about", "company", "contact", "pricing")]
    queue = list(dict.fromkeys(queue + guesses))

    fetched = [home] if home else []
    for url in queue[: MAX_PAGES * 3]:
        if len(fetched) >= MAX_PAGES:
            break
        if page := _fetch(browser, url, result):
            if page[0].rstrip("/") not in {f[0].rstrip("/") for f in fetched}:
                fetched.append(page)

    for url, html in fetched:
        log.info("Fetched %s", url)
        people = any(k in urlparse(url).path.lower() for k in KEYWORDS[:4])
        result.pages[url] = clean_html(html)[:CHARS_PEOPLE_PAGE if people else CHARS_PER_PAGE]
        result.emails |= find_emails(html)
        for a in BeautifulSoup(html, "html.parser").find_all("a", href=True):
            if "linkedin.com/" in a["href"]:
                result.linkedin_urls.add(a["href"])
    return result
