"""
24/7 Cloud Arbitrage & Undervalued Digital Lots Monitor
Scans public digital deal feeds (e.g. Steam/PC key discounts via CheapShark)
and custom target-price items, calculates resale profit margin, deduplicates via
state.json, and sends instant mobile push alerts via ntfy.sh.
Zero external dependencies.
"""

from __future__ import annotations

import argparse
import csv
import html
import json
import os
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def fetch_cheapshark_deals(min_discount: float = 80.0, max_price: float = 10.0, limit: int = 20) -> list[dict[str, Any]]:
    """Fetch high-discount PC/Steam game deals from public CheapShark API."""
    url = (
        f"https://www.cheapshark.com/api/1.0/deals"
        f"?upperPrice={max_price}&pageSize={limit}&sortBy=Savings"
    )
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/124.0.0.0"},
    )
    try:
        with urllib.request.urlopen(req, timeout=12) as resp:
            items = json.loads(resp.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError):
        return []

    deals: list[dict[str, Any]] = []
    for item in items:
        savings = float(item.get("savings", 0.0))
        if savings < min_discount:
            continue
        sale_price = float(item.get("salePrice", 0.0))
        normal_price = float(item.get("normalPrice", 0.0))
        resale_est = round(normal_price * 0.45, 2)
        profit_est = round(resale_est - sale_price, 2)
        deals.append(
            {
                "id": f"cs-{item.get('dealID', '')}",
                "source": "CheapShark/PC-Keys",
                "title": item.get("title", "Unknown"),
                "buy_price": sale_price,
                "normal_price": normal_price,
                "discount_pct": round(savings, 1),
                "resale_est": resale_est,
                "profit_est": profit_est,
                "url": f"https://www.cheapshark.com/redirect?dealID={item.get('dealID', '')}",
            }
        )
    return deals


def evaluate_deal_opportunity(deal: dict[str, Any], min_profit: float = 1.0) -> bool:
    """Return True if the deal has positive estimated resale profit above threshold."""
    return float(deal.get("profit_est", 0.0)) >= min_profit


def send_ntfy_push(topic: str, title: str, body: str, server: str = "https://ntfy.sh") -> bool:
    """Send instant push notification to phone via ntfy.sh."""
    if not topic:
        return False
    url = f"{server.rstrip('/')}/{topic.lstrip('/')}"
    req = urllib.request.Request(
        url,
        data=body.encode("utf-8"),
        headers={
            "Title": title.encode("ascii", "ignore").decode("ascii") or "Arbitrage Alert",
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
    """Export found arbitrage deals to UTF-8 BOM CSV."""
    fieldnames = [
        "source",
        "title",
        "buy_price",
        "normal_price",
        "discount_pct",
        "resale_est",
        "profit_est",
        "url",
    ]
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    with csv_path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames, delimiter=";")
        writer.writeheader()
        for d in deals:
            writer.writerow({k: d.get(k, "") for k in fieldnames})


def export_deals_html(deals: list[dict[str, Any]], html_path: Path) -> None:
    """Export standalone HTML report of arbitrage opportunities."""
    html_path.parent.mkdir(parents=True, exist_ok=True)
    rows = []
    for d in deals:
        rows.append(
            f"<tr>"
            f"<td>{html.escape(str(d.get('source', '')))}</td>"
            f"<td><a href='{html.escape(str(d.get('url', '#')))}' target='_blank'>{html.escape(str(d.get('title', '')))}</a></td>"
            f"<td>${d.get('buy_price', 0):.2f}</td>"
            f"<td>${d.get('normal_price', 0):.2f}</td>"
            f"<td>-{d.get('discount_pct', 0):.0f}%</td>"
            f"<td style='color:#16a34a;font-weight:700'>+${d.get('profit_est', 0):.2f}</td>"
            f"</tr>"
        )
    doc = f"""<!doctype html>
<html lang="ru"><head><meta charset="utf-8"><title>Арбитраж-монитор 24/7</title>
<style>
  body {{ font-family: system-ui, sans-serif; margin: 24px; background: #f8fafc; color: #0f172a; }}
  table {{ width: 100%; border-collapse: collapse; background: #fff; border-radius: 12px; overflow: hidden; }}
  th, td {{ padding: 10px 12px; border-bottom: 1px solid #e2e8f0; text-align: left; font-size: 14px; }}
  th {{ background: #f1f5f9; }}
</style></head><body>
  <h1>Найденные арбитражные лоты (обновлено {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')})</h1>
  <table>
    <thead><tr><th>Источник</th><th>Лот</th><th>Цена</th><th>Обычная</th><th>Скидка</th><th>Оценка профита</th></tr></thead>
    <tbody>{''.join(rows) if rows else '<tr><td colspan="6">Пока нет новых выгодных лотов.</td></tr>'}</tbody>
  </table>
</body></html>"""
    html_path.write_text(doc, encoding="utf-8")


def run_arbitrage(config_path: Path, state_path: Path, out_dir: Path, demo: bool = False) -> dict[str, Any]:
    """Run arbitrage scan, deduplicate against state, and push new deals to ntfy.sh."""
    config = json.loads(config_path.read_text(encoding="utf-8"))
    seen_ids: set[str] = set()
    if state_path.exists():
        seen_ids = set(json.loads(state_path.read_text(encoding="utf-8")).get("seen_ids", []))

    min_discount = float(config.get("min_discount_pct", 80.0))
    max_price = float(config.get("max_buy_price_usd", 10.0))
    min_profit = float(config.get("min_profit_usd", 1.5))
    ntfy_topic = os.getenv("NTFY_TOPIC") or config.get("ntfy_topic", "")

    if demo:
        raw_deals = [
            {
                "id": "demo-lot-1",
                "source": "DemoFeed",
                "title": "Cyber Bundle Pro Key (Demo)",
                "buy_price": 2.49,
                "normal_price": 29.99,
                "discount_pct": 91.7,
                "resale_est": 13.50,
                "profit_est": 11.01,
                "url": "https://example.com/deal/1",
            }
        ]
    else:
        raw_deals = fetch_cheapshark_deals(min_discount=min_discount, max_price=max_price)

    profitable = [d for d in raw_deals if evaluate_deal_opportunity(d, min_profit=min_profit)]
    new_deals = [d for d in profitable if d["id"] not in seen_ids]

    for d in new_deals:
        seen_ids.add(d["id"])

    state_path.parent.mkdir(parents=True, exist_ok=True)
    state_path.write_text(
        json.dumps({"seen_ids": sorted(seen_ids)[-500:]}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    csv_path = out_dir / "arbitrage_deals.csv"
    html_path = out_dir / "arbitrage_deals.html"
    export_deals_csv(profitable, csv_path)
    export_deals_html(profitable, html_path)

    if new_deals and ntfy_topic and not demo:
        top = new_deals[:3]
        lines = [
            f"{d['title']}: buy ${d['buy_price']:.2f} (-{d['discount_pct']:.0f}%), est +${d['profit_est']:.2f} | {d['url']}"
            for d in top
        ]
        send_ntfy_push(ntfy_topic, f"New Arbitrage Deals ({len(new_deals)})", "\n".join(lines))

    return {
        "total_scanned": len(raw_deals),
        "profitable_count": len(profitable),
        "new_alerts_count": len(new_deals),
        "csv_path": str(csv_path),
        "html_path": str(html_path),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="24/7 Cloud Arbitrage Monitor")
    parser.add_argument("--config", default="config.arbitrage.json", help="Path to arbitrage config")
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
