import json, os, tempfile, unittest
from app.baseline import Baseline
from app.sandbox import SandboxBackend
from app.engine import AutomationEngine
from app.ledger import Ledger
from app.models import PlayerRequests

from pathlib import Path
ROOT = str(Path(__file__).resolve().parent.parent)


class TestEngineSandbox(unittest.TestCase):
    def setUp(self):
        self.base = Baseline(ROOT)
        self.sb = SandboxBackend(self.base)
        self.tmp = tempfile.mkdtemp()
        self.ledger = Ledger(os.path.join(self.tmp, "ledger.json"))
        self.snap = os.path.join(self.tmp, "snap.json")

    def engine(self, req=None, dry=False):
        return AutomationEngine(self.sb, self.base, self.ledger, req or PlayerRequests(), self.snap, dry_run=dry)

    def test_full_cycle_rules(self):
        req = PlayerRequests(sell_extra=["面包*1"])
        eng = self.engine(req)
        res = eng.run_cycle()
        self.assertTrue(res["ok"])
        verbs = [(x["verb"], x["ok"]) for x in res["results"]]
        bought = [x for x in res["results"] if x["verb"] == "buy_seed"]
        self.assertEqual(len(bought), 2)
        self.assertTrue(all(x["ok"] for x in bought))
        names = [x["detail"] for x in bought]
        self.assertTrue(any("金麦种子*10" in d for d in names))
        self.assertTrue(any("新月薯种子*10" in d for d in names))
        self.assertFalse(any("星语果树种子" in d for d in names))
        self.assertFalse(any(v == "adjust_land" for v, _ in verbs))
        self.assertTrue(any(v == "grind" and ok for v, ok in verbs))
        self.assertTrue(any(v == "cook_gold" and ok for v, ok in verbs))
        cook_detail = [x["detail"] for x in res["results"] if x["verb"] == "cook_gold"][0]
        self.assertIn("臻品", cook_detail)
        self.assertTrue(any(v == "table_add" and ok for v, ok in verbs))
        self.assertTrue(any(v == "hatch_batch" and ok for v, ok in verbs))
        self.assertFalse(any(v == "upgrade_totem" for v, _ in verbs))
        self.assertFalse(any(v == "change_pet" for v, _ in verbs))
        sold = [x["detail"] for x in res["results"] if x["verb"] == "sell" and x["ok"]]
        self.assertTrue(any("煎饼" in d for d in sold))
        self.assertTrue(any("派派酥" in d for d in sold))
        self.assertTrue(any("面包" in d for d in sold))
        # hatch: no ordinary egg uses high-tier cards
        hatch_detail = [x["detail"] for x in res["results"] if x["verb"] == "hatch_batch"][0]
        self.assertIn("幻彩的星结卡", hatch_detail)
        self.assertIn("精美的星结卡", hatch_detail)
        self.assertIn("普通的星结卡", hatch_detail)
        self.assertNotIn("珍贵的星结卡", hatch_detail)

    def test_cycle_two_no_stale_sales(self):
        req = PlayerRequests(sell_extra=["面包*1"])
        eng = self.engine(req)
        eng.run_cycle()
        r2 = eng.run_cycle()
        sells = [x for x in r2["results"] if x["verb"] == "sell"]
        self.assertEqual(len(sells), 1)
        self.assertTrue(sells[0]["ok"])
        self.assertIn("面包", sells[0]["detail"])

    def test_farmland_at_cap_waits_for_request(self):
        eng = self.engine()
        eng.run_cycle()
        gate = eng.plans.get("farm_gate") or {}
        # after action refresh, gate recomputed with target still None -> needs_request
        self.assertEqual(gate.get("state"), "needs_request")
        self.assertIsNone(gate.get("action"))
        # now a player request changes it exactly
        eng.requests.farmland_target = 40
        r2 = eng.run_cycle()
        adj = [x for x in r2["results"] if x["verb"] == "adjust_land"]
        self.assertEqual(len(adj), 1)
        self.assertTrue(adj[0]["ok"])
        self.assertEqual(self.sb.s["farm"].current, 40)

    def test_pets_locked_until_player_request(self):
        eng = self.engine()
        r = eng.run_cycle()
        self.assertFalse(any(x["verb"] == "change_pet" for x in r["results"]))
        self.assertEqual(self.sb.s["workers"][0]["pet"], "炽龙仔")
        eng.requests.pet_changes = [{"post": "采矿", "pet": "新宠"}]
        r2 = eng.run_cycle()
        ch = [x for x in r2["results"] if x["verb"] == "change_pet"]
        self.assertEqual(len(ch), 1)
        self.assertTrue(ch[0]["ok"])
        self.assertEqual(self.sb.s["workers"][0]["pet"], "新宠")
        self.assertEqual(self.sb.s["workers"][1]["pet"], "电锯螳")

    def test_dry_run_does_not_mutate(self):
        before = json.dumps({k: v for k, v in self.sb.s.items() if k not in ("market_report",)}, default=str, ensure_ascii=False, sort_keys=True)
        eng = self.engine(dry=True)
        r = eng.run_cycle()
        self.assertTrue(r["ok"])
        self.assertGreater(r["actions"], 0)
        after = json.dumps({k: v for k, v in self.sb.s.items() if k not in ("market_report",)}, default=str, ensure_ascii=False, sort_keys=True)
        self.assertEqual(before, after)
        self.assertTrue(all("演练" in x["detail"] for x in r["results"]))

    def test_totem_upgrade_only_on_request(self):
        eng = self.engine()
        r = eng.run_cycle()
        self.assertFalse(any(x["verb"] == "upgrade_totem" for x in r["results"]))
        self.assertEqual((eng.plans.get("totem_gate") or {}).get("state"), "all_placed")
        eng.requests.totem_upgrade_request = "炽烈图腾升到15级"
        r2 = eng.run_cycle()
        up = [x for x in r2["results"] if x["verb"] == "upgrade_totem"]
        self.assertEqual(len(up), 1)
        self.assertTrue(up[0]["ok"])

    def test_no_decoration_actions_and_ledger(self):
        eng = self.engine()
        eng.run_cycle()
        self.assertGreaterEqual(eng.plans.get("decorations_blocked", 0), 15)
        self.assertEqual(eng.plans.get("decoration_blocks"), [])
        for a in eng.actions:
            nm = str(a.target.get("name") or a.target.get("dish") or "")
            self.assertFalse(self.base.is_decoration(nm), nm)
        self.assertGreater(self.ledger.data["daily"].get("actions", 0), 0)
        self.assertGreater(self.ledger.data["daily"].get("ground", 0), 0)


if __name__ == "__main__":
    unittest.main()