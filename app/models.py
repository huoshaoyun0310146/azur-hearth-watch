"""数据模型：OCR 观测、快照、玩家需求、台账与计划动作。"""
from __future__ import annotations
from dataclasses import dataclass, field, asdict
from typing import Any, Optional
import time


def now_ms() -> int:
    return int(time.time() * 1000)


@dataclass
class OcrWord:
    t: str
    x: int
    y: int
    w: int
    h: int


@dataclass
class OcrLine:
    text: str
    x: int
    y: int
    w: int
    h: int
    words: list[OcrWord] = field(default_factory=list)

    @property
    def flat(self) -> str:
        return "".join(self.text.split())

    @property
    def cx(self) -> int:
        return self.x + self.w // 2

    @property
    def cy(self) -> int:
        return self.y + self.h // 2

    @classmethod
    def from_raw(cls, d: dict) -> "OcrLine":
        words = [OcrWord(w.get("t", ""), int(w.get("x", 0)), int(w.get("y", 0)), int(w.get("w", 0)), int(w.get("h", 0))) for w in d.get("words", [])]
        x = int(d.get("x", min([w.x for w in words], default=0)))
        y = int(d.get("y", min([w.y for w in words], default=0)))
        right = max([w.x + w.w for w in words], default=x + int(d.get("w", 0)))
        bottom = max([w.y + w.h for w in words], default=y + int(d.get("h", 0)))
        return cls(str(d.get("text", "")), x, y, max(0, right - x), max(0, bottom - y), words)


@dataclass
class ShopOffer:
    name: str
    price: Optional[int] = None
    stock: Optional[int] = None
    min_level: int = 1
    available_today: bool = True
    will_not_return: bool = False
    is_seed: bool = True
    raw: str = ""

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> "ShopOffer":
        return cls(**{k: d.get(k, getattr(cls, k) if hasattr(cls, k) else None) for k in cls.__dataclass_fields__})


@dataclass
class EggStock:
    name: str
    count: int = 1
    ordinary: Optional[bool] = None
    traits: list[str] = field(default_factory=list)

    def __post_init__(self):
        if self.ordinary is None:
            self.ordinary = "普通" in self.name
        if "星彩" in self.name and "星彩" not in self.traits:
            self.traits.append("星彩")
        if "闪光" in self.name and "闪光" not in self.traits:
            self.traits.append("闪光")


@dataclass
class MarketLine:
    name: str
    price: Optional[int] = None
    base: Optional[int] = None
    boosted: Optional[bool] = None
    raw: str = ""

    def __post_init__(self):
        if self.boosted is None:
            if self.base is not None and self.price is not None:
                self.boosted = self.price > self.base
            else:
                self.boosted = False

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> "MarketLine":
        return cls(name=d.get("name", ""), price=d.get("price"), base=d.get("base"), boosted=d.get("boosted"), raw=d.get("raw", ""))


@dataclass
class HatchPlan:
    slot: int
    egg: str
    card: str
    weight: int
    reason: str

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class FarmState:
    current: Optional[int] = None
    cap: Optional[int] = None
    dry_plots: Optional[int] = None
    ripe_plots: Optional[int] = None
    empty_plots: Optional[int] = None
    crops: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class TotemState:
    placed: Optional[int] = None
    total: Optional[int] = None

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class TableState:
    placed: Optional[bool] = None
    food_types: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class Snapshot:
    """最新实时快照。每个模块有独立更新时间；未知字段保持 None。"""
    ts: int = field(default_factory=now_ms)
    screen: str = "unknown"
    level: Optional[int] = None
    coins: Optional[int] = None
    seeds_owned: dict[str, int] = field(default_factory=dict)
    inventory: dict[str, int] = field(default_factory=dict)
    shop_offers: list[ShopOffer] = field(default_factory=list)
    farm: FarmState = field(default_factory=FarmState)
    paipai: Optional[int] = None
    paipai_powder: Optional[int] = None
    mills: Optional[int] = None
    table: TableState = field(default_factory=TableState)
    eggs: list[EggStock] = field(default_factory=list)
    cards: dict[str, int] = field(default_factory=dict)
    hatch_slots: list[dict] = field(default_factory=list)
    totems: TotemState = field(default_factory=TotemState)
    workers: list[dict] = field(default_factory=list)
    worker_posts_total: Optional[int] = None
    market_report: list[MarketLine] = field(default_factory=list)
    decorations_seen: list[str] = field(default_factory=list)
    module_ts: dict[str, int] = field(default_factory=dict)
    sources: dict[str, str] = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)

    def touch(self, module: str, ts: Optional[int] = None, source: str = "实测") -> None:
        self.module_ts[module] = ts or now_ms()
        self.sources[module] = source

    def module_age_s(self, module: str, now: Optional[int] = None) -> Optional[float]:
        t = self.module_ts.get(module)
        if not t:
            return None
        return max(0.0, ((now or now_ms()) - t) / 1000.0)

    def to_dict(self) -> dict:
        d = asdict(self)
        d["schema"] = "hearthwatch/snapshot/v1"
        return d

    @classmethod
    def from_dict(cls, d: dict) -> "Snapshot":
        s = cls()
        for k in ("ts", "screen", "level", "coins", "paipai", "paipai_powder", "mills", "worker_posts_total"):
            if d.get(k) is not None:
                setattr(s, k, d[k])
        s.seeds_owned = {str(k): int(v) for k, v in (d.get("seeds_owned") or {}).items()}
        s.inventory = {str(k): int(v) for k, v in (d.get("inventory") or {}).items()}
        s.shop_offers = [ShopOffer.from_dict(x) for x in d.get("shop_offers") or []]
        if isinstance(d.get("farm"), dict):
            s.farm = FarmState(**{k: d["farm"].get(k) for k in FarmState.__dataclass_fields__ if k in d["farm"]})
        if isinstance(d.get("table"), dict):
            s.table = TableState(**{k: d["table"].get(k) for k in TableState.__dataclass_fields__ if k in d["table"]})
        s.eggs = [EggStock(**{k: e.get(k) for k in ("name", "count", "ordinary", "traits") if k in e}) for e in d.get("eggs") or []]
        s.cards = {str(k): int(v) for k, v in (d.get("cards") or {}).items()}
        s.hatch_slots = list(d.get("hatch_slots") or [])
        if isinstance(d.get("totems"), dict):
            s.totems = TotemState(**{k: d["totems"].get(k) for k in TotemState.__dataclass_fields__ if k in d["totems"]})
        s.workers = list(d.get("workers") or [])
        s.market_report = [MarketLine.from_dict(x) for x in d.get("market_report") or []]
        s.decorations_seen = list(d.get("decorations_seen") or [])
        s.module_ts = {str(k): int(v) for k, v in (d.get("module_ts") or {}).items()}
        s.sources = {str(k): str(v) for k, v in (d.get("sources") or {}).items()}
        s.notes = list(d.get("notes") or [])
        return s


@dataclass
class PlayerRequests:
    """玩家需求：静态偏好/一次性请求，不是实时数据。"""
    farmland_target: Optional[int] = None
    farmland_keep: bool = False
    totem_upgrade_request: str = ""
    pet_changes: list[dict] = field(default_factory=list)
    sell_extra: list[str] = field(default_factory=list)
    hatch_preference: str = "均衡"
    hatch_egg_request: list[str] = field(default_factory=list)
    table_food_override: str = ""
    schema: str = "hearthwatch/requests/v1"

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> "PlayerRequests":
        r = cls()
        for k in ("farmland_target", "farmland_keep", "totem_upgrade_request", "pet_changes", "sell_extra", "hatch_preference", "hatch_egg_request", "table_food_override", "schema"):
            if k in d:
                setattr(r, k, d[k])
        if r.farmland_target in ("", None):
            r.farmland_target = None
        return r


@dataclass
class PlannedAction:
    node: str
    module: str
    verb: str
    target: dict = field(default_factory=dict)
    reason: str = ""
    risk: str = "mutating"
    confirmed: bool = False

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class Event:
    ts: int
    node: str
    level: str
    title: str
    detail: str = ""

    def to_dict(self) -> dict:
        return asdict(self)

    def line(self) -> str:
        import datetime
        t = datetime.datetime.fromtimestamp(self.ts / 1000).strftime("%H:%M:%S")
        return f"{t} [{self.node}] {self.title}" + (f" · {self.detail}" if self.detail else "")
