"""
WB / Ozon Price, Stock & Unit Economics Monitor
Works 24/7 in GitHub Actions or locally in 1 click. Zero external dependencies.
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


def calculate_unit_economics(item: dict[str, Any]) -> dict[str, float]:
    """Calculate net profit, margin, and break-even price for a marketplace SKU."""
    price = float(item.get("price", 0.0))
    cost_price = float(item.get("cost_price", 0.0))
    commission_pct = float(item.get("commission_pct", 15.0))
    logistics = float(item.get("logistics", 75.0))
    storage = float(item.get("storage", 15.0))
    tax_pct = float(item.get("tax_pct", 7.0))
    ads_pct = float(item.get("ads_pct", 5.0))

    commission_rub = price * (commission_pct / 100.0)
    tax_rub = price * (tax_pct / 100.0)
    ads_rub = price * (ads_pct / 100.0)
    total_expenses = cost_price + commission_rub + logistics + storage + tax_rub + ads_rub
    net_profit = price - total_expenses
    margin_pct = (net_profit / price * 100.0) if price > 0 else 0.0

    fixed_costs = cost_price + logistics + storage
    variable_pct = (commission_pct + tax_pct + ads_pct) / 100.0
    break_even_price = (fixed_costs / (1.0 - variable_pct)) if variable_pct < 1.0 else 0.0

    return {
        "price": round(price, 2),
        "commission_rub": round(commission_rub, 2),
        "tax_rub": round(tax_rub, 2),
        "ads_rub": round(ads_rub, 2),
        "total_expenses": round(total_expenses, 2),
        "net_profit": round(net_profit, 2),
        "margin_pct": round(margin_pct, 2),
        "break_even_price": round(break_even_price, 2),
    }


def fetch_wb_card(nm_id: int, timeout: int = 10) -> dict[str, Any] | None:
    """Fetch public Wildberries product card data (price and total stock)."""
    url = (
        "https://card.wb.ru/cards/v2/detail"
        f"?appType=1&curr=rub&dest=-1257786&spp=30&nm={nm_id}"
    )
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
            ),
            "Accept": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
        products = payload.get("data", {}).get("products", [])
        if not products:
            return None
        prod = products[0]
        sizes = prod.get("sizes", [])
        price_u = 0
        total_qty = 0
        for size in sizes:
            price_info = size.get("price", {})
            if not price_u and price_info:
                price_u = price_info.get("product") or price_info.get("basic") or 0
            for stock in size.get("stocks", []):
                total_qty += int(stock.get("qty", 0))
        if not price_u:
            price_u = prod.get("salePriceU", 0)
        return {
            "name": prod.get("name", f"WB #{nm_id}"),
            "brand": prod.get("brand", ""),
            "price": round(price_u / 100.0, 2) if price_u else 0.0,
            "stock": total_qty,
            "rating": prod.get("reviewRating", 0.0),
            "feedbacks": prod.get("feedbacks", 0),
        }
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, ValueError):
        return None


def send_ntfy_alert(topic: str, title: str, message: str, server: str = "https://ntfy.sh") -> bool:
    """Send a push notification via ntfy.sh."""
    if not topic:
        return False
    url = f"{server.rstrip('/')}/{topic.lstrip('/')}"
    req = urllib.request.Request(
        url,
        data=message.encode("utf-8"),
        headers={
            "Title": title.encode("ascii", "ignore").decode("ascii") or "WB/Ozon Alert",
            "Priority": "high",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return 200 <= resp.status < 300
    except (urllib.error.URLError, TimeoutError):
        return False


def detect_changes(
    current: dict[str, Any],
    previous: dict[str, Any] | None,
    min_stock_alert: int,
) -> list[str]:
    """Compare current SKU snapshot with previous state and return alert messages."""
    alerts: list[str] = []
    sku_label = f"{current.get('name', 'SKU')} ({current.get('sku')})"
    price = float(current.get("price", 0.0))
    stock = int(current.get("stock", 0))

    if stock <= min_stock_alert:
        alerts.append(f"LOW STOCK: {sku_label} -> {stock} pcs left (threshold {min_stock_alert})")

    if previous:
        prev_price = float(previous.get("price", price))
        if prev_price > 0 and abs(price - prev_price) >= 1.0:
            diff = price - prev_price
            sign = "+" if diff > 0 else ""
            alerts.append(f"PRICE CHANGE: {sku_label} {prev_price:.0f} -> {price:.0f} RUB ({sign}{diff:.0f})")

    return alerts


def export_csv(rows: list[dict[str, Any]], output_path: Path) -> None:
    """Export report to UTF-8 BOM CSV for seamless Excel and Google Sheets import."""
    fieldnames = [
        "timestamp",
        "marketplace",
        "sku",
        "name",
        "price",
        "stock",
        "cost_price",
        "commission_rub",
        "tax_rub",
        "ads_rub",
        "total_expenses",
        "net_profit",
        "margin_pct",
        "break_even_price",
        "status",
    ]
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames, delimiter=";")
        writer.writeheader()
        for row in rows:
            writer.writerow({k: row.get(k, "") for k in fieldnames})


def export_html(rows: list[dict[str, Any]], alerts: list[str], output_path: Path) -> None:
    """Export a clean, standalone HTML dashboard report."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    table_rows = []
    for r in rows:
        profit = float(r.get("net_profit", 0))
        profit_color = "#16a34a" if profit > 0 else "#dc2626"
        table_rows.append(
            f"<tr>"
            f"<td>{html.escape(str(r.get('marketplace', '')))}</td>"
            f"<td>{html.escape(str(r.get('sku', '')))}</td>"
            f"<td>{html.escape(str(r.get('name', '')))}</td>"
            f"<td>{r.get('price', 0):.0f} ₽</td>"
            f"<td>{r.get('stock', 0)} шт</td>"
            f"<td style='color:{profit_color};font-weight:600'>{profit:.0f} ₽</td>"
            f"<td>{r.get('margin_pct', 0):.1f}%</td>"
            f"<td>{r.get('break_even_price', 0):.0f} ₽</td>"
            f"</tr>"
        )

    alerts_html = (
        "<ul>" + "".join(f"<li>{html.escape(a)}</li>" for a in alerts) + "</ul>"
        if alerts
        else "<p>Отклонений по ценам и остаткам не обнаружено.</p>"
    )

    doc = f"""<!doctype html>
<html lang="ru">
<head>
  <meta charset="utf-8">
  <title>WB/Ozon Монитор — Отчёт</title>
  <style>
    body {{ font-family: system-ui, -apple-system, sans-serif; margin: 24px; background: #f8fafc; color: #0f172a; }}
    .card {{ background: #fff; border-radius: 12px; padding: 20px; box-shadow: 0 1px 3px rgba(0,0,0,.08); margin-bottom: 20px; }}
    table {{ width: 100%; border-collapse: collapse; margin-top: 12px; }}
    th, td {{ padding: 10px 12px; border-bottom: 1px solid #e2e8f0; text-align: left; font-size: 14px; }}
    th {{ background: #f1f5f9; font-weight: 600; }}
  </style>
</head>
<body>
  <div class="card">
    <h1>WB / Ozon Монитор цен, остатков и юнит-экономики</h1>
    <p>Обновлено: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}</p>
  </div>
  <div class="card">
    <h2>Алерты</h2>
    {alerts_html}
  </div>
  <div class="card">
    <h2>Товары</h2>
    <table>
      <thead>
        <tr>
          <th>Площадка</th><th>Артикул</th><th>Название</th><th>Цена</th>
          <th>Остаток</th><th>Чистая прибыль</th><th>Маржа</th><th>Точка безубыт.</th>
        </tr>
      </thead>
      <tbody>
        {''.join(table_rows)}
      </tbody>
    </table>
  </div>
</body>
</html>"""
    output_path.write_text(doc, encoding="utf-8")


def run_monitor(config_path: Path, state_path: Path, out_dir: Path, demo: bool = False) -> dict[str, Any]:
    """Run full monitoring cycle and return summary."""
    config = json.loads(config_path.read_text(encoding="utf-8"))
    previous_state: dict[str, Any] = {}
    if state_path.exists():
        previous_state = json.loads(state_path.read_text(encoding="utf-8"))

    ntfy_topic = os.getenv("NTFY_TOPIC") or config.get("ntfy_topic", "")
    min_stock_alert = int(config.get("min_stock_alert", 10))
    now_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")

    rows: list[dict[str, Any]] = []
    all_alerts: list[str] = []
    new_state: dict[str, Any] = {}

    for item in config.get("items", []):
        sku = str(item["sku"])
        marketplace = item.get("marketplace", "WB").upper()
        live_data = None
        if not demo and marketplace == "WB" and sku.isdigit():
            live_data = fetch_wb_card(int(sku))

        price = live_data["price"] if live_data and live_data["price"] > 0 else float(item.get("fallback_price", 0))
        stock = live_data["stock"] if live_data else int(item.get("fallback_stock", 0))
        name = live_data["name"] if live_data else item.get("name", f"SKU {sku}")
        status = "live" if live_data else ("demo" if demo else "fallback")

        econ = calculate_unit_economics({**item, "price": price})
        snapshot = {
            "timestamp": now_str,
            "marketplace": marketplace,
            "sku": sku,
            "name": name,
            "price": econ["price"],
            "stock": stock,
            "cost_price": item.get("cost_price", 0),
            "commission_rub": econ["commission_rub"],
            "tax_rub": econ["tax_rub"],
            "ads_rub": econ["ads_rub"],
            "total_expenses": econ["total_expenses"],
            "net_profit": econ["net_profit"],
            "margin_pct": econ["margin_pct"],
            "break_even_price": econ["break_even_price"],
            "status": status,
        }
        rows.append(snapshot)
        new_state[sku] = {"price": econ["price"], "stock": stock, "name": name}
        all_alerts.extend(detect_changes(snapshot, previous_state.get(sku), min_stock_alert))

    state_path.parent.mkdir(parents=True, exist_ok=True)
    state_path.write_text(json.dumps(new_state, ensure_ascii=False, indent=2), encoding="utf-8")

    csv_path = out_dir / "report.csv"
    html_path = out_dir / "report.html"
    export_csv(rows, csv_path)
    export_html(rows, all_alerts, html_path)

    if all_alerts and ntfy_topic and not demo:
        send_ntfy_alert(ntfy_topic, "WB/Ozon Monitor Alert", "\n".join(all_alerts))

    return {
        "items_processed": len(rows),
        "alerts_count": len(all_alerts),
        "alerts": all_alerts,
        "csv_path": str(csv_path),
        "html_path": str(html_path),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="WB/Ozon Price, Stock & Unit Economics Monitor")
    parser.add_argument("--config", default="config.example.json", help="Path to config JSON")
    parser.add_argument("--state", default="output/state.json", help="Path to state JSON")
    parser.add_argument("--out", default="output", help="Output directory")
    parser.add_argument("--demo", action="store_true", help="Run in offline demo mode")
    args = parser.parse_args()

    result = run_monitor(
        config_path=Path(args.config),
        state_path=Path(args.state),
        out_dir=Path(args.out),
        demo=args.demo,
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
