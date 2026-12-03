"""
Open-Source Niche Business Parser (VK public pages / 2GIS CSV / DuckDuckGo HTML)
Finds businesses without a standalone website, extracts contacts, and feeds them
directly into parser_and_demo.py to build GitHub Pages micro-demos.
Zero external dependencies.
"""

from __future__ import annotations

import argparse
import html as html_lib
import json
import re
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

import parser_and_demo as pnd

TITLE_RE = re.compile(r"<title>(.*?)</title>", re.IGNORECASE | re.DOTALL)
DDG_LINK_RE = re.compile(
    r'class="result__a"[^>]*href="(?P<url>[^"]+)"[^>]*>(?P<title>.*?)</a>',
    re.IGNORECASE | re.DOTALL,
)
WEBSITE_RE = re.compile(r"https?://(?!(?:www\.)?(?:vk\.com|t\.me|wa\.me|2gis\.ru|yandex\.ru|instagram\.com))[A-Za-z0-9.-]+\.[A-Za-z]{2,}", re.IGNORECASE)


def clean_html_text(raw: str) -> str:
    """Strip HTML tags and unescape entities."""
    no_tags = re.sub(r"<[^>]+>", " ", raw)
    return re.sub(r"\s+", " ", html_lib.unescape(no_tags)).strip()


def search_vk_groups_via_ddg(query: str, limit: int = 10, timeout: int = 10) -> list[dict[str, str]]:
    """Search public VK groups for a niche+city query via DuckDuckGo HTML."""
    search_q = urllib.parse.quote_plus(f"site:vk.com {query}")
    url = f"https://html.duckduckgo.com/html/?q={search_q}"
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/124.0.0.0"},
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            page = resp.read().decode("utf-8", errors="ignore")
    except (urllib.error.URLError, TimeoutError):
        return []

    results: list[dict[str, str]] = []
    seen_urls: set[str] = set()
    for match in DDG_LINK_RE.finditer(page):
        raw_url = html_lib.unescape(match.group("url"))
        if "uddg=" in raw_url:
            parsed = urllib.parse.parse_qs(urllib.parse.urlparse(raw_url).query)
            raw_url = parsed.get("uddg", [raw_url])[0]
        if "vk.com/" not in raw_url.lower():
            continue
        clean_url = raw_url.split("?")[0].rstrip("/")
        if clean_url in seen_urls:
            continue
        seen_urls.add(clean_url)
        title = clean_html_text(match.group("title")).split("|")[0].strip()
        results.append({"name": title or "Группа ВК", "vk": clean_url})
        if len(results) >= limit:
            break
    return results


def parse_public_business_page(url: str, default_category: str, default_city: str) -> dict[str, Any] | None:
    """Fetch a public page (e.g. VK group) and extract business info + contacts."""
    raw_html = pnd.fetch_public_page(url)
    if not raw_html:
        return None
    title_match = TITLE_RE.search(raw_html)
    name = clean_html_text(title_match.group(1)).split("|")[0].strip() if title_match else "Бизнес"
    contacts = pnd.extract_contacts_from_html(raw_html)
    ext_site_match = WEBSITE_RE.search(raw_html)
    website = ext_site_match.group(0) if ext_site_match else url

    return {
        "name": name,
        "category": default_category,
        "city": default_city,
        "website": website if pnd.has_proper_website(website) else "",
        "phone": contacts["phone"],
        "whatsapp": contacts["whatsapp"],
        "vk": contacts["vk"] or (url if "vk.com" in url else ""),
        "offer": f"{default_category} в городе {default_city} — быстрая запись и расчёт стоимости.",
    }


def collect_niche_leads(
    query: str,
    city: str,
    limit: int = 10,
    demo: bool = False,
) -> list[dict[str, Any]]:
    """Collect leads for a niche & city, with offline demo fallback."""
    if demo:
        return [
            {
                "name": f"{query.title()} Профи",
                "category": query.title(),
                "city": city,
                "website": "",
                "phone": "+7 (917) 333-22-11",
                "vk": "https://vk.com/niche_profi_demo",
                "offer": f"Профессиональный {query.lower()} в г. {city} с гарантией результата.",
            }
        ]

    candidates = search_vk_groups_via_ddg(f"{query} {city}", limit=limit)
    leads: list[dict[str, Any]] = []
    for cand in candidates:
        parsed = parse_public_business_page(cand["vk"], query, city)
        if parsed:
            leads.append(parsed)
        else:
            leads.append(
                {
                    "name": cand["name"],
                    "category": query,
                    "city": city,
                    "website": "",
                    "phone": "",
                    "vk": cand["vk"],
                }
            )
    return leads


def main() -> None:
    parser = argparse.ArgumentParser(description="Niche Business Parser -> GitHub Pages Demos")
    parser.add_argument("--query", default="Детейлинг", help="Business niche (e.g. Детейлинг, Клининг)")
    parser.add_argument("--city", default="Казань", help="City name")
    parser.add_argument("--limit", type=int, default=10, help="Max leads to collect")
    parser.add_argument("--base-url", default="https://islam-00000.github.io/digital-arbitrage", help="GitHub Pages URL")
    parser.add_argument("--out-leads", default="parsed_leads.json", help="Where to save collected leads JSON")
    parser.add_argument("--docs", default="docs", help="GitHub Pages docs directory")
    parser.add_argument("--out", default="output", help="Outreach output directory")
    parser.add_argument("--demo", action="store_true", help="Run in offline demo mode")
    args = parser.parse_args()

    leads = collect_niche_leads(args.query, args.city, limit=args.limit, demo=args.demo)
    leads_path = Path(args.out_leads)
    leads_path.write_text(json.dumps(leads, ensure_ascii=False, indent=2), encoding="utf-8")

    summary = pnd.process_leads(
        input_path=leads_path,
        docs_dir=Path(args.docs),
        out_dir=Path(args.out),
        base_pages_url=args.base_url,
    )
    print(json.dumps({"leads_found": len(leads), **summary}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
