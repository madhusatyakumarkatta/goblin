"""Web fetching, SSRF protection, robots.txt checking, and HTML parsing tools."""

from __future__ import annotations

import ipaddress
import re
import socket
from dataclasses import asdict, dataclass
from typing import Any
from urllib.parse import urljoin, urlparse
from urllib.robotparser import RobotFileParser

import httpx
from lxml import html as lxml_html

MAX_RESPONSE_BYTES = 2 * 1024 * 1024  # 2 MB cap per page
MAX_REDIRECTS = 5
MAX_LINKS = 100
IGNORED_TAGS = ("script", "style", "noscript", "svg", "iframe", "template")
BLOCK_TAGS = ("p", "div", "li", "h1", "h2", "h3", "h4", "h5", "h6", "tr", "br", "section", "article")
ALLOWED_CONTENT_TYPES = ("text/html", "application/xhtml+xml", "text/plain")


@dataclass
class ScrapedPage:
    url: str
    status_code: int
    title: str
    description: str
    headings: list[dict[str, str]]
    text: str
    links: list[dict[str, str]]
    source: str = "httpx"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _is_disallowed_ip(ip_str: str) -> bool:
    """Return True for loopback, private, link-local, multicast, reserved, or unspecified IPs."""
    ip = ipaddress.ip_address(ip_str)
    # Handle IPv4-mapped IPv6 addresses (e.g. ::ffff:127.0.0.1)
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        ip = ip.ipv4_mapped
    return (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
    )


def validate_url(url: str, allow_private: bool = False) -> str:
    """Validate URL scheme, structure, and (by default) block internal/private hosts (SSRF guard)."""
    cleaned = url.strip()
    if any(ch in cleaned for ch in ("\r", "\n", "\t", "\x00")):
        raise ValueError(f"URL contains illegal control characters: {url!r}")

    parsed = urlparse(cleaned)
    if parsed.scheme not in ("http", "https") or not parsed.netloc or not parsed.hostname:
        raise ValueError(f"Only valid http:// or https:// URLs are supported, got: {url!r}")
    if parsed.username or parsed.password:
        raise ValueError("URLs with embedded credentials are not allowed.")

    if not allow_private:
        host = parsed.hostname.strip().lower()
        if host in ("localhost", "localhost.localdomain") or host.endswith(".local"):
            raise ValueError(f"Blocked local/internal host (SSRF protection): {host!r}")
        try:
            addr_info = socket.getaddrinfo(host, parsed.port or (443 if parsed.scheme == "https" else 80), type=socket.SOCK_STREAM)
        except socket.gaierror as exc:
            raise ValueError(f"Could not resolve hostname {host!r}: {exc}") from exc

        resolved_ips = {entry[4][0] for entry in addr_info if entry[4]}
        if not resolved_ips:
            raise ValueError(f"Hostname resolved to no IP addresses: {host!r}")
        for ip_str in resolved_ips:
            if _is_disallowed_ip(ip_str):
                raise ValueError(
                    f"Blocked private/internal IP {ip_str} for host {host!r} (SSRF protection)."
                )

    return cleaned


def _get_with_safe_redirects(
    client: httpx.Client,
    url: str,
    headers: dict[str, str],
    allow_private: bool = False,
) -> tuple[httpx.Response, bytes, str]:
    """Perform a GET request, validating every redirect hop against SSRF rules."""
    current_url = validate_url(url, allow_private=allow_private)
    for _ in range(MAX_REDIRECTS + 1):
        with client.stream("GET", current_url, headers=headers, follow_redirects=False) as resp:
            if resp.is_redirect and "location" in resp.headers:
                next_url = urljoin(current_url, resp.headers["location"])
                current_url = validate_url(next_url, allow_private=allow_private)
                continue

            resp.raise_for_status()
            content_type = resp.headers.get("content-type", "").split(";", 1)[0].strip().lower()
            if content_type and content_type not in ALLOWED_CONTENT_TYPES:
                raise ValueError(f"Unsupported Content-Type {content_type!r} (expected HTML or text).")

            chunks: list[bytes] = []
            total = 0
            for chunk in resp.iter_bytes():
                remaining = MAX_RESPONSE_BYTES - total
                if remaining <= 0:
                    break
                if len(chunk) > remaining:
                    chunks.append(chunk[:remaining])
                    break
                chunks.append(chunk)
                total += len(chunk)
            return resp, b"".join(chunks), str(resp.url)

    raise ValueError(f"Too many redirects (>{MAX_REDIRECTS}) fetching {url!r}")


def is_allowed_by_robots(
    url: str,
    user_agent: str,
    timeout: float = 10.0,
    allow_private: bool = False,
) -> bool:
    """Return True if robots.txt allows fetching the URL (or if robots.txt is unavailable)."""
    parsed = urlparse(url)
    robots_url = f"{parsed.scheme}://{parsed.netloc}/robots.txt"
    try:
        robots_url = validate_url(robots_url, allow_private=allow_private)
        with httpx.Client(timeout=timeout, follow_redirects=False) as client:
            resp = client.get(robots_url, headers={"User-Agent": user_agent})
            if resp.status_code >= 300:
                return True
            rp = RobotFileParser()
            rp.parse(resp.text.splitlines())
            return rp.can_fetch(user_agent, url)
    except (httpx.HTTPError, ValueError):
        return True


def _clean_whitespace(text: str) -> str:
    lines = [re.sub(r"[ \t]+", " ", line).strip() for line in text.splitlines()]
    return "\n".join(line for line in lines if line)


def parse_html(raw_html: str, base_url: str, status_code: int = 200) -> ScrapedPage:
    """Parse raw HTML into structured title, description, headings, text, and links."""
    if not raw_html.strip():
        return ScrapedPage(
            url=base_url,
            status_code=status_code,
            title="",
            description="",
            headings=[],
            text="",
            links=[],
        )

    parser = lxml_html.HTMLParser(recover=True)
    doc = lxml_html.fromstring(raw_html, parser=parser)

    title_nodes = doc.xpath("//title/text()")
    title = _clean_whitespace(title_nodes[0]) if title_nodes else ""

    desc_nodes = doc.xpath(
        "//meta[translate(@name,'DESCRIPTION','description')='description']/@content"
    )
    description = _clean_whitespace(desc_nodes[0]) if desc_nodes else ""

    headings: list[dict[str, str]] = []
    for node in doc.xpath("//h1 | //h2 | //h3"):
        heading_text = _clean_whitespace(" ".join(node.itertext()))
        if heading_text:
            headings.append({"level": node.tag.lower(), "text": heading_text})

    # Extract links before dropping tags so nav links remain discoverable if needed.
    links: list[dict[str, str]] = []
    seen_urls: set[str] = set()
    for a in doc.xpath("//a[@href]"):
        href = (a.get("href") or "").strip()
        if not href or href.startswith(("#", "mailto:", "javascript:", "tel:")):
            continue
        abs_url = urljoin(base_url, href)
        parsed = urlparse(abs_url)
        if parsed.scheme not in ("http", "https") or parsed.username or parsed.password:
            continue
        if abs_url in seen_urls:
            continue
        seen_urls.add(abs_url)
        label = _clean_whitespace(" ".join(a.itertext()))
        links.append({"text": label[:120], "url": abs_url})
        if len(links) >= MAX_LINKS:
            break

    # Remove non-content elements prior to text extraction.
    for el in doc.xpath(" | ".join(f"//{tag}" for tag in IGNORED_TAGS)):
        if el.getparent() is not None:
            el.drop_tree()

    # Add newlines after block elements for readable output.
    for el in doc.iter(*BLOCK_TAGS):
        el.tail = "\n" + (el.tail or "")

    body = doc.find("body")
    text_root = body if body is not None else doc
    text = _clean_whitespace("".join(text_root.itertext()))

    return ScrapedPage(
        url=base_url,
        status_code=status_code,
        title=title,
        description=description,
        headings=headings,
        text=text,
        links=links,
    )


def fetch_page(
    url: str,
    user_agent: str,
    timeout: float = 15.0,
    respect_robots: bool = True,
    allow_private: bool = False,
) -> ScrapedPage:
    """Fetch a static HTML page with httpx (SSRF-safe redirects) and parse it."""
    url = validate_url(url, allow_private=allow_private)
    if respect_robots and not is_allowed_by_robots(
        url, user_agent, timeout=min(timeout, 10.0), allow_private=allow_private
    ):
        raise PermissionError(f"Blocked by robots.txt for User-Agent {user_agent!r}: {url}")

    headers = {
        "User-Agent": user_agent,
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9",
    }

    with httpx.Client(timeout=timeout, follow_redirects=False) as client:
        resp, content_bytes, final_url = _get_with_safe_redirects(
            client, url, headers=headers, allow_private=allow_private
        )
        encoding = resp.encoding or "utf-8"
        raw_html = content_bytes.decode(encoding, errors="replace")
        status_code = resp.status_code

    return parse_html(raw_html, base_url=final_url, status_code=status_code)


def fetch_js_page_firecrawl(
    url: str,
    api_key: str,
    timeout: float = 30.0,
) -> ScrapedPage:
    """Optional Firecrawl API scraper for JavaScript-rendered or hard-to-scrape sites."""
    if not api_key:
        raise RuntimeError(
            "FIRECRAWL_API_KEY is not set. Add it to .env to scrape JS-rendered pages via Firecrawl."
        )
    # Never allow private/internal URLs to be forwarded to a remote scraping API.
    url = validate_url(url, allow_private=False)

    with httpx.Client(timeout=timeout) as client:
        resp = client.post(
            "https://api.firecrawl.dev/v1/scrape",
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            json={"url": url, "formats": ["markdown", "links"]},
        )
        resp.raise_for_status()
        payload = resp.json()

    data = payload.get("data") or {}
    metadata = data.get("metadata") or {}
    raw_links = data.get("links") or []
    links = [{"text": "", "url": link} for link in raw_links[:MAX_LINKS] if isinstance(link, str)]

    return ScrapedPage(
        url=metadata.get("sourceURL") or url,
        status_code=int(metadata.get("statusCode") or 200),
        title=str(metadata.get("title") or ""),
        description=str(metadata.get("description") or ""),
        headings=[],
        text=str(data.get("markdown") or ""),
        links=links,
        source="firecrawl",
    )
