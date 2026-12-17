"""自动值守引擎：按流程图节点 N00–N13 组织观察、规划、执行、台账与小屏刷新。"""
from __future__ import annotations
from typing import Callable, Optional
from .models import Snapshot, PlayerRequests, PlannedAction, Event, now_ms
from .ledger import Ledger, save_json_atomic, load_json
from .rules import (plan_seed_purchase, plan_hatch, plan_paipai, choose_table_food, plan_table_add,
                    farmland_gate, totem_gate, pet_duty_plan, plan_sales, qfs_select, quality_of)
from .constants import MODULE_NODE


MODULE_ORDER = ["home", "shop", "farm", "mill", "table", "hatch", "totem", "pets", "market"]


class AutomationEngine:
    def __init__(self, backend, baseline, ledger: Ledger, requests: PlayerRequests, snapshot_path, on_event: Optional[Callable[[Event], None]] = None, dry_run: bool = False):
        self.backend = backend
        self.baseline = baseline
        self.ledger = ledger
        self.requests = requests
        self.snapshot_path = snapshot_path
        self.on_event = on_event
        self.dry_run = dry_run
        self.snapshot = Snapshot.from_dict(load_json(snapshot_path, {}))
        self.events: list[Event] = []
        self.observed: set[str] = set()
        self.plans: dict = {}
        self.decoration_blocks: list[str] = []
        self.actions: list[PlannedAction] = []
        self.last_error: Optional[str] = None

    # ------------------------------------------------------------ events
    def emit(self, node: str, level: str, title: str, detail: str = "") -> Event:
        ev = Event(now_ms(), node, level, title, detail)
        self.events.append(ev)
        if len(self.events) > 300:
            del self.events[:-300]
        if self.on_event:
            try:
                self.on_event(ev)
            except Exception:
                pass
        return ev

    # ------------------------------------------------------------ merge observations
    def merge_fields(self, module: str, f: dict) -> None:
        s = self.snapshot
        for k, v in (f or {}).items():
            if v is None:
                continue
            if k in ("farm", "table", "totems") and hasattr(v, "__dataclass_fields__"):
                cur = getattr(s, k)
                for fld in v.__dataclass_fields__:
                    val = getattr(v, fld)
                    if val is None:
                        continue
                    if fld in ("food_types", "crops"):
                        setattr(cur, fld, list(val))
                    else:
                        setattr(cur, fld, val)
            elif k in ("shop_offers", "eggs", "market_report"):
                if k == "shop_offers" and not v:
                    continue
                setattr(s, k, v)
            elif k == "hatch_slots":
                setattr(s, k, list(v))
            elif k == "cards":
                s.cards = {str(a): int(b) for a, b in (v or {}).items()}
            elif k in ("seeds_owned", "inventory"):
                setattr(s, k, {str(a): int(b) for a, b in (v or {}).items() if int(b) > 0})
            elif k == "workers":
                s.workers = list(v)
            else:
                setattr(s, k, v)
        s.touch(module)

    # ------------------------------------------------------------ plan builder (pure given snapshot)
    def _plant_plan(self) -> Optional[dict]:
        snap = self.snapshot
        empty = snap.farm.empty_plots
        if not empty or empty <= 0 or not snap.seeds_owned:
            return None
        stock_by_quality: dict[str, int] = {}
        names_by_quality: dict[str, list[tuple[str, int]]] = {}
        for nm, cnt in snap.seeds_owned.items():
            if int(cnt) <= 0:
                continue
            q = quality_of(nm, self.baseline.quality_order)
            if q is None:
                continue
            stock_by_quality[q] = stock_by_quality.get(q, 0) + int(cnt)
            names_by_quality.setdefault(q, []).append((nm, int(cnt)))
        if not stock_by_quality:
            return None
        sel = qfs_select(stock_by_quality, int(empty), self.baseline.quality_order)
        picks: list[dict] = []
        plots = 0
        for pk in sel["picks"]:
            need = int(pk["qty"])
            q = pk["quality"]
            for nm, cnt in names_by_quality.get(q, []):
                if need <= 0:
                    break
                take = min(cnt, need)
                if take > 0:
                    picks.append({"name": nm, "quality": q, "packs": take})
                    need -= take
                    plots += take
        return {"picks": picks, "plots": plots} if picks else None

    def build_actions(self) -> list[PlannedAction]:
        snap, req, B = self.snapshot, self.requests, self.baseline
        rules = B.rules
        actions: list[PlannedAction] = []
        self.plans = {}
        self.decoration_blocks = []

        def guard(name: str) -> bool:
            if name and B.is_decoration(str(name)):
                self.decoration_blocks.append(str(name))
                self.emit("G6", "warn", "装饰拦截", f"已拦截装饰动作：{name}（R6 所有装饰都不做）")
                return True
            return False

        def add(module: str, verb: str, target: dict, reason: str, node: Optional[str] = None, risk: str = "mutating"):
            actions.append(PlannedAction(node or MODULE_NODE.get(module, "N13"), module, verb, target, reason, risk))

        # N05 栗栗花小铺（R2）
        if "shop" in self.observed and snap.coins is not None and snap.level is not None and snap.shop_offers:
            p = plan_seed_purchase(snap.coins, snap.level, snap.shop_offers, rules["shop"]["stockout_tags"])
            self.plans["shop"] = p
            if p["mode"] in ("today_only", "max_spend"):
                for b in p["buys"]:
                    if guard(b["name"]):
                        continue
                    add("shop", "buy_seed", {"name": b["name"], "qty": b["qty"], "price": b["price"]}, b["reason"])
        else:
            self.plans["shop"] = {"mode": "unknown", "buys": [], "notes": ["店铺数据/硬币/等级未识别：暂停购买"]}

        # N06 农田（R4）
        if "farm" in self.observed:
            gate = farmland_gate(snap.farm.current, snap.farm.cap, req.farmland_target, req.farmland_keep, {"旱田": 0, "良田": 0})
            self.plans["farm_gate"] = gate
            if gate["action"]:
                add("farm", "adjust_land", gate["action"], gate["message"])
            f = snap.farm
            if f.ripe_plots:
                add("farm", "harvest", {"qty": int(f.ripe_plots)}, f"收取成熟作物 ×{f.ripe_plots}")
            if f.dry_plots:
                add("farm", "water", {"qty": int(f.dry_plots)}, f"浇水 ×{f.dry_plots}")
            pp = self._plant_plan()
            self.plans["plant"] = pp
            if pp:
                add("farm", "plant", pp, "按品质优先（臻品→普通）播种" )
        else:
            self.plans["farm_gate"] = {"state": "unknown", "action": None, "message": "农田数据未识别"}

        # N07 派派磨粉 + 金色料理（R3a）
        if "mill" in self.observed:
            pp = plan_paipai(snap.paipai, snap.paipai_powder, {"磨坊": int(snap.mills or 0)}, B.paipai.get("flour_dish_bases", []), B.gold_quality)
            self.plans["paipai"] = pp
            if pp.get("grind"):
                add("mill", "grind", pp["grind"], pp["grind"]["reason"])
            if pp.get("cook"):
                add("mill", "cook_gold", pp["cook"], pp["cook"]["reason"])
        else:
            self.plans["paipai"] = {"grind": None, "cook": None, "notes": ["磨坊/派派数据未识别"]}

        # N08 奇波餐桌（R3b）
        if "table" in self.observed:
            ch = choose_table_food(snap.table.placed, B.table_candidates, B.common_ingredients, req.table_food_override)
            ta = plan_table_add(snap.table.placed, snap.table.food_types, ch.get("food"))
            self.plans["table_food"] = ch
            self.plans["table_add"] = ta
            if ch.get("food") and ta.get("add"):
                add("table", "table_add", ta["add"], ch.get("reason", ""))
        else:
            self.plans["table_food"] = {"food": None, "reason": "餐桌数据未识别"}
            self.plans["table_add"] = {"add": None, "reason": "餐桌数据未识别"}

        # N09 孵化桩（R1）
        if "hatch" in self.observed:
            free = sum(1 for sl in snap.hatch_slots if sl.get("state") == "empty") if snap.hatch_slots else None
            ready = [sl for sl in snap.hatch_slots if sl.get("state") == "ready"]
            if ready:
                add("hatch", "claim_eggs", {"slots": [sl.get("index") for sl in ready]}, f"领取孵化完成 ×{len(ready)}")
            hp = plan_hatch(snap.eggs, snap.cards, free or 0, req.hatch_preference, req.hatch_egg_request, B.card_order, B.ordinary_pool)
            self.plans["hatch"] = hp
            if free is None:
                self.plans["hatch"] = {"plan": [], "deferred": [], "notes": ["槽位状态未识别，暂停孵化"]}
            elif hp["plan"]:
                add("hatch", "hatch_batch", {"items": hp["plan"]}, "R1 词条/卡池/槽位调整：" + "；".join(f"{x['egg']}→{x['card']}" for x in hp["plan"]))
        else:
            self.plans["hatch"] = {"plan": [], "deferred": [], "notes": ["孵化桩数据未识别"]}

        # N10 图腾柱（R5）
        if "totem" in self.observed:
            tg = totem_gate(snap.totems.placed, snap.totems.total, req.totem_upgrade_request or "")
            self.plans["totem_gate"] = tg
            if tg["action"]:
                add("totem", "upgrade_totem", tg["action"], tg["message"])
        else:
            self.plans["totem_gate"] = {"state": "unknown", "action": None, "message": "图腾数据未识别"}

        # N11 工作奇波（R7）
        if "pets" in self.observed:
            pd = pet_duty_plan(snap.workers, req.pet_changes, snap.worker_posts_total)
            self.plans["pets"] = pd
            for ch in pd["changes"]:
                add("pets", "change_pet", ch, pd["note"])
        else:
            self.plans["pets"] = {"changes": [], "locked": snap.workers, "empty_posts": [], "note": "工作奇波数据未识别"}

        # N12 货品出售（R8）
        if "market" in self.observed:
            ps = plan_sales(snap.market_report, snap.inventory, req.sell_extra)
            self.plans["sales"] = ps
            for it in ps["sell"]:
                if guard(it["name"]):
                    continue
                add("market", "sell", {"name": it["name"], "qty": it["qty"]}, it["reason"])
        else:
            self.plans["sales"] = {"sell": [], "skipped_not_boosted": [], "report_known": False, "boosted": [], "notes": ["市场/财报数据未识别"]}

        self.plans["decorations_blocked"] = B.decoration_blocked_count
        self.plans["decoration_blocks"] = list(self.decoration_blocks)
        self.actions = actions
        return actions

    def emit_plan_summaries(self) -> None:
        p = self.plans
        sp = p.get("shop") or {}
        self.emit("N05", "info", "R2 店铺判定", f"mode={sp.get('mode', '—')} · 计划 {len(sp.get('buys') or [])} 项" + ((" · " + sp["notes"][-1]) if sp.get("notes") else ""))
        fg = p.get("farm_gate") or {}
        self.emit("N06", "info", "R4 耕地闸门", fg.get("message", ""))
        pp = p.get("paipai") or {}
        self.emit("N07", "info", "R3 派派/金色料理", ("磨粉 %s；金色料理 %s" % (pp["grind"]["qty"], pp["cook"]["dish"] + "×" + str(pp["cook"]["qty"]))) if pp.get("grind") and pp.get("cook") else ("；".join(pp.get("notes") or []) or "无待处理"))
        tf = p.get("table_food") or {}
        ta = p.get("table_add") or {}
        self.emit("N08", "info", "R3 餐桌策略", f"{tf.get('food') or '无'} · {ta.get('reason') or tf.get('reason', '')}")
        hp = p.get("hatch") or {}
        self.emit("N09", "info", "R1 孵化判定", f"计划 {len(hp.get('plan') or [])} 枚 · 顺延 {len(hp.get('deferred') or [])} 枚" + ((" · " + "；".join(hp.get("notes") or [])) if hp.get("notes") else ""))
        tg = p.get("totem_gate") or {}
        self.emit("N10", "info", "R5 图腾闸门", tg.get("message", ""))
        pd = p.get("pets") or {}
        self.emit("N11", "info", "R7 工作奇波锁定", f"{len(pd.get('locked') or [])} 只已放置 · {pd.get('note', '')}")
        sl = p.get("sales") or {}
        self.emit("N12", "info", "R8 出售判定", f"财报{'已识别' if sl.get('report_known') else '未识别'} · 提升 {len(sl.get('boosted') or [])} · 计划卖 {len(sl.get('sell') or [])} 项")

    # ------------------------------------------------------------ ledger record
    def _record_ledger(self, a: PlannedAction) -> None:
        t = a.target or {}
        if a.verb == "buy_seed":
            self.ledger.record("bought", t.get("name", ""), int(t.get("qty", 0)))
        elif a.verb == "plant":
            self.ledger.record("planted", "", int(t.get("plots", 0)))
        elif a.verb == "grind":
            self.ledger.record("ground", "", int(t.get("qty", 0)))
        elif a.verb == "cook_gold":
            self.ledger.record("cooked", t.get("dish", ""), int(t.get("qty", 0)))
        elif a.verb == "hatch_batch":
            for it in t.get("items") or []:
                self.ledger.record("hatched", it.get("egg", ""), 1)
        elif a.verb == "sell":
            self.ledger.record("sold", t.get("name", ""), int(t.get("qty", 0)))

    # ------------------------------------------------------------ one full cycle
    def run_cycle(self) -> dict:
        self.observed = set()
        self.plans = {}
        self.decoration_blocks = []
        self.actions = []
        self.last_error = None
        rolled = self.ledger.roll()
        self.emit("N00", "info", "启动一轮", "载入规则/玩家需求/台账" + ("；跨日重置每日账本" if rolled else ""))
        try:
            ok, msg = self.backend.prepare()
        except Exception as e:
            ok, msg = False, str(e)
        self.emit("N01", "info" if ok else "warn", "设备与游戏就绪" if ok else "设备未就绪", msg)
        if not ok:
            self.last_error = msg
            self.emit("N13", "warn", "本轮结束", "设备未就绪，稍后重试")
            self.save()
            return {"ok": False, "error": msg, "actions": 0, "results": [], "plans": self.plans}
        self.emit("N02", "info", "静帧取数", "本地 Windows OCR；不录屏、不留存画面")
        for module in MODULE_ORDER:
            try:
                res = self.backend.observe_module(module)
            except Exception as e:
                res = {"ok": False, "reason": str(e)}
            if res.get("ok"):
                self.merge_fields(module, res.get("fields") or {})
                self.observed.add(module)
                self.snapshot.module_ts[module] = now_ms()
                self.snapshot.sources[module] = "实测"
                self.emit("N03", "info", f"观察 {module}", f"{res.get('screen', '?')} · {len(res.get('lines') or [])} 行")
            else:
                self.emit("N03", "warn", f"观察 {module} 未完成", res.get("reason", "未识别"))
        self.emit("N04", "info", "数据闸门", f"本轮识别模块 {len(self.observed)}/{len(MODULE_ORDER)}；缺失字段的动作自动跳过")
        self.emit("G6", "info", "装饰拦截（R6）", f"全局屏蔽 {self.baseline.decoration_blocked_count} 个装饰设施类型；不制造/不购买/不摆放/不升级/不交付")
        actions = self.build_actions()
        self.emit_plan_summaries()
        results: list[dict] = []
        if actions:
            if self.dry_run:
                results = [{"action": a, "ok": True, "detail": "演练模式（未执行）"} for a in actions]
            else:
                try:
                    results = self.backend.execute(actions)
                except Exception as e:
                    results = [{"action": a, "ok": False, "detail": f"执行异常: {e}"} for a in actions]
        for r in results:
            a = r["action"]
            ok = bool(r.get("ok"))
            self.emit(a.node, "info" if ok else "warn", f"{a.verb} · {a.reason}", r.get("detail", ""))
            self.ledger.log(a.node, a.verb, ok, r.get("detail", ""))
            if ok and not self.dry_run:
                self._record_ledger(a)
        affected = sorted({a.module for a in actions}) if actions and not self.dry_run else []
        for module in affected:
            try:
                res = self.backend.observe_module(module)
            except Exception:
                res = {"ok": False}
            if res.get("ok"):
                self.merge_fields(module, res.get("fields") or {})
                self.snapshot.module_ts[module] = now_ms()
                self.snapshot.sources[module] = "实测"
        if affected:
            self.build_actions()  # refresh next-step plans, do not execute
        self.snapshot.ts = now_ms()
        self.emit("N13", "info", "收尾与调度", f"本轮计划动作 {len(actions)} 项，执行成功 {sum(1 for r in results if r.get('ok'))} 项；刷新小屏并排下一轮")
        self.save()
        return {"ok": True, "actions": len(actions), "executed": sum(1 for r in results if r.get('ok')), "results": [{"node": r["action"].node, "module": r["action"].module, "verb": r["action"].verb, "ok": bool(r.get("ok")), "detail": r.get("detail", "")} for r in results], "plans": self.plans}

    def save(self) -> None:
        save_json_atomic(self.snapshot_path, self.snapshot.to_dict())
        try:
            self.ledger.save()
        except Exception:
            pass
