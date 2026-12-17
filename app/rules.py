"""纯规则引擎：实现用户 8 条硬规则 + 品质优先(QFS) + 星结卡分配。

所有函数只依赖入参与配置，不访问设备/网络，便于单元测试与流程图逐节点核对。
"""
from __future__ import annotations
from typing import Any, Optional
from .models import ShopOffer, EggStock, MarketLine, HatchPlan, FarmState, TotemState, TableState


# ---------------------------------------------------------------- R6 装饰拦截
def is_decoration(name: str, kind: str = "", facility_type: str = "") -> bool:
    """R6：所有装饰都不做。以游戏数据的 type 为准，名称兜底。"""
    if (facility_type or "") == "装饰" or (kind or "") == "装饰":
        return True
    if name and (name.startswith("装饰") or "装饰" in name):
        return True
    return False


def filter_decorations(items: list[dict], name_key: str = "name", type_key: str = "type") -> tuple[list[dict], list[dict]]:
    """返回 (保留, 被拦截)。被拦截项永远不得进入任何自动动作。"""
    kept, blocked = [], []
    for it in items:
        if is_decoration(str(it.get(name_key, "")), str(it.get("kind", "")), str(it.get(type_key, ""))):
            blocked.append(it)
        else:
            kept.append(it)
    return kept, blocked


# ---------------------------------------------------------------- QFS 品质优先
def quality_of(name: str, order: list[str]) -> Optional[str]:
    for q in order:
        if name.startswith(q):
            return q
    return None


def qfs_select(stock_by_quality: dict[str, int], need: int, order: list[str], constrained: Optional[str] = None) -> dict:
    """QFS：默认从高到低取用；界面限定品质时只用该品质，不足记缺口，不混用。"""
    picks: list[dict] = []
    remaining = max(0, int(need or 0))
    if remaining == 0:
        return {"picks": picks, "shortage": 0}
    if constrained:
        if constrained in order:
            take = min(int(stock_by_quality.get(constrained, 0) or 0), remaining)
            if take > 0:
                picks.append({"quality": constrained, "qty": take})
                remaining -= take
        return {"picks": picks, "shortage": remaining}
    for q in order:
        if remaining <= 0:
            break
        take = min(int(stock_by_quality.get(q, 0) or 0), remaining)
        if take > 0:
            picks.append({"quality": q, "qty": take})
            remaining -= take
    return {"picks": picks, "shortage": remaining}


# ---------------------------------------------------------------- R2 栗栗花小铺
def _units_per_pack(name: str) -> int:
    import re
    m = re.search(r"[×xX*]\s*(\d+)", name)
    if m:
        return max(1, int(m.group(1)))
    m = re.search(r"(\d+)\s*[个份袋包]", name)
    if m:
        return max(1, int(m.group(1)))
    return 1


def plan_seed_purchase(coins: Optional[int], level: Optional[int], offers: list[ShopOffer], stockout_tags: Optional[list[str]] = None) -> dict:
    """R2：只买“当天可购买且之后不再出售”的种子；若没有这类种子，按现有硬币实时最大化购买。

    - 只处理种子（is_seed）且今日可买（available_today）；未达解锁等级/售罄/价格未知的不买。
    - 主分支 today_only：仅处理 will_not_return=True 的种子，不动任何其它商品。
    - 回退分支 max_spend：按“每颗种子的硬币单价”从低到高买，买满库存直到硬币不足（最大化购买的种子颗数）。
    """
    stockout_tags = stockout_tags or []
    notes: list[str] = []
    if coins is None or level is None:
        return {"mode": "unknown", "buys": [], "total_cost": 0, "leftover": coins, "notes": ["硬币或等级尚未识别，暂停购买"]}
    eligible: list[ShopOffer] = []
    for o in offers:
        if not o.is_seed or not o.available_today:
            continue
        if o.price is None or o.price < 0:
            notes.append(f"{o.name}: 价格未知，跳过")
            continue
        if (o.min_level or 1) > level:
            notes.append(f"{o.name}: 未达解锁等级 Lv.{o.min_level}")
            continue
        if any(tag in (o.raw or "") for tag in stockout_tags):
            notes.append(f"{o.name}: 已售罄/已达上限")
            continue
        if o.stock is not None and o.stock <= 0:
            notes.append(f"{o.name}: 库存为 0")
            continue
        eligible.append(o)
    today_only = [o for o in eligible if o.will_not_return]
    budget = int(coins)
    buys: list[dict] = []
    spent = 0
    if today_only:
        mode = "today_only"
        for o in sorted(today_only, key=lambda x: (x.min_level or 1, x.price or 0, x.name)):
            price = int(o.price or 0)
            stock = o.stock
            if price == 0:
                qty = stock if stock is not None else 1
            elif stock is None:
                qty = 1  # 库存未知时只买一份，避免超买
                notes.append(f"{o.name}: 库存未识别，先买 1 份")
            else:
                qty = min(int(stock), budget // price)
            if qty <= 0:
                notes.append(f"{o.name}: 硬币不足（需 {price}，余 {budget}）")
                continue
            cost = qty * price
            if cost > budget:
                qty = budget // price if price > 0 else qty
                cost = qty * price
            if qty <= 0:
                notes.append(f"{o.name}: 硬币不足")
                continue
            buys.append({"name": o.name, "price": price, "qty": qty, "units": qty * _units_per_pack(o.name), "cost": cost, "reason": "今日限定·之后不再出售"})
            budget -= cost
            spent += cost
        notes.append("发现今日限定种子：只购买这类种子，其余不买")
    elif eligible:
        mode = "max_spend"
        notes.append("今日没有“之后不再出售”的种子：按现有硬币最大化购买")
        ranked = sorted(eligible, key=lambda o: ((o.price or 0) / max(1, _units_per_pack(o.name)), (o.price or 0), o.name))
        for o in ranked:
            price = int(o.price or 0)
            stock = o.stock
            if price == 0:
                qty = stock if stock is not None else 1
            elif stock is None:
                qty = budget // price
            else:
                qty = min(int(stock), budget // price)
            if qty <= 0:
                continue
            cost = qty * price
            buys.append({"name": o.name, "price": price, "qty": qty, "units": qty * _units_per_pack(o.name), "cost": cost, "reason": "硬币最大化购买"})
            budget -= cost
            spent += cost
        if not buys:
            mode = "none"
    else:
        mode = "none"
        notes.append("今日没有可购买的种子或硬币不足")
    return {"mode": mode, "buys": buys, "total_cost": spent, "leftover": budget, "notes": notes}


# ---------------------------------------------------------------- R1 孵化（词条 + 星结卡）
DEFAULT_CARD_ORDER = ["幻彩的星结卡", "无瑕的星结卡", "鎏光的星结卡", "卓然的星结卡", "闪耀的星结卡", "出众的星结卡", "珍贵的星结卡", "精美的星结卡", "奇特的星结卡", "普通的星结卡"]
DEFAULT_ORDINARY_POOL = ["普通的星结卡", "奇特的星结卡", "精美的星结卡"]


def _egg_weight(e: EggStock, preference: str, requested: set[str]) -> tuple[int, str]:
    if e.name in requested:
        return 1000, "玩家指定蛋"
    traits = set(e.traits or [])
    if not e.ordinary:
        return 100, "奇波蛋（非普通）"
    if traits & {"星彩", "闪光"}:
        w = 200
        reasons = []
        if "星彩" in traits:
            w += 40
            reasons.append("星彩")
        if "闪光" in traits:
            w += 30
            reasons.append("闪光")
        if preference == "星彩" and "星彩" in traits:
            w += 20
        if preference == "闪光" and "闪光" in traits:
            w += 20
        return w, "普通蛋词条:" + "+".join(reasons)
    return 10, "普通蛋（无词条）"


def plan_hatch(eggs: list[EggStock], cards: dict[str, int], free_slots: int, preference: str = "均衡", requested: Optional[list[str]] = None, card_order: Optional[list[str]] = None, ordinary_pool: Optional[list[str]] = None) -> dict:
    """R1 + 星结卡规则。

    - 普通蛋只用白/绿/蓝卡（普通的/奇特的/精美的星结卡），绝不使用珍贵及以上或幻彩。
    - 普通蛋带闪光/星彩词条：按玩家真实槽位/卡库存/偏好调整优先级；词条蛋优先生成，
      且优先获得普通卡池中最高可用卡（蓝→绿→白）以提高结果；无词条普通蛋用 白→绿→蓝。
    - 奇波蛋首选幻彩，冲突（无库存）按卡序顺延下一张；全部不可用→不孵化。
    - 槽位不足时：指定蛋 > 词条普通蛋 > 奇波蛋 > 普通蛋；同等按列表顺序。
    - 无卡则不孵化、不消耗蛋；缺卡/槽位不足写入 deferred。
    """
    card_order = card_order or DEFAULT_CARD_ORDER
    ordinary_pool = ordinary_pool or DEFAULT_ORDINARY_POOL
    requested_set = set(requested or [])
    pool = {k: int(v) for k, v in (cards or {}).items() if int(v) > 0}
    slots = max(0, int(free_slots or 0))
    instances: list[tuple[int, EggStock]] = []
    idx = 0
    for e in eggs or []:
        for _ in range(max(0, int(e.count or 0))):
            instances.append((idx, e))
            idx += 1
    weighted = []
    for i, e in instances:
        w, why = _egg_weight(e, preference, requested_set)
        weighted.append((w, i, e, why))
    weighted.sort(key=lambda t: (-t[0], t[1]))
    plan: list[dict] = []
    deferred: list[dict] = []
    notes: list[str] = []
    if preference not in ("均衡", "星彩", "闪光"):
        notes.append(f"未知孵化偏好 {preference}，按均衡处理")
    ordinary_best = list(reversed(ordinary_pool))  # 蓝→绿→白（最高优先）
    for w, i, e, why in weighted:
        if len(plan) >= slots:
            deferred.append({"egg": e.name, "weight": w, "reason": "槽位不足", "detail": why})
            continue
        if e.ordinary:
            preference_cards = ordinary_best if (set(e.traits or []) & {"星彩", "闪光"}) else list(ordinary_pool)
            chosen = next((c for c in preference_cards if pool.get(c, 0) > 0), None)
            if not chosen:
                deferred.append({"egg": e.name, "weight": w, "reason": "缺普通蛋卡池（白/绿/蓝）——绝不用高阶卡", "detail": why})
                continue
            pool[chosen] -= 1
            plan.append({"slot": len(plan) + 1, "egg": e.name, "card": chosen, "weight": w, "reason": why + "；使用" + chosen})
        else:
            chosen = next((c for c in card_order if pool.get(c, 0) > 0), None)
            if not chosen:
                deferred.append({"egg": e.name, "weight": w, "reason": "缺可用星结卡", "detail": why})
                continue
            pool[chosen] -= 1
            why2 = why + ("；幻彩可用" if chosen == "幻彩的星结卡" else "；幻彩冲突，顺延至下一张可用卡")
            plan.append({"slot": len(plan) + 1, "egg": e.name, "card": chosen, "weight": w, "reason": why2})
    for name in requested_set:
        if name not in {e.name for _, e in instances}:
            notes.append(f"玩家指定蛋“{name}”不在库存中")
    return {"plan": plan, "deferred": deferred, "notes": notes, "free_slots": slots, "cards_left": {k: v for k, v in pool.items() if v > 0}}


# ---------------------------------------------------------------- R3 派派粉 / 金色食物 / 餐桌
def plan_paipai(paipai: Optional[int], powder: Optional[int], facilities: dict[str, int], gold_dishes: list[str], gold_quality: str = "臻品", ingredient_limits: Optional[dict[str, int]] = None) -> dict:
    """R3a：派派磨成粉后只做金色（臻品）食物。

    - 有派派且磨坊已放置 → 磨粉（派派 → 派派粉）。
    - 派派粉只允许用于 gold_dishes 的“臻品”档；原料不足记录缺口，绝不降档制作。
    """
    notes: list[str] = []
    grind = None
    p = int(paipai or 0)
    if p > 0:
        if facilities.get("磨坊", 0) > 0:
            grind = {"from": "派派", "to": "派派粉", "qty": p, "reason": "派派磨粉，粉只做金色食物"}
        else:
            notes.append("有派派但磨坊未放置/未识别，无法磨粉")
    total_powder = int(powder or 0) + (grind["qty"] if grind else 0)
    cook = None
    if total_powder > 0:
        if not gold_dishes:
            notes.append("规则配置缺少派派粉金色料理清单")
        else:
            base = gold_dishes[0]
            qty = total_powder
            if ingredient_limits:
                qty = min([qty] + [int(ingredient_limits.get(k, 0) or 0) for k in ingredient_limits])
            if qty > 0:
                cook = {"dish": gold_quality + base, "base": base, "quality": gold_quality, "qty": qty, "uses": ["派派粉"], "reason": "派派粉只做金色食物"}
            else:
                notes.append("其它原料不足：只做金色食物，不降档、不挪用派派粉")
    return {"grind": grind, "cook": cook, "notes": notes, "gold_only_ok": True, "powder_total": total_powder}


def choose_table_food(table_placed: Optional[bool], candidates: list[dict], common_ingredients: list[str], override: str = "", observed_satiety: Optional[dict[str, int]] = None) -> dict:
    """R3b：餐桌已放置 → 只添加一种耐饱且只用普通原料的食物。"""
    if table_placed is not True:
        return {"food": None, "satiety": None, "reason": "奇波餐桌未放置，跳过"}
    common = set(common_ingredients or [])
    observed_satiety = observed_satiety or {}
    eligible = []
    for idx, c in enumerate(candidates or []):
        ings = c.get("ingredients") or []
        if not ings or not all(i in common for i in ings):
            continue
        sat = int(observed_satiety.get(c.get("base") or c.get("name"), c.get("satiety", 0)) or 0)
        eligible.append((sat, -idx, c, sat))
    if not eligible:
        return {"food": None, "satiety": None, "reason": "没有只用普通原料的候选食物"}
    if override:
        for sat, _, c, s in eligible:
            if override in (c.get("name"), c.get("base")) or override == c.get("base", "") + "" :
                return {"food": c.get("base") or c.get("name"), "satiety": s, "reason": "玩家指定（符合普通原料）"}
        return {"food": None, "satiety": None, "reason": f"玩家指定的“{override}”不在普通原料候选内，拒绝添加"}
    eligible.sort(key=lambda t: (-t[0], -t[1]))
    sat, _, c, s = eligible[0]
    return {"food": c.get("base") or c.get("name"), "satiety": s, "reason": "耐饱且只用普通原料（候选中最高饱腹）"}


def plan_table_add(table_placed: Optional[bool], current_food_types: list[str], chosen_food: Optional[str], portion: int = 1) -> dict:
    """向奇波餐桌只添加一种食物；若已有其它种类，绝不混加。"""
    if table_placed is not True:
        return {"add": None, "reason": "餐桌未放置"}
    if not chosen_food:
        return {"add": None, "reason": "没有符合规则的食物"}
    cur = [x for x in (current_food_types or []) if x]
    others = [x for x in cur if x != chosen_food]
    if others:
        return {"add": None, "reason": "餐桌已有其它食物（" + "、".join(sorted(set(others))) + "），不混加；等待其消耗或玩家处理"}
    return {"add": {"dish": chosen_food, "qty": max(1, int(portion or 1))}, "reason": "只添加这一种耐饱普通料理"}


# ---------------------------------------------------------------- R4 耕地上限
def farmland_gate(current: Optional[int], cap: Optional[int], request_target: Optional[int] = None, request_keep: bool = False, farms: Optional[dict[str, int]] = None) -> dict:
    """R4：达到上限后不自动修改，只按玩家需求改；未达上限时也不自动扩张。"""
    if current is None:
        return {"state": "unknown", "action": None, "auto_change": False, "message": "耕地数量尚未识别，暂停耕地变更"}
    if cap is None:
        return {"state": "unknown_cap", "action": None, "auto_change": False, "message": "耕地上限尚未识别，不自动变更"}
    if request_target is not None and int(request_target) != int(current):
        return {"state": "requested", "action": {"type": "adjust_land", "target": int(request_target), "from": int(current)}, "auto_change": False, "message": f"按玩家需求把耕地从 {current} 调整为 {request_target}"}
    if current >= cap:
        return {"state": "needs_request", "action": None, "auto_change": False, "message": f"耕地已达上限（{current}/{cap}）：不自动修改，请在“玩家需求”中给出目标数量。"}
    return {"state": "below_cap", "action": None, "auto_change": False, "message": f"耕地 {current}/{cap}：可正常种植，不自动扩张；变更仅按玩家需求。"}


# ---------------------------------------------------------------- R5 图腾
def totem_gate(placed: Optional[int], total: Optional[int], request: str = "") -> dict:
    """R5：放完全部图腾后不自行升级；只在玩家明确提出时执行。"""
    if placed is None or total is None:
        return {"state": "unknown", "action": None, "auto_upgrade": False, "message": "图腾放置进度尚未识别"}
    all_placed = placed >= total
    if request:
        return {"state": "requested", "action": {"type": "upgrade_totem", "request": request}, "auto_upgrade": False, "message": f"按玩家需求处理图腾：{request}"}
    if all_placed:
        return {"state": "all_placed", "action": None, "auto_upgrade": False, "message": f"图腾已全部放置（{placed}/{total}）：不自行升级，等待玩家处理。"}
    return {"state": "placing", "action": None, "auto_upgrade": False, "message": f"图腾放置中（{placed}/{total}）：不自行升级。"}


# ---------------------------------------------------------------- R7 工作奇波
def pet_duty_plan(workers: list[dict], pet_changes: Optional[list[dict]] = None, posts_total: Optional[int] = None) -> dict:
    """R7：已放置的工作奇波全部锁定，不擅自改动；只输出玩家明确请求的变更。"""
    locked = [dict(w) for w in (workers or [])]
    changes = [dict(c) for c in (pet_changes or []) if c.get("post")]
    if posts_total is None:
        empty_posts = []
    else:
        n = max(0, int(posts_total) - len(locked))
        empty_posts = [f"未占用岗位 ×{n}"] if n > 0 else []
    if not changes:
        return {"changes": [], "locked": locked, "empty_posts": empty_posts, "note": "已放置的工作奇波保持原样，不自动补岗/换岗"}
    return {"changes": changes, "locked": locked, "empty_posts": empty_posts, "note": "只执行玩家明确提出的变更；其余已放置奇波保持原样"}


# ---------------------------------------------------------------- R8 货品出售
def _parse_extra(entry: str) -> tuple[str, Optional[int]]:
    import re
    m = re.match(r"^(.*?)[\s*×xX]{1,3}(\d+)$", entry.strip())
    if m and m.group(1):
        return m.group(1).strip(), int(m.group(2))
    return entry.strip(), None


def plan_sales(report: list[MarketLine], inventory: dict[str, int], extra_requests: Optional[list[str]] = None) -> dict:
    """R8：默认只卖当日财报中提升的物品；玩家明确点名的其它物品按具体需求卖。"""
    inv = {k: int(v) for k, v in (inventory or {}).items() if int(v) > 0}
    boosted = [r for r in (report or []) if r.boosted]
    boosted_names = {r.name for r in boosted}
    extras: list[tuple[str, Optional[int]]] = []
    for ent in extra_requests or []:
        name, qty = _parse_extra(str(ent))
        if name:
            extras.append((name, qty))
    notes: list[str] = []
    sell: list[dict] = []
    used: set[str] = set()
    for name in sorted(boosted_names):
        if name in inv:
            sell.append({"name": name, "qty": inv[name], "reason": "当日财报提升"})
            used.add(name)
    for name, qty in extras:
        if name in used:
            continue
        have = inv.get(name, 0)
        if have <= 0:
            notes.append(f"玩家指定出售“{name}”不在库存中")
            continue
        n = have if qty is None else min(have, max(1, qty))
        sell.append({"name": name, "qty": n, "reason": "玩家指定（非财报提升）"})
        used.add(name)
    skipped = [n for n in inv if n not in used]
    if not report:
        notes.append("当日财报未识别：默认不卖任何东西，只执行玩家明确指定的出售")
    return {"sell": sell, "skipped_not_boosted": skipped, "report_known": bool(report), "boosted": sorted(boosted_names), "notes": notes}


def decoration_block_summary(items: list[dict], name_key: str = "name") -> dict:
    kept, blocked = filter_decorations(items, name_key=name_key)
    return {"kept": kept, "blocked": blocked, "blocked_names": [str(x.get(name_key, "")) for x in blocked]}
