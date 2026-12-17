"""OCR 文本解析：把屏幕文字变成结构化观察；读不到就留空，绝不编造。"""
from __future__ import annotations
import re
from typing import Optional
from .models import OcrLine, ShopOffer, EggStock, FarmState, TableState, TotemState, MarketLine


def flat_text(lines: list[OcrLine]) -> str:
    return "\n".join(l.flat for l in lines)


def _near(line: OcrLine, lines: list[OcrLine], dy: int = 46, dx: int = 760) -> list[OcrLine]:
    out = []
    for l in lines:
        if l is line:
            continue
        if abs(l.cy - line.cy) <= dy and abs(l.cx - line.cx) <= dx:
            out.append(l)
    return out


def _int(s: str) -> Optional[int]:
    s = (s or "").replace(",", "").replace("，", "")
    m = re.search(r"\d+", s)
    return int(m.group(0)) if m else None


def classify_screen(lines: list[OcrLine]) -> str:
    txt = flat_text(lines)
    if not txt.strip():
        return "unknown"
    home_hint = any(k in txt for k in ("星临者的家园", "星临者的家", "耕作模式", "家园等级", "待机中"))
    if any(k in txt for k in ("敬请期待", "敬清期待", "紧锣密鼓准备中", "加载中", "数据更新中", "正在登录", "更新资源")) and not home_hint and "UID" not in txt:
        return "loading"
    if any(k in txt for k in ("栗栗花小铺", "栗栗花商店", "栗栗花")) and any(k in txt for k in ("种子", "购买", "售罄", "商店")):
        return "shop"
    if ("孵化桩" in txt and any(k in txt for k in ("槽位", "星结卡", "领取", "孵化中", "选择蛋", "放入", "可领取"))) or ("孵化" in txt and any(k in txt for k in ("星结卡", "领取", "槽位", "选择蛋"))):
        return "hatch"
    if ("旱田" in txt or "良田" in txt or "耕地" in txt) and any(k in txt for k in ("种植", "播种", "浇水", "收取", "成熟", "上限")):
        return "farm"
    if "奇波餐桌" in txt or ("饱腹值" in txt and "料理" in txt):
        return "table"
    if "磨坊" in txt or ("研磨" in txt and "派派" in txt):
        return "mill"
    if any(k in txt for k in ("烹饪锅", "料理铺")) or ("配方" in txt and "制作" in txt and "料理" in txt):
        return "cook"
    if "图腾" in txt and any(k in txt for k in ("升级", "强化", "已放置", "图腾柱")):
        return "totem"
    if any(k in txt for k in ("财报", "今日行情", "行情日报", "收购价")) or ("出售" in txt and "行情" in txt):
        return "market"
    if any(k in txt for k in ("派驻", "工作奇波", "工作岗位", "驻扎")):
        return "pets"
    if any(k in txt for k in ("星临者的家园", "星临者的家", "耕作模式", "家园等级")) or ("家园" in txt and "UID" in txt):
        return "home"
    if any(k in txt for k in ("确定", "确认", "取消")) and len(lines) <= 14:
        return "popup"
    return "unknown"


def parse_home(lines: list[OcrLine], rules: dict) -> dict:
    txt = flat_text(lines)
    out: dict = {}
    m = re.search(r"星临者的家园\s*(\d{1,3})", txt) or re.search(r"(\d{1,3})\s*星临者的家", txt) or re.search(r"家园(?:等级)?\s*(?:Lv\.?)?\s*(\d{1,3})", txt) or re.search(r"(?:Lv\.?|等级)\s*(\d{1,3})", txt)
    if m:
        out["level"] = int(m.group(1))
    if "level" not in out:
        title = next((l for l in lines if any(k in l.flat for k in ("星临者的家", "家园等级"))), None)
        if title:
            for l in lines:
                if l is title:
                    continue
                if abs(l.cy - title.cy) <= 45 and abs(l.cx - title.cx) <= 260 and re.fullmatch(r"\d{1,3}[、,.．]?", l.flat):
                    out["level"] = int(re.search(r"\d+", l.flat).group(0))
                    break
    m = re.search(r"(?:闪亮的硬币|硬币|金币)\s*(\d[\d,]*)", txt)
    if m:
        v = _int(m.group(1))
        if v is not None:
            out["coins"] = v
    return out


def parse_shop(lines: list[OcrLine], rules: dict) -> dict:
    shop_rules = rules.get("shop", {})
    today_tags = shop_rules.get("today_only_tags", [])
    stock_tags = shop_rules.get("stockout_tags", [])
    offers: list[ShopOffer] = []
    seen: set[tuple] = set()
    for l in lines:
        t = l.flat
        if "种子" not in t:
            continue
        if any(h in t for h in ("种子商店", "种子列表", "种子筛选", "种子页", "种子仓库", "种子背包")):
            continue
        if any(w in t for w in ("购买", "售罄", "限购")) and "种子" not in re.sub(r"(购买|售罄|限购|剩余|每日|今日)", "", t):
            continue
        name = re.sub(r"[×xX]\s*\d+$", "", t).strip()
        near = _near(l, lines, dy=44, dx=1400)
        near_txt = t + " " + " ".join(x.flat for x in near)
        price = None
        for x in [l] + near:
            if any(k in x.flat for k in ("硬币", "售价", "价格", "单价", "¥")):
                f2 = x.flat.replace(name, "")
                f2 = re.sub(r"(硬币|金币|售价|价格|单价|¥|限购|剩余|库存|Lv\.?|等级)", " ", f2)
                mm = re.search(r"(\d[\d,]*)", f2)
                if mm:
                    price = _int(mm.group(1))
                    break
        if price is None:
            nums = []
            for x in near:
                if "种子" in x.flat or any(tag in x.flat for tag in today_tags + stock_tags):
                    continue
                nums += [int(n.replace(",", "")) for n in re.findall(r"\d[\d,]*", x.flat)]
            if nums:
                price = nums[0]
        stock = None
        mm = re.search(r"(?:限购|剩余|库存|可购)\D{0,4}(\d+)", near_txt)
        if mm:
            stock = int(mm.group(1))
        else:
            mm = re.search(r"(\d+)\s*/\s*(\d+)", near_txt)
            if mm:
                stock = max(0, int(mm.group(2)) - int(mm.group(1)))
        min_level = 1
        mm = re.search(r"(?:Lv\.?|等级)\s*(\d+)", near_txt)
        if mm:
            min_level = int(mm.group(1))
        stockout = any(tag in near_txt for tag in stock_tags)
        will_not_return = any(tag in near_txt for tag in today_tags)
        offer = ShopOffer(name=name, price=price, stock=stock, min_level=min_level, available_today=not stockout, will_not_return=will_not_return, is_seed=True, raw=near_txt)
        key = (offer.name, offer.price)
        if key not in seen:
            seen.add(key)
            offers.append(offer)
    return {"shop_offers": offers}


def parse_hatch(lines: list[OcrLine], rules: dict) -> dict:
    txt = flat_text(lines)
    out: dict = {}
    cards_rules = rules.get("cards", {})
    card_names = list(cards_rules.get("order", []))
    eggs: list[EggStock] = []
    for l in lines:
        t = l.flat
        if "蛋" not in t:
            continue
        if any(h in t for h in ("孵化桩", "选择蛋", "孵化蛋", "奇波蛋蛋", "蛋列表", "领取蛋", "放入蛋")):
            continue
        near = _near(l, lines, dy=38, dx=520)
        near_txt = t + " " + " ".join(x.flat for x in near)
        count = 1
        mm = re.search(r"[×xX*]\s*(\d+)", t) or re.search(r"(\d+)\s*[个枚颗]", t)
        if mm:
            count = max(1, int(mm.group(1)))
        name = re.sub(r"[×xX*]\s*\d+$", "", t)
        name = re.sub(r"\d+\s*[个枚颗]$", "", name).strip()
        traits = [tr for tr in ("星彩", "闪光") if tr in near_txt]
        if any(k in t for k in ("词条", "概率")) and "蛋" not in name:
            continue
        eggs.append(EggStock(name=name, count=count, ordinary=("普通" in name), traits=traits))
    out["eggs"] = eggs
    cards = {}
    for l in lines:
        t = l.flat
        if "星结卡" not in t:
            continue
        name = None
        for cn in sorted(card_names, key=len, reverse=True):
            if cn in t:
                name = cn
                break
        if not name:
            mm = re.search(r"([\u4e00-\u9fa5]{1,4}的星结卡)", t)
            if mm:
                name = mm.group(1)
        if not name:
            continue
        mm = re.search(r"[×xX*]\s*(\d+)", t) or re.search(r"(\d+)\s*张", t)
        n = int(mm.group(1)) if mm else 1
        cards[name] = cards.get(name, 0) + n
    out["cards"] = cards
    slots = []
    for l in lines:
        t = l.flat
        if not any(k in t for k in ("槽位", "孵化中", "可领取", "空槽")):
            continue
        idx = len(slots) + 1
        mm = re.search(r"槽位\s*(\d+)", t)
        if mm:
            idx = int(mm.group(1))
        if any(k in t for k in ("可领取", "已完成", "可孵化完成")):
            state = "ready"
        elif "孵化中" in t or "剩余" in t:
            state = "incubating"
        elif "空" in t:
            state = "empty"
        else:
            state = "unknown"
        slots.append({"index": idx, "state": state, "text": t})
    out["hatch_slots"] = slots
    return out


def parse_farm(lines: list[OcrLine], rules: dict) -> dict:
    txt = flat_text(lines)
    current = cap = None
    m = re.search(r"(?:耕地|农田)\D{0,4}(\d+)\s*/\s*(\d+)", txt)
    if m:
        current, cap = int(m.group(1)), int(m.group(2))
    else:
        a = re.search(r"旱田\D{0,3}(\d+)", txt)
        b = re.search(r"良田\D{0,3}(\d+)", txt)
        if a and b:
            current = int(a.group(1)) + int(b.group(1))
        c = re.search(r"(?:上限|最大|容量)\D{0,3}(\d+)", txt)
        if c:
            cap = int(c.group(1))
    def cnt(keys):
        for k in keys:
            mm = re.search(k + r"\D{0,3}(\d+)", txt)
            if mm:
                return int(mm.group(1))
        return None
    farm = FarmState(current=current, cap=cap, dry_plots=cnt(["缺水", "待浇水", "可浇水"]), ripe_plots=cnt(["可收取", "已成熟", "可收获"]), empty_plots=cnt(["空地", "空闲", "可种植"]))
    mm = re.search(r"作物[:：]([^\n]+)", txt)
    if mm:
        farm.crops = [x.strip() for x in re.split(r"[、,，]", mm.group(1)) if x.strip()]
    return {"farm": farm}


def parse_mill(lines: list[OcrLine], rules: dict) -> dict:
    txt = flat_text(lines)
    out: dict = {}
    mm = re.search(r"派派粉\D{0,4}(\d+)", txt)
    if mm:
        out["paipai_powder"] = int(mm.group(1))
    mm = re.search(r"派派(?!粉)\D{0,4}(\d+)", txt)
    if mm:
        out["paipai"] = int(mm.group(1))
    if "磨坊" in txt:
        out["mills"] = 1
    return out


def parse_table(lines: list[OcrLine], rules: dict) -> dict:
    txt = flat_text(lines)
    placed = ("奇波餐桌" in txt) or ("饱腹值" in txt)
    foods = []
    bases = rules.get("table", {}).get("candidate_dishes", [])
    names = [c.get("base") or c.get("name") for c in bases] + rules.get("quality_dish_bases", [])
    for nm in names:
        if nm and nm in txt:
            foods.append(nm)
    return {"table": TableState(placed=placed, food_types=sorted(set(foods)))}


def parse_totems(lines: list[OcrLine], rules: dict) -> dict:
    txt = flat_text(lines)
    m = re.search(r"图腾(?:柱)?\D{0,6}(\d+)\s*/\s*(\d+)", txt)
    placed = total = None
    if m:
        placed, total = int(m.group(1)), int(m.group(2))
    else:
        a = re.search(r"(?:已放置|放置)\D{0,3}(\d+)", txt)
        b = re.search(r"(?:总数|上限|图腾总数|槽位)\D{0,3}(\d+)", txt)
        if a:
            placed = int(a.group(1))
        if b:
            total = int(b.group(1))
        if placed is not None and total is None and any(k in txt for k in ("全部放置", "已放满", "已全部")):
            total = placed
    return {"totems": TotemState(placed=placed, total=total)}


def parse_pets(lines: list[OcrLine], rules: dict) -> dict:
    txt = flat_text(lines)
    workers = []
    for l in lines:
        t = l.flat
        if "岗位" not in t:
            continue
        m = re.search(r"岗位[:：]?([^|｜\-—→]+)[|｜\-—→]+(?:奇波[:：]?)?([\u4e00-\u9fa5A-Za-z0-9]+)", t)
        if m:
            workers.append({"post": m.group(1).strip(), "pet": m.group(2).strip()})
    out: dict = {"workers": workers}
    m = re.search(r"岗位(?:总数|数)?\D{0,3}(\d+)", txt)
    if m:
        out["worker_posts_total"] = int(m.group(1))
    if not workers and any(k in txt for k in ("暂无", "未派驻", "没有工作")):
        out["workers"] = []
    return out


def parse_market(lines: list[OcrLine], rules: dict) -> dict:
    markers = rules.get("market", {}).get("boost_markers", [])
    items: list[MarketLine] = []
    seen: set[str] = set()
    for l in lines:
        t = l.flat
        if not t or any(h in t for h in ("财报", "今日行情", "行情日报", "世界行情", "收购价说明")) and not re.search(r"\d", t):
            continue
        mm = re.match(r"^今日(?:提升|上涨|涨价)[:：]?(.+)$", t)
        if mm:
            for nm in re.split(r"[、,，]", mm.group(1)):
                nm = nm.strip()
                if nm and nm not in seen:
                    seen.add(nm)
                    items.append(MarketLine(name=nm, boosted=True, raw=t))
            continue
        nums = [int(n.replace(",", "")) for n in re.findall(r"\d[\d,]*", t)]
        has_marker = any(mk in t for mk in markers)
        if not nums and not has_marker:
            continue
        name = re.sub(r"[↑↓▲▼+＋\-]|\d[\d,]*|%|金币|硬币|收购价|现价|基价|原价|价格|提升|上涨|涨价|热销|高价|今日|财报", "", t)
        name = re.sub(r"[\s:：()（）\[\]【】/｜|]", "", name)
        if not name or len(name) < 2:
            continue
        price = base = None
        mb = re.search(r"(?:基价|原价)\D{0,2}(\d[\d,]*)", t)
        mp = re.search(r"(?:现价|收购价|价格)\D{0,2}(\d[\d,]*)", t)
        if mb:
            base = int(mb.group(1).replace(",", ""))
        if mp:
            price = int(mp.group(1).replace(",", ""))
        if price is None:
            others = [n for n in nums if n != base]
            if others:
                price = others[0]
        boosted = has_marker or (base is not None and price is not None and price > base)
        if name in seen:
            continue
        seen.add(name)
        items.append(MarketLine(name=name, price=price, base=base, boosted=bool(boosted), raw=t))
    return {"market_report": items}


def parse_inventory(lines: list[OcrLine], rules: dict) -> dict:
    inv: dict[str, int] = {}
    found = False
    for l in lines:
        t = l.flat
        if not any(k in t for k in ("库存", "持有", "仓库", "持有物")):
            continue
        found = True
        t2 = re.sub(r"^(?:库存|持有物|持有|仓库)", "", t)
        for nm, n in re.findall(r"([\u4e00-\u9fa5A-Za-z0-9]{2,12})\s*[×xX*]\s*(\d+)", t2):
            inv[nm] = inv.get(nm, 0) + int(n)
    return {"inventory": inv} if found else {}


def parse_seeds_owned(lines: list[OcrLine], rules: dict) -> dict:
    seeds: dict[str, int] = {}
    for l in lines:
        t = l.flat
        if "种子" not in t:
            continue
        mm = re.search(r"([\u4e00-\u9fa5A-Za-z0-9*×xX]{2,18}种子)\s*[×xX*]\s*(\d+)", t)
        if mm:
            seeds[mm.group(1)] = seeds.get(mm.group(1), 0) + int(mm.group(2))
    return {"seeds_owned": seeds} if seeds else {}


def parse_screen(lines: list[OcrLine], screen: str, rules: dict) -> dict:
    """按屏幕类型解析；返回可直接合并到 Snapshot 的字段字典。"""
    fields: dict = {}
    if screen in ("home", "shop", "farm", "hatch", "table", "mill", "totem", "pets", "market", "cook", "popup", "unknown"):
        if screen in ("home", "shop"):
            fields.update(parse_home(lines, rules))
        if screen == "shop":
            fields.update(parse_shop(lines, rules))
        if screen == "hatch":
            fields.update(parse_hatch(lines, rules))
            fields.update(parse_seeds_owned(lines, rules))
        if screen == "farm":
            fields.update(parse_farm(lines, rules))
        if screen == "mill":
            fields.update(parse_mill(lines, rules))
        if screen == "table":
            fields.update(parse_table(lines, rules))
        if screen == "totem":
            fields.update(parse_totems(lines, rules))
        if screen == "pets":
            fields.update(parse_pets(lines, rules))
        if screen == "market":
            fields.update(parse_market(lines, rules))
            fields.update(parse_inventory(lines, rules))
    return fields
