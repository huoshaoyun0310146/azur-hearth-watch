"""本地沙盘后端：用合成画面文字走同一套 OCR 解析/规则/引擎，做端到端演练（不碰真机）。"""
from __future__ import annotations
import copy
from .models import OcrLine, ShopOffer, EggStock, FarmState, TableState, TotemState, MarketLine, Snapshot
from .parsers import classify_screen, parse_screen
from .constants import QUALITY_ORDER


def L(text: str, x: int, y: int, size: int = 26) -> OcrLine:
    w = max(10, int(len(text) * size * 0.95))
    h = size
    return OcrLine(text=text, x=x, y=y, w=w, h=h, words=[])


class SandboxBackend:
    name = "sandbox"

    def __init__(self, baseline):
        self.baseline = baseline
        self.frame_size = (2510, 1156)
        self.screen = "home"
        self.s = {
            "level": 45, "coins": 1200,
            "seeds_owned": {"臻品派派种子": 3, "完美金麦种子": 2, "金麦种子*10": 2},
            "shop_offers": [
                ShopOffer("金麦种子*10", 10, stock=2, available_today=True, will_not_return=True),
                ShopOffer("新月薯种子*10", 40, stock=1, available_today=True, will_not_return=True),
                ShopOffer("星语果树种子", 5000, stock=1, available_today=True, will_not_return=False),
                ShopOffer("源脉果树种子", 5000, stock=1, available_today=True, will_not_return=False),
            ],
            "farm": FarmState(current=50, cap=50, dry_plots=2, ripe_plots=3, empty_plots=2, crops=["派派", "金麦"]),
            "paipai": 4, "paipai_powder": 0, "mills": 1,
            "table": TableState(placed=True, food_types=[]),
            "eggs": [
                EggStock("普通的恩赞奇波蛋", 2),
                EggStock("普通的恩赞奇波蛋", 1, traits=["星彩"]),
                EggStock("普通的恩赞奇波蛋", 1, traits=["闪光"]),
                EggStock("稀有奇波蛋", 1, ordinary=False),
            ],
            "cards": {"普通的星结卡": 2, "精美的星结卡": 1, "幻彩的星结卡": 1},
            "hatch_slots": [{"index": 1, "state": "empty"}, {"index": 2, "state": "empty"}, {"index": 3, "state": "empty"}],
            "totems": TotemState(placed=10, total=10),
            "workers": [{"post": "采矿", "pet": "炽龙仔"}, {"post": "伐木", "pet": "电锯螳"}],
            "worker_posts_total": 4,
            "inventory": {"煎饼": 5, "面包": 3, "派派酥": 2},
            "market_report": [MarketLine("煎饼", 120, 100, True), MarketLine("面包", 80, 100, False), MarketLine("派派酥", 160, 120, True)],
        }
        self.current_module = "home"

    def reset(self):
        self.__init__(self.baseline)

    def prepare(self):
        return True, "沙盘就绪"

    def _lines(self, module: str) -> list[OcrLine]:
        s = self.s
        lines: list[OcrLine] = []
        if module == "home":
            lines += [L("星临者的家园 45", 600, 55, 30), L(f"闪亮的硬币 {s['coins']}", 500, 120, 30), L("UID:142016787", 200, 1100, 24)]
        elif module == "shop":
            lines += [L("栗栗花小铺 种子商店", 100, 70, 34), L(f"闪亮的硬币 {s['coins']}", 900, 70, 28), L("家园等级 45", 1400, 70, 28)]
            y = 260
            for o in s["shop_offers"]:
                lines.append(L(o.name, 100, y))
                if o.price is not None:
                    lines.append(L(f"售价 {o.price} 硬币", 520, y))
                if o.stock is not None:
                    lines.append(L(f"限购 {o.stock}", 820, y))
                lines.append(L("今日下架" if o.will_not_return else "常驻", 1080, y))
                y += 90
        elif module == "farm":
            f = s["farm"]
            lines += [L("农田 耕地", 100, 70, 34), L(f"耕地 {f.current}/{f.cap}", 200, 160, 30), L(f"可收取 {f.ripe_plots or 0} 缺水 {f.dry_plots or 0} 空地 {f.empty_plots or 0}", 200, 240, 28), L("作物:" + "、".join(f.crops), 200, 320, 28)]
        elif module == "mill":
            lines += [L("磨坊 研磨", 100, 70, 34), L(f"派派 {s['paipai']}", 200, 180, 30), L(f"派派粉 {s['paipai_powder']}", 500, 180, 30)]
        elif module == "table":
            foods = "、".join(s["table"].food_types) if s["table"].food_types else "无"
            lines += [L("奇波餐桌 饱腹值", 100, 70, 34), L("当前食物: " + foods, 200, 180, 28)]
        elif module == "hatch":
            lines += [L("孵化桩", 100, 60, 34), L("槽位1 " + self._slot_text(1), 100, 140, 26), L("槽位2 " + self._slot_text(2), 100, 200, 26), L("槽位3 " + self._slot_text(3), 100, 260, 26)]
            y = 360
            for e in s["eggs"]:
                if e.count <= 0:
                    continue
                lines.append(L(f"{e.name} {e.count}个", 100, y))
                if e.traits:
                    lines.append(L("词条: " + " ".join(e.traits) + "概率提升", 620, y))
                y += 60
            y = 360
            for cn, n in s["cards"].items():
                if n > 0:
                    lines.append(L(f"{cn} {n}张", 1300, y))
                    y += 50
            lines.append(L("持有种子", 1900, 360))
            yy = 420
            for nm, n in s["seeds_owned"].items():
                lines.append(L(f"{nm}×{n}", 1900, yy))
                yy += 50
        elif module == "totem":
            t = s["totems"]
            lines += [L("图腾柱", 100, 70, 34), L(f"图腾柱 已放置 {t.placed}/{t.total}", 200, 170, 28), L("全部放置", 200, 240, 26)]
        elif module == "pets":
            lines += [L("工作奇波 派驻", 100, 70, 34), L(f"岗位总数 {s['worker_posts_total']}", 200, 150, 26)]
            y = 230
            for w in s["workers"]:
                lines.append(L(f"岗位: {w['post']} | 奇波: {w['pet']}", 200, y))
                y += 60
        elif module == "market":
            lines.append(L("今日行情 财报", 100, 70, 34))
            lines.append(L("库存 " + " ".join(f"{k}×{v}" for k, v in s["inventory"].items() if v > 0), 900, 70, 24))
            y = 180
            for mline in s["market_report"]:
                if mline.base is not None:
                    mark = "↑" if mline.boosted else ""
                    lines.append(L(f"{mline.name} {mark} {mline.price} 基价 {mline.base}", 200, y))
                else:
                    lines.append(L(f"{mline.name} ↑ {mline.price}", 200, y))
                y += 60
        return lines

    def _slot_text(self, idx: int) -> str:
        for sl in self.s["hatch_slots"]:
            if sl.get("index") == idx:
                return {"empty": "空", "incubating": "孵化中", "ready": "可领取"}.get(sl.get("state"), "未知")
        return "未知"

    def observe_module(self, module: str):
        self.current_module = module
        lines = self._lines(module)
        screen = classify_screen(lines)
        fields = parse_screen(lines, screen, self.baseline.rules)
        return {"ok": True, "module": module, "screen": screen, "fields": fields, "lines": lines}

    def execute(self, actions):
        results = []
        for a in actions:
            try:
                ok, detail = self._apply(a)
            except Exception as e:
                ok, detail = False, f"沙盘动作异常: {e}"
            results.append({"action": a, "ok": ok, "detail": detail})
        return results

    def _apply(self, a):
        s = self.s
        v, t = a.verb, a.target or {}
        if v == "buy_seed":
            o = next((x for x in s["shop_offers"] if x.name == t.get("name")), None)
            if not o:
                return False, "未找到商品"
            qty = int(t.get("qty", 0))
            price = int(o.price or 0)
            if qty <= 0 or (o.stock is not None and qty > o.stock):
                return False, "数量超过限购"
            cost = qty * price
            if cost > s["coins"]:
                return False, "硬币不足"
            s["coins"] -= cost
            if o.stock is not None:
                o.stock -= qty
            s["seeds_owned"][o.name] = s["seeds_owned"].get(o.name, 0) + qty
            return True, f"购入 {o.name} ×{qty}，花费 {cost}，余额 {s['coins']}"
        if v == "harvest":
            n = int(t.get("qty", 0))
            s["farm"].ripe_plots = max(0, (s["farm"].ripe_plots or 0) - n)
            return True, f"收取成熟作物 {n} 块"
        if v == "water":
            n = int(t.get("qty", 0))
            s["farm"].dry_plots = max(0, (s["farm"].dry_plots or 0) - n)
            return True, f"浇水 {n} 块"
        if v == "plant":
            picks = t.get("picks") or []
            plots = int(t.get("plots", 0))
            for p in picks:
                nm = p.get("name")
                if s["seeds_owned"].get(nm, 0) < p.get("packs", 0):
                    return False, f"种子不足: {nm}"
            for p in picks:
                s["seeds_owned"][p["name"]] -= p["packs"]
            s["farm"].empty_plots = max(0, (s["farm"].empty_plots or 0) - plots)
            return True, f"按品质优先播种 {plots} 块: " + "、".join(f"{p['name']}×{p['packs']}" for p in picks)
        if v == "adjust_land":
            target = int(t.get("target"))
            if s["farm"].cap is not None and target > s["farm"].cap:
                return False, "超过耕地上限"
            s["farm"].current = target
            return True, f"按玩家需求将耕地调整为 {target}"
        if v == "grind":
            qty = int(t.get("qty", 0))
            if qty > s["paipai"]:
                return False, "派派不足"
            s["paipai"] -= qty
            s["paipai_powder"] += qty
            return True, f"派派磨粉 {qty} → 派派粉 {s['paipai_powder']}"
        if v == "cook_gold":
            if t.get("quality") != "臻品":
                return False, "规则拦截：派派粉只做金色（臻品）食物"
            qty = int(t.get("qty", 0))
            if qty > s["paipai_powder"]:
                return False, "派派粉不足"
            s["paipai_powder"] -= qty
            dish = t.get("dish")
            s["inventory"][dish] = s["inventory"].get(dish, 0) + qty
            return True, f"制作 {dish} ×{qty}（只做金色）"
        if v == "table_add":
            if not s["table"].placed:
                return False, "餐桌未放置"
            dish = t.get("dish")
            cur = list(s["table"].food_types)
            if any(x != dish for x in cur):
                return False, "餐桌已有其它食物，不混加"
            if dish not in cur:
                cur.append(dish)
            s["table"].food_types = cur
            return True, f"餐桌添加 {dish} ×{t.get('qty', 1)}（单一类型）"
        if v == "hatch_batch":
            items = t.get("items") or []
            slots = [x for x in s["hatch_slots"] if x.get("state") == "empty"]
            if len(items) > len(slots):
                return False, "空槽不足"
            for it in items:
                egg = next((e for e in s["eggs"] if e.name == it.get("egg") and e.count > 0), None)
                if not egg:
                    return False, f"蛋不足: {it.get('egg')}"
                card = it.get("card")
                if s["cards"].get(card, 0) <= 0:
                    return False, f"星结卡不足: {card}"
            for it, sl in zip(items, slots):
                egg = next(e for e in s["eggs"] if e.name == it['egg'] and e.count > 0)
                egg.count -= 1
                s["cards"][it["card"]] -= 1
                sl["state"] = "incubating"
            return True, "孵化: " + "；".join(f"{it['egg']}→{it['card']}" for it in items)
        if v == "claim_eggs":
            n = 0
            for sl in s["hatch_slots"]:
                if sl.get("state") == "ready":
                    sl["state"] = "empty"
                    n += 1
            return True, f"领取孵化完成 {n} 个"
        if v == "upgrade_totem":
            return True, f"已按玩家需求记录图腾升级：{t.get('request')}"
        if v == "change_pet":
            post = t.get("post")
            for w in s["workers"]:
                if w.get("post") == post:
                    w["pet"] = t.get("pet")
                    return True, f"按玩家需求把岗位 {post} 改为 {t.get('pet')}"
            return False, "未找到岗位"
        if v == "sell":
            nm = t.get("name")
            qty = int(t.get("qty", 0))
            if s["inventory"].get(nm, 0) < qty:
                return False, "库存不足"
            m = next((x for x in s["market_report"] if x.name == nm), None)
            price = (m.price if m and m.price is not None else (m.base if m and m.base is not None else 0)) or 0
            s["inventory"][nm] -= qty
            s["coins"] += qty * price
            return True, f"出售 {nm} ×{qty}，收入 {qty * price}，余额 {s['coins']}"
        return False, f"沙盘不支持动作: {v}"
