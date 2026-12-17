import unittest
from app.rules import (is_decoration, filter_decorations, qfs_select, plan_seed_purchase, plan_hatch,
                       plan_paipai, choose_table_food, plan_table_add, farmland_gate, totem_gate,
                       pet_duty_plan, plan_sales)
from app.models import ShopOffer, EggStock, MarketLine


class TestR6Decorations(unittest.TestCase):
    def test_decoration_type_blocked_even_if_name_has_totem(self):
        self.assertTrue(is_decoration("鸮面图腾", "装饰"))
        self.assertTrue(is_decoration("篝火柱", "装饰"))
        self.assertFalse(is_decoration("炽烈图腾", "图腾柱"))
        kept, blocked = filter_decorations([{"name": "篝火柱", "type": "装饰"}, {"name": "炽烈图腾", "type": "图腾柱"}])
        self.assertEqual([x["name"] for x in kept], ["炽烈图腾"])
        self.assertEqual([x["name"] for x in blocked], ["篝火柱"])


class TestR2SeedShop(unittest.TestCase):
    def test_only_today_only_when_present(self):
        offers = [
            ShopOffer("金麦种子*10", 10, stock=5, available_today=True, will_not_return=False),
            ShopOffer("新月薯种子*10", 40, stock=2, available_today=True, will_not_return=True),
            ShopOffer("星语果树种子", 5000, stock=1, available_today=True, will_not_return=True, min_level=20),
        ]
        p = plan_seed_purchase(coins=100, level=10, offers=offers)
        self.assertEqual(p["mode"], "today_only")
        self.assertEqual([b["name"] for b in p["buys"]], ["新月薯种子*10"])
        self.assertEqual(p["buys"][0]["qty"], 2)
        self.assertEqual(p["total_cost"], 80)
        self.assertEqual(p["leftover"], 20)

    def test_max_spend_when_no_today_only(self):
        offers = [
            ShopOffer("金麦种子*10", 10, stock=2),
            ShopOffer("新月薯种子*10", 40, stock=1),
            ShopOffer("星语果树种子", 5000, stock=1),
        ]
        p = plan_seed_purchase(100, 30, offers)
        self.assertEqual(p["mode"], "max_spend")
        self.assertEqual(p["buys"][0]["name"], "金麦种子*10")
        self.assertEqual(p["buys"][0]["qty"], 2)
        self.assertEqual(p["buys"][1]["name"], "新月薯种子*10")
        self.assertEqual(p["total_cost"], 60)
        self.assertEqual(p["leftover"], 40)

    def test_no_offers_and_level_gate(self):
        p = plan_seed_purchase(100, 1, [ShopOffer("因子果树种子", 50000, stock=1, min_level=25)])
        self.assertEqual(p["mode"], "none")
        self.assertEqual(p["buys"], [])

    def test_unknown_coins_no_buy(self):
        p = plan_seed_purchase(None, 10, [ShopOffer("金麦种子*10", 10, stock=1)])
        self.assertEqual(p["mode"], "unknown")


class TestR1Hatch(unittest.TestCase):
    def test_affixed_ordinary_gets_best_ordinary_card_and_priority(self):
        eggs = [EggStock("普通的恩赞奇波蛋", 2), EggStock("普通的恩赞奇波蛋", 1, traits=["星彩"]), EggStock("稀有奇波蛋", 1, ordinary=False)]
        cards = {"精美的星结卡": 1, "奇特的星结卡": 1, "普通的星结卡": 2, "幻彩的星结卡": 1, "珍贵的星结卡": 1}
        r = plan_hatch(eggs, cards, free_slots=4)
        plan = r["plan"]
        self.assertEqual(plan[0]["egg"], "普通的恩赞奇波蛋")
        self.assertIn("星彩", plan[0]["reason"])
        self.assertEqual(plan[0]["card"], "精美的星结卡")
        self.assertEqual(plan[1]["egg"], "稀有奇波蛋")
        self.assertEqual(plan[1]["card"], "幻彩的星结卡")
        ordinary_cards = [p["card"] for p in plan if "恩赞" in p["egg"]]
        self.assertTrue(set(ordinary_cards) <= {"普通的星结卡", "奇特的星结卡", "精美的星结卡"})
        self.assertNotIn("珍贵的星结卡", ordinary_cards)

    def test_ordinary_never_uses_high_tier_when_pool_empty(self):
        eggs = [EggStock("普通的恩赞奇波蛋", 1, traits=["闪光"])]
        cards = {"珍贵的星结卡": 2, "无瑕的星结卡": 1}
        r = plan_hatch(eggs, cards, free_slots=2)
        self.assertEqual(r["plan"], [])
        self.assertIn("缺普通蛋卡池", r["deferred"][0]["reason"])

    def test_slots_limited_keeps_affixed_and_defers_plain(self):
        eggs = [EggStock("普通的恩赞奇波蛋", 3), EggStock("普通的恩赞奇波蛋", 1, traits=["星彩"])]
        cards = {"普通的星结卡": 3}
        r = plan_hatch(eggs, cards, free_slots=1)
        self.assertEqual(len(r["plan"]), 1)
        self.assertIn("星彩", r["plan"][0]["reason"])
        self.assertEqual(len(r["deferred"]), 3)

    def test_preference_orders_star_and_flash(self):
        eggs = [EggStock("普通的恩赞奇波蛋", 1, traits=["星彩"]), EggStock("普通的恩赞奇波蛋", 1, traits=["闪光"])]
        cards = {"普通的星结卡": 2}
        r_star = plan_hatch(eggs, cards, 2, preference="星彩")
        r_flash = plan_hatch(eggs, cards, 2, preference="闪光")
        self.assertIn("星彩", r_star["plan"][0]["reason"])
        self.assertIn("闪光", r_flash["plan"][0]["reason"])

    def test_special_egg_fallback_when_no_rainbow(self):
        eggs = [EggStock("稀有奇波蛋", 1, ordinary=False)]
        cards = {"无瑕的星结卡": 1, "鎏光的星结卡": 1}
        r = plan_hatch(eggs, cards, 2)
        self.assertEqual(r["plan"][0]["card"], "无瑕的星结卡")
        self.assertIn("幻彩冲突", r["plan"][0]["reason"])

    def test_player_requested_first(self):
        eggs = [EggStock("普通的恩赞奇波蛋", 1), EggStock("普通的恩赞奇波蛋", 1, traits=["星彩"])]
        cards = {"普通的星结卡": 2}
        r = plan_hatch(eggs, cards, 1, requested=["普通的恩赞奇波蛋"])
        self.assertEqual(r["plan"][0]["reason"], "玩家指定蛋；使用普通的星结卡")


class TestR3PaipaiAndTable(unittest.TestCase):
    def test_grind_and_gold_only(self):
        r = plan_paipai(3, 0, {"磨坊": 1}, ["派派酥", "双色派派糖"])
        self.assertEqual(r["grind"]["qty"], 3)
        self.assertEqual(r["cook"]["quality"], "臻品")
        self.assertEqual(r["cook"]["dish"], "臻品派派酥")
        self.assertEqual(r["cook"]["qty"], 3)
        self.assertTrue(r["gold_only_ok"])

    def test_no_fallback_quality_when_ingredients_short(self):
        r = plan_paipai(0, 2, {}, ["派派酥"], ingredient_limits={"金麦": 0})
        self.assertIsNone(r["cook"])
        self.assertTrue(any("不降档" in n for n in r["notes"]))

    def test_table_food_common_only_and_highest_satiety(self):
        cands = [
            {"name": "金麦面包", "ingredients": ["金麦"], "satiety": 36},
            {"name": "玉米煎饼", "ingredients": ["丰盈玉米", "蛋"], "satiety": 48},
            {"name": "豪华料理", "ingredients": ["稀有香草"], "satiety": 99},
        ]
        r = choose_table_food(True, cands, ["金麦", "丰盈玉米", "蛋"])
        self.assertEqual(r["food"], "玉米煎饼")
        r2 = choose_table_food(True, cands, ["金麦", "丰盈玉米", "蛋"], observed_satiety={"金麦面包": 70})
        self.assertEqual(r2["food"], "金麦面包")
        r3 = choose_table_food(True, cands, ["金麦"], override="豪华料理")
        self.assertIsNone(r3["food"])

    def test_table_single_type_invariant(self):
        self.assertIsNotNone(plan_table_add(True, [], "金麦面包")["add"])
        self.assertIsNotNone(plan_table_add(True, ["金麦面包"], "金麦面包")["add"])
        self.assertIsNone(plan_table_add(True, ["玉米煎饼"], "金麦面包")["add"])


class TestR4Farmland(unittest.TestCase):
    def test_cap_waits_for_player_request(self):
        r = farmland_gate(100, 100)
        self.assertEqual(r["state"], "needs_request")
        self.assertIsNone(r["action"])
        self.assertFalse(r["auto_change"])
        r2 = farmland_gate(100, 100, request_target=90)
        self.assertEqual(r2["action"]["target"], 90)
        self.assertEqual(r2["state"], "requested")

    def test_below_cap_no_auto_expand(self):
        r = farmland_gate(40, 100)
        self.assertEqual(r["state"], "below_cap")
        self.assertIsNone(r["action"])


class TestR5Totem(unittest.TestCase):
    def test_all_placed_never_auto_upgrade(self):
        r = totem_gate(10, 10)
        self.assertEqual(r["state"], "all_placed")
        self.assertIsNone(r["action"])
        self.assertFalse(r["auto_upgrade"])
        r2 = totem_gate(10, 10, request="把炽烈图腾升到 15 级")
        self.assertEqual(r2["action"]["type"], "upgrade_totem")


class TestR7Pets(unittest.TestCase):
    def test_locked_and_only_player_changes(self):
        workers = [{"post": "采矿", "pet": "炽龙仔"}, {"post": "伐木", "pet": "电锯螳"}]
        r = pet_duty_plan(workers)
        self.assertEqual(r["changes"], [])
        self.assertEqual(len(r["locked"]), 2)
        r2 = pet_duty_plan(workers, [{"post": "采矿", "pet": "新宠"}], 4)
        self.assertEqual(r2["changes"], [{"post": "采矿", "pet": "新宠"}])
        self.assertEqual(r2["locked"][0]["pet"], "炽龙仔")


class TestR8Sales(unittest.TestCase):
    def setUp(self):
        self.report = [MarketLine("煎饼", 120, 100, True), MarketLine("面包", 80, 100, False)]
        self.inv = {"煎饼": 5, "面包": 5, "高价派派酥": 3}

    def test_only_boosted_sold(self):
        r = plan_sales(self.report, self.inv)
        self.assertEqual([(x["name"], x["qty"]) for x in r["sell"]], [("煎饼", 5)])
        self.assertIn("面包", r["skipped_not_boosted"])

    def test_player_extra_sold_by_request(self):
        r = plan_sales(self.report, self.inv, ["高价派派酥*2"])
        names = {x["name"]: x["qty"] for x in r["sell"]}
        self.assertEqual(names["煎饼"], 5)
        self.assertEqual(names["高价派派酥"], 2)
        self.assertEqual(r["skipped_not_boosted"], ["面包"])

    def test_unknown_report_no_default_sales(self):
        r = plan_sales([], self.inv, ["高价派派酥"])
        self.assertEqual([(x["name"], x["qty"]) for x in r["sell"]], [("高价派派酥", 3)])
        self.assertFalse(r["report_known"])


class TestQFS(unittest.TestCase):
    def test_high_to_low(self):
        r = qfs_select({"臻品": 1, "完美": 2, "普通": 10}, 4, ["臻品", "完美", "卓越", "优质", "普通"])
        self.assertEqual(r["picks"], [{"quality": "臻品", "qty": 1}, {"quality": "完美", "qty": 2}, {"quality": "普通", "qty": 1}])
        self.assertEqual(r["shortage"], 0)

    def test_constrained_quality_no_mixing(self):
        r = qfs_select({"臻品": 5, "完美": 1, "普通": 10}, 4, ["臻品", "完美", "卓越", "优质", "普通"], constrained="完美")
        self.assertEqual(r["picks"], [{"quality": "完美", "qty": 1}])
        self.assertEqual(r["shortage"], 3)


if __name__ == "__main__":
    unittest.main()