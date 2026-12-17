import unittest
from app.baseline import Baseline
from app.sandbox import SandboxBackend
from app.parsers import classify_screen, parse_screen, parse_home
from app.models import OcrLine

from pathlib import Path
ROOT = str(Path(__file__).resolve().parent.parent)


class TestParsers(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = Baseline(ROOT)
        cls.sb = SandboxBackend(cls.base)

    def parse(self, module):
        r = self.sb.observe_module(module)
        return r["screen"], r["fields"]

    def test_home(self):
        screen, f = self.parse("home")
        self.assertEqual(screen, "home")
        self.assertEqual(f.get("level"), 45)
        self.assertEqual(f.get("coins"), 1200)

    def test_shop(self):
        screen, f = self.parse("shop")
        self.assertEqual(screen, "shop")
        offers = {o.name: o for o in f["shop_offers"]}
        self.assertEqual(len(offers), 4)
        self.assertEqual(offers["金麦种子*10"].price, 10)
        self.assertEqual(offers["金麦种子*10"].stock, 2)
        self.assertTrue(offers["金麦种子*10"].will_not_return)
        self.assertEqual(offers["新月薯种子*10"].price, 40)
        self.assertFalse(offers["星语果树种子"].will_not_return)
        self.assertEqual(offers["星语果树种子"].price, 5000)

    def test_farm(self):
        screen, f = self.parse("farm")
        self.assertEqual(screen, "farm")
        farm = f["farm"]
        self.assertEqual(farm.current, 50)
        self.assertEqual(farm.cap, 50)
        self.assertEqual(farm.ripe_plots, 3)
        self.assertEqual(farm.dry_plots, 2)
        self.assertEqual(farm.empty_plots, 2)
        self.assertIn("派派", farm.crops)

    def test_mill(self):
        screen, f = self.parse("mill")
        self.assertEqual(screen, "mill")
        self.assertEqual(f["paipai"], 4)
        self.assertEqual(f["paipai_powder"], 0)
        self.assertEqual(f["mills"], 1)

    def test_hatch(self):
        screen, f = self.parse("hatch")
        self.assertEqual(screen, "hatch")
        eggs = f["eggs"]
        self.assertEqual(len([e for e in eggs if e.count > 0]), 4)
        traits = [e.traits for e in eggs if e.traits]
        self.assertTrue(any("星彩" in t for t in traits))
        self.assertTrue(any("闪光" in t for t in traits))
        self.assertEqual(f["cards"].get("幻彩的星结卡"), 1)
        self.assertEqual(len(f["hatch_slots"]), 3)
        self.assertTrue(all(s["state"] == "empty" for s in f["hatch_slots"]))
        self.assertEqual(f["seeds_owned"].get("臻品派派种子"), 3)

    def test_totem(self):
        screen, f = self.parse("totem")
        self.assertEqual(screen, "totem")
        self.assertEqual(f["totems"].placed, 10)
        self.assertEqual(f["totems"].total, 10)

    def test_pets(self):
        screen, f = self.parse("pets")
        self.assertEqual(screen, "pets")
        ws = {w["post"]: w["pet"] for w in f["workers"]}
        self.assertEqual(ws.get("采矿"), "炽龙仔")
        self.assertEqual(ws.get("伐木"), "电锯螳")
        self.assertEqual(f.get("worker_posts_total"), 4)

    def test_market_and_inventory(self):
        screen, f = self.parse("market")
        self.assertEqual(screen, "market")
        rep = {m.name: m for m in f["market_report"]}
        self.assertTrue(rep["煎饼"].boosted)
        self.assertFalse(rep["面包"].boosted)
        self.assertTrue(rep["派派酥"].boosted)
        self.assertEqual(f["inventory"].get("煎饼"), 5)
        self.assertEqual(f["inventory"].get("面包"), 3)

    def test_real_ocr_fixture_home(self):
        raw = [("星临者的家园", 1204, 110), ("77、", 1084, 112), ("待机中．", 2464, 1773), ("耕作模式", 4244, 1046), ("UID：14201167879", 649, 2259)]
        lines = [OcrLine(t, x, y, 100, 30) for t, x, y in raw]
        self.assertEqual(classify_screen(lines), "home")
        f = parse_home(lines, self.base.rules)
        self.assertEqual(f.get("level"), 77)

    def test_building_screen_not_misclassified_as_hatch(self):
        lines = [OcrLine("就建筑管理", 213, 41, 200, 40), OcrLine("NO.2", 978, 245, 85, 29), OcrLine("林果园", 976, 286, 61, 19), OcrLine("孵化桩", 977, 696, 62, 20), OcrLine("工作中", 631, 487, 61, 20)]
        self.assertNotEqual(classify_screen(lines), "hatch")


if __name__ == "__main__":
    unittest.main()