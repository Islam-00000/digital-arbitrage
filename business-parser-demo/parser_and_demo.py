"""
Business Lead Parser & Micro-Demo Generator for GitHub Pages.
Finds local businesses / sellers without a proper website, builds a personalized
micro-demo page in docs/demos/<slug>/index.html, and prepares manual outreach
messages for VK / WhatsApp. Zero external dependencies.
"""

from __future__ import annotations

import argparse
import csv
import html
import json
import re
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

SOCIAL_OR_AGGREGATOR_DOMAINS = (
    "vk.com",
    "t.me",
    "taplink.cc",
    "2gis.ru",
    "yandex.ru",
    "avito.ru",
    "instagram.com",
    "wa.me",
)

PHONE_RE = re.compile(r"(?:\+7|8)[\s\-()]*(?:\d[\s\-()]*){10}")
VK_RE = re.compile(r"https?://(?:www\.)?vk\.com/[A-Za-z0-9_.-]+", re.IGNORECASE)
WA_RE = re.compile(r"https?://wa\.me/\d+", re.IGNORECASE)


def slugify(text: str) -> str:
    """Create a safe URL slug from Russian or Latin business name."""
    translit = {
        "а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "e", "ё": "e",
        "ж": "zh", "з": "z", "и": "i", "й": "y", "к": "k", "л": "l", "м": "m",
        "н": "n", "о": "o", "п": "p", "р": "r", "с": "s", "т": "t", "у": "u",
        "ф": "f", "х": "h", "ц": "ts", "ч": "ch", "ш": "sh", "щ": "sch",
        "ъ": "", "ы": "y", "ь": "", "э": "e", "ю": "yu", "я": "ya",
    }
    out = []
    for ch in text.lower():
        if ch in translit:
            out.append(translit[ch])
        elif ch.isalnum():
            out.append(ch)
        elif ch in (" ", "-", "_"):
            out.append("-")
    slug = re.sub(r"-+", "-", "".join(out)).strip("-")
    return slug or "business-demo"


def normalize_phone(raw_phone: str) -> str:
    """Normalize Russian phone number to digits starting with 7."""
    digits = re.sub(r"\D", "", raw_phone)
    if len(digits) == 11 and digits.startswith("8"):
        digits = "7" + digits[1:]
    return digits


def has_proper_website(url: str) -> bool:
    """Return True only if the business has an independent website."""
    cleaned = (url or "").strip().lower()
    if not cleaned:
        return False
    return not any(domain in cleaned for domain in SOCIAL_OR_AGGREGATOR_DOMAINS)


def extract_contacts_from_html(html_text: str) -> dict[str, str]:
    """Extract phone, WhatsApp link, and VK link from raw HTML text."""
    phone_match = PHONE_RE.search(html_text)
    vk_match = VK_RE.search(html_text)
    wa_match = WA_RE.search(html_text)

    phone = normalize_phone(phone_match.group(0)) if phone_match else ""
    whatsapp = wa_match.group(0) if wa_match else (f"https://wa.me/{phone}" if len(phone) == 11 else "")
    vk = vk_match.group(0) if vk_match else ""
    return {"phone": phone, "whatsapp": whatsapp, "vk": vk}


def fetch_public_page(url: str, timeout: int = 10) -> str:
    """Fetch public HTML page with standard browser User-Agent."""
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/124.0.0.0"},
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.read().decode("utf-8", errors="ignore")
    except (urllib.error.URLError, TimeoutError):
        return ""


def load_leads(input_path: Path) -> list[dict[str, Any]]:
    """Load business leads from JSON or CSV."""
    if input_path.suffix.lower() == ".json":
        data = json.loads(input_path.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else data.get("leads", [])

    leads: list[dict[str, Any]] = []
    with input_path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            leads.append(dict(row))
    return leads


def render_demo_page(lead: dict[str, Any]) -> str:
    """Generate a clean, mobile-first micro-demo HTML page for a business."""
    name = html.escape(str(lead.get("name", "Бизнес")))
    category = html.escape(str(lead.get("category", "Услуги")))
    city = html.escape(str(lead.get("city", "")))
    offer = html.escape(str(lead.get("offer", "Быстрый расчёт стоимости и запись онлайн за 1 минуту")))
    phone = normalize_phone(str(lead.get("phone", "")))
    whatsapp = str(lead.get("whatsapp") or (f"https://wa.me/{phone}" if len(phone) == 11 else "#"))
    vk = str(lead.get("vk") or "#")
    services = lead.get("services") or ["Консультация и замер", "Основная услуга под ключ", "Гарантия по договору"]
    services_html = "".join(f"<li>{html.escape(str(s))}</li>" for s in services)

    return f"""<!doctype html>
<html lang="ru">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{name} — {category} ({city})</title>
  <style>
    * {{ box-sizing: border-box; }}
    body {{ margin: 0; font-family: system-ui, -apple-system, sans-serif; background: #f8fafc; color: #0f172a; line-height: 1.5; }}
    .wrap {{ max-width: 720px; margin: 0 auto; padding: 24px 16px; }}
    .hero {{ background: #0f172a; color: #fff; border-radius: 16px; padding: 28px 24px; }}
    .badge {{ display: inline-block; background: #38bdf8; color: #0f172a; font-weight: 700; font-size: 12px; padding: 4px 10px; border-radius: 999px; }}
    h1 {{ margin: 12px 0 8px; font-size: 28px; line-height: 1.2; }}
    .cta-row {{ display: flex; flex-wrap: wrap; gap: 12px; margin-top: 20px; }}
    .btn {{ display: inline-block; padding: 12px 18px; border-radius: 10px; text-decoration: none; font-weight: 600; }}
    .btn-primary {{ background: #22c55e; color: #052e16; }}
    .btn-secondary {{ background: #e2e8f0; color: #0f172a; }}
    .card {{ background: #fff; border-radius: 14px; padding: 20px; margin-top: 16px; box-shadow: 0 1px 3px rgba(0,0,0,.06); }}
    ul {{ padding-left: 20px; margin: 8px 0 0; }}
    .footer {{ text-align: center; font-size: 12px; color: #64748b; margin-top: 24px; }}
  </style>
</head>
<body>
  <div class="wrap">
    <section class="hero">
      <span class="badge">{category} • {city}</span>
      <h1>{name}</h1>
      <p>{offer}</p>
      <div class="cta-row">
        <a class="btn btn-primary" href="{html.escape(whatsapp)}" target="_blank" rel="noopener">Написать в WhatsApp</a>
        <a class="btn btn-secondary" href="{html.escape(vk)}" target="_blank" rel="noopener">Группа ВКонтакте</a>
      </div>
    </section>
    <section class="card">
      <h2>Основные услуги</h2>
      <ul>{services_html}</ul>
    </section>
    <p class="footer">Демо-версия сайта-визитки. Можно подключить ваш домен и форму заявок за 1 день.</p>
  </div>
</body>
</html>"""


def build_outreach_message(lead_name: str, demo_url: str) -> str:
    """Create a short, human, non-spammy outreach message for manual sending."""
    return (
        f"Здравствуйте! Нашёл «{lead_name}» в картах — увидел, что у вас пока нет отдельного сайта под заявки. "
        f"Я за 5 минут собрал для вас бесплатный черновик мини-сайта с кнопкой WhatsApp: {demo_url} . "
        f"Если формат зайдёт, могу докрутить под ваши цены и подключить к вашему домену/ВК."
    )


def process_leads(
    input_path: Path,
    docs_dir: Path,
    out_dir: Path,
    base_pages_url: str,
) -> dict[str, Any]:
    """Filter leads without proper websites, generate GitHub Pages demos, and export outreach list."""
    leads = load_leads(input_path)
    selected: list[dict[str, Any]] = []
    index_links: list[str] = []

    for lead in leads:
        if has_proper_website(str(lead.get("website", ""))):
            continue

        # Enrich contacts from public_url if provided and phone/vk missing
        if lead.get("public_url") and not (lead.get("phone") or lead.get("vk")):
            raw_html = fetch_public_page(str(lead["public_url"]))
            if raw_html:
                extracted = extract_contacts_from_html(raw_html)
                lead.setdefault("phone", extracted["phone"])
                lead.setdefault("whatsapp", extracted["whatsapp"])
                lead.setdefault("vk", extracted["vk"])

        slug = slugify(str(lead.get("name", "demo")))
        demo_dir = docs_dir / "demos" / slug
        demo_dir.mkdir(parents=True, exist_ok=True)
        (demo_dir / "index.html").write_text(render_demo_page(lead), encoding="utf-8")

        demo_url = f"{base_pages_url.rstrip('/')}/demos/{slug}/"
        phone = normalize_phone(str(lead.get("phone", "")))
        whatsapp = lead.get("whatsapp") or (f"https://wa.me/{phone}" if len(phone) == 11 else "")
        vk = lead.get("vk", "")
        message = build_outreach_message(str(lead.get("name", "")), demo_url)

        selected.append(
            {
                "name": lead.get("name", ""),
                "category": lead.get("category", ""),
                "city": lead.get("city", ""),
                "phone": phone,
                "whatsapp": whatsapp,
                "vk": vk,
                "demo_url": demo_url,
                "message": message,
            }
        )
        index_links.append(
            f"<li><a href='demos/{slug}/'>{html.escape(str(lead.get('name', slug)))}</a> "
            f"({html.escape(str(lead.get('city', '')))})</li>"
        )

    docs_dir.mkdir(parents=True, exist_ok=True)
    showcase_html = (
        "<!doctype html><html lang='ru'><head><meta charset='utf-8'>"
        "<title>Витрина микро-демо</title></head><body style='font-family:system-ui;margin:32px'>"
        f"<h1>Демо-сайты для локального бизнеса ({len(selected)})</h1>"
        f"<ul>{''.join(index_links)}</ul></body></html>"
    )
    (docs_dir / "index.html").write_text(showcase_html, encoding="utf-8")

    out_dir.mkdir(parents=True, exist_ok=True)
    csv_path = out_dir / "outreach_list.csv"
    with csv_path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=["name", "category", "city", "phone", "whatsapp", "vk", "demo_url", "message"],
            delimiter=";",
        )
        writer.writeheader()
        writer.writerows(selected)

    md_lines = ["# Список контактов для ручной рассылки (ВК / WhatsApp)\n"]
    for idx, item in enumerate(selected, 1):
        md_lines.append(
            f"## {idx}. {item['name']} ({item['city']})\n"
            f"- **WhatsApp:** {item['whatsapp'] or 'нет'}\n"
            f"- **ВК:** {item['vk'] or 'нет'}\n"
            f"- **Демо:** {item['demo_url']}\n"
            f"- **Сообщение:**\n> {item['message']}\n"
        )
    md_path = out_dir / "outreach_messages.md"
    md_path.write_text("\n".join(md_lines), encoding="utf-8")

    return {
        "total_input": len(leads),
        "demos_generated": len(selected),
        "outreach_csv": str(csv_path),
        "outreach_md": str(md_path),
        "docs_index": str(docs_dir / "index.html"),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Business Lead Parser & GitHub Pages Micro-Demo Builder")
    parser.add_argument("--input", default="sample_businesses.json", help="Input JSON or CSV with leads")
    parser.add_argument("--docs", default="docs", help="GitHub Pages docs directory")
    parser.add_argument("--out", default="output", help="Outreach output directory")
    parser.add_argument(
        "--base-url",
        default="https://USERNAME.github.io/REPO",
        help="Your GitHub Pages base URL",
    )
    args = parser.parse_args()

    result = process_leads(
        input_path=Path(args.input),
        docs_dir=Path(args.docs),
        out_dir=Path(args.out),
        base_pages_url=args.base_url,
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
