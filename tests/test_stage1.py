import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "product-1-wb-ozon-monitor"))
sys.path.insert(0, str(ROOT / "business-parser-demo"))

import wb_ozon_monitor as mon
import parser_and_demo as pnd


class TestWbOzonMonitor(unittest.TestCase):
    def test_unit_economics_calculation(self):
        econ = mon.calculate_unit_economics(
            {
                "price": 1000,
                "cost_price": 300,
                "commission_pct": 15,
                "logistics": 80,
                "storage": 20,
                "tax_pct": 7,
                "ads_pct": 8,
            }
        )
        # 15% + 7% + 8% = 30% -> 300 RUB; fixed = 300 + 80 + 20 = 400 RUB -> total 700, profit 300
        self.assertEqual(econ["total_expenses"], 700.0)
        self.assertEqual(econ["net_profit"], 300.0)
        self.assertEqual(econ["margin_pct"], 30.0)
        self.assertGreater(econ["break_even_price"], 0)

    def test_detect_changes_price_and_stock(self):
        alerts = mon.detect_changes(
            current={"sku": "123", "name": "Test", "price": 900, "stock": 5},
            previous={"price": 1000, "stock": 20},
            min_stock_alert=10,
        )
        self.assertEqual(len(alerts), 2)
        self.assertTrue(any("LOW STOCK" in a for a in alerts))
        self.assertTrue(any("PRICE CHANGE" in a for a in alerts))

    def test_run_monitor_demo_creates_outputs(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            cfg = ROOT / "product-1-wb-ozon-monitor" / "config.example.json"
            res = mon.run_monitor(
                config_path=cfg,
                state_path=tmp_path / "state.json",
                out_dir=tmp_path / "out",
                demo=True,
            )
            self.assertEqual(res["items_processed"], 2)
            self.assertTrue((tmp_path / "out" / "report.csv").exists())
            self.assertTrue((tmp_path / "out" / "report.html").exists())
            self.assertTrue((tmp_path / "state.json").exists())


class TestBusinessParserDemo(unittest.TestCase):
    def test_has_proper_website_filter(self):
        self.assertFalse(pnd.has_proper_website(""))
        self.assertFalse(pnd.has_proper_website("https://vk.com/my_shop"))
        self.assertFalse(pnd.has_proper_website("https://taplink.cc/studio"))
        self.assertTrue(pnd.has_proper_website("https://my-clinic.ru"))

    def test_extract_contacts_from_html(self):
        sample_html = """
        <div>Телефон: +7 (917) 555-12-34</div>
        <a href="https://vk.com/test_group">VK</a>
        """
        contacts = pnd.extract_contacts_from_html(sample_html)
        self.assertEqual(contacts["phone"], "79175551234")
        self.assertEqual(contacts["whatsapp"], "https://wa.me/79175551234")
        self.assertEqual(contacts["vk"], "https://vk.com/test_group")

    def test_process_leads_generates_demos_and_outreach(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            sample_json = ROOT / "business-parser-demo" / "sample_businesses.json"
            res = pnd.process_leads(
                input_path=sample_json,
                docs_dir=tmp_path / "docs",
                out_dir=tmp_path / "out",
                base_pages_url="https://demo.github.io/site",
            )
            # 3 leads in sample, 1 has proper website -> 2 demos generated
            self.assertEqual(res["total_input"], 3)
            self.assertEqual(res["demos_generated"], 2)
            self.assertTrue((tmp_path / "docs" / "index.html").exists())
            self.assertTrue((tmp_path / "out" / "outreach_list.csv").exists())
            self.assertTrue((tmp_path / "out" / "outreach_messages.md").exists())


if __name__ == "__main__":
    unittest.main(verbosity=2)
