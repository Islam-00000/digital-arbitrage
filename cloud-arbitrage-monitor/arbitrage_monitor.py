"""
24/7 Cloud Zero-Investment Monitor (Free Giveaways, Crypto Bounties & Testnets)
Scans public zero-cost feeds (GamerPower 100% free giveaways + configurable
RSS/Atom/JSON bounty & testnet feeds), deduplicates via state.json, and sends
instant mobile push alerts via ntfy.sh. Zero external dependencies.
"""

from __future__ import annotations

import argparse
import csv
import html
import json
import os
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def fetch_free_giveaways(limit: int = 20) -> list[dict[str, Any]]:
    """Fetch 100% free game/key/loot giveaways from public GamerPower API."""
    url = "https://www.gamerpower.com/api/giveaways?sort-by=date"
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/124.0.0.0"},
    )
    try:
        with urllib.request.urlopen(req, timeout=12) as resp:
            items = json.loads(resp.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError):
        return []

    if not isinstance(items, list):
        return []

    opportunities: list[dict[str, Any]] = []
    for item in items[:limit]:
        worth = str(item.get("worth", "N/A"))
        opportunities.append(
            {
                "id": f"gp-{item.get('id', '')}",
                "source": "FreeGiveaway",
                "title": item.get("title", "Free Giveaway"),
                "cost": "0 RUB / $0",
                "value_est": worth,
                "platform": item.get("platforms", "PC"),
                "url": item.get("open_giveaway_url") or item.get("gamerpower_url", ""),
            }
        )
    return opportunities


def parse_rss_or_atom(xml_text: str, source_name: str, keywords: list[str]) -> list[dict[str, Any]]:
    """Parse RSS/Atom feed and filter entries matching bounty/testnet/freebie keywords."""
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return []

    lowered_kw = [k.lower() for k in keywords if k.strip()]
    entries: list[dict[str, Any]] = []

    # Support both RSS <item> and Atom <entry>
    items = root.findall(".//item") or root.findall(".//{http://www.w3.org/2005/Atom}entry")
    for item in items:
        title_el = item.find("title")
        if title_el is None:
            title_el = item.find("{http://www.w3.org/2005/Atom}title")
        link_el = item.find("link")
        if link_el is None:
            link_el = item.find("{http://www.w3.org/2005/Atom}link")

        title = (title_el.text or "").strip() if title_el is not None else ""
        link = ""
        if link_el is not None:
            link = (link_el.text or "").strip() or link_el.attrib.get("href", "")

        if not title or not link:
            continue
        if lowered_kw and not any(kw in title.lower() for kw in lowered_kw):
            continue

        entries.append(
            {
                "id": f"rss-{abs(hash(link))}",
                "source": source_name,
                "title": title,
                "cost": "0 RUB / $0",
                "value_est": "Bounty / Testnet",
                "platform": "Web3 / Promo",
                "url": link,
            }
        )
    return entries


def fetch_rss_opportunities(feeds: list[dict[str, str]], keywords: list[str]) -> list[dict[str, Any]]:
    """Fetch and filter opportunities from configured public RSS/Atom feeds."""
    results: list[dict[str, Any]] = []
    for feed in feeds:
        url = feed.get("url", "").strip()
        name = feed.get("name", "RSSFeed")
        if not url:
            continue
        req = urllib.request.Request(
            url,
            headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/124.0.0.0"},
        )
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                xml_text = resp.read().decode("utf-8", errors="ignore")
            results.extend(parse_rss_or_atom(xml_text, name, keywords))
        except (urllib.error.URLError, TimeoutError):
            continue
    return results


def send_ntfy_push(topic: str, title: str, body: str, server: str = "https://ntfy.sh") -> bool:
    """Send instant push notification to phone via ntfy.sh."""
    if not topic:
        return False
    url = f"{server.rstrip('/')}/{topic.lstrip('/')}"
    req = urllib.request.Request(
        url,
        data=body.encode("utf-8"),
        headers={
            "Title": title.encode("ascii", "ignore").decode("ascii") or "Zero-Cost Alert",
            "Priority": "high",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return 200 <= resp.status < 300
    except (urllib.error.URLError, TimeoutError):
        return False


def export_deals_csv(deals: list[dict[str, Any]], csv_path: Path) -> None:
    """Export found zero-investment opportunities to UTF-8 BOM CSV."""
    fieldnames = ["source", "title", "cost", "value_est", "platform", "url"]
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    with csv_path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames, delimiter=";")
        writer.writeheader()
        for d in deals:
            writer.writerow({k: d.get(k, "") for k in fieldnames})


def export_deals_html(deals: list[dict[str, Any]], html_path: Path) -> None:
    """Export standalone HTML report of zero-investment opportunities."""
    html_path.parent.mkdir(parents=True, exist_ok=True)
    rows = []
    for d in deals:
        rows.append(
            f"<tr>"
            f"<td>{html.escape(str(d.get('source', '')))}</td>"
            f"<td><a href='{html.escape(str(d.get('url', '#')))}' target='_blank'>{html.escape(str(d.get('title', '')))}</a></td>"
            f"<td style='color:#16a34a;font-weight:700'>{html.escape(str(d.get('cost', '0')))}</td>"
            f"<td>{html.escape(str(d.get('value_est', '')))}</td>"
            f"<td>{html.escape(str(d.get('platform', '')))}</td>"
            f"</tr>"
        )
    doc = f"""<!doctype html>
<html lang="ru"><head><meta charset="utf-8"><title>Монитор без вложений (0 ₽) 24/7</title>
<style>
  body {{ font-family: system-ui, sans-serif; margin: 24px; background: #f8fafc; color: #0f172a; }}
  table {{ width: 100%; border-collapse: collapse; background: #fff; border-radius: 12px; overflow: hidden; }}
  th, td {{ padding: 10px 12px; border-bottom: 1px solid #e2e8f0; text-align: left; font-size: 14px; }}
  th {{ background: #f1f5f9; }}
</style></head><body>
  <h1>Раздачи, баунти и тестнеты без вложений (обновлено {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')})</h1>
  <table>
    <thead><tr><th>Источник</th><th>Акция / Раздача</th><th>Вложения</th><th>Ценность</th><th>Платформа</th></tr></thead>
    <tbody>{''.join(rows) if rows else '<tr><td colspan="5">Пока нет новых акций.</td></tr>'}</tbody>
  </table>
</body></html>"""
    html_path.write_text(doc, encoding="utf-8")


def run_arbitrage(config_path: Path, state_path: Path, out_dir: Path, demo: bool = False) -> dict[str, Any]:
    """Run zero-investment scan, deduplicate against state, and push new items to ntfy.sh."""
    config = json.loads(config_path.read_text(encoding="utf-8"))
    seen_ids: set[str] = set()
    if state_path.exists():
        seen_ids = set(json.loads(state_path.read_text(encoding="utf-8")).get("seen_ids", []))

    ntfy_topic = os.getenv("NTFY_TOPIC") or config.get("ntfy_topic", "")
    keywords = config.get("keywords", ["airdrop", "testnet", "bounty", "free", "giveaway", "referral"])
    rss_feeds = config.get("rss_feeds", [])

    if demo:
        opportunities = [
            {
                "id": "demo-free-1",
                "source": "FreeGiveaway",
                "title": "Steam Key Giveaway 100% Free (Demo)",
                "cost": "0 RUB / $0",
                "value_est": "$19.99",
                "platform": "Steam / PC",
                "url": "https://example.com/free/1",
            },
            {
                "id": "demo-bounty-1",
                "source": "Web3Bounty",
                "title": "New L2 Testnet Points & Bounty Campaign (Demo)",
                "cost": "0 RUB / $0",
                "value_est": "Bounty / Testnet",
                "platform": "Web3 / Promo",
                "url": "https://example.com/testnet/1",
            },
        ]
    else:
        opportunities = []
        if config.get("enable_free_giveaways", True):
            opportunities.extend(fetch_free_giveaways(limit=int(config.get("giveaways_limit", 20))))
        if rss_feeds:
            opportunities.extend(fetch_rss_opportunities(rss_feeds, keywords))

    new_items = [d for d in opportunities if d["id"] not in seen_ids]
    for d in new_items:
        seen_ids.add(d["id"])

    state_path.parent.mkdir(parents=True, exist_ok=True)
    state_path.write_text(
        json.dumps({"seen_ids": sorted(seen_ids)[-500:]}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    csv_path = out_dir / "arbitrage_deals.csv"
    html_path = out_dir / "arbitrage_deals.html"
    export_deals_csv(opportunities, csv_path)
    export_deals_html(opportunities, html_path)

    if new_items and ntfy_topic and not demo:
        top = new_items[:3]
        lines = [
            f"[{d['source']}] {d['title']} (Cost: {d['cost']}, Value: {d['value_est']}) | {d['url']}"
            for d in top
        ]
        send_ntfy_push(ntfy_topic, f"Free Deals & Bounties ({len(new_items)})", "\n".join(lines))

    return {
        "total_scanned": len(opportunities),
        "new_alerts_count": len(new_items),
        "csv_path": str(csv_path),
        "html_path": str(html_path),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="24/7 Cloud Zero-Investment Monitor")
    parser.add_argument("--config", default="config.arbitrage.json", help="Path to config JSON")
    parser.add_argument("--state", default="output/state.json", help="Path to state JSON")
    parser.add_argument("--out", default="output", help="Output directory")
    parser.add_argument("--demo", action="store_true", help="Run in offline demo mode")
    args = parser.parse_args()

    result = run_arbitrage(
        config_path=Path(args.config),
        state_path=Path(args.state),
        out_dir=Path(args.out),
        demo=args.demo,
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
