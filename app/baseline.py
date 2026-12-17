"""载入游戏基线数据与规则配置。"""
from __future__ import annotations
import json, os
from pathlib import Path
from .rules import is_decoration, DEFAULT_CARD_ORDER, DEFAULT_ORDINARY_POOL


class Baseline:
    def __init__(self, repo_root: str | Path):
        self.root = Path(repo_root)
        self.rules = json.loads((self.root / "data" / "game_rules.json").read_text(encoding="utf-8"))
        self.game = json.loads((self.root / "data" / "game_data.json").read_text(encoding="utf-8"))
        self.quality_order = list(self.rules["quality_order"])
        self.gold_quality = self.rules["gold_quality"]
        self.card_order = list(self.rules["cards"]["order"]) or DEFAULT_CARD_ORDER
        self.ordinary_pool = list(self.rules["cards"]["ordinary_pool"]) or DEFAULT_ORDINARY_POOL
        self.seeds = list(self.rules["seeds"])
        self.table_candidates = list(self.rules["table"]["candidate_dishes"])
        self.common_ingredients = list(self.rules["table"]["common_ingredients"])
        self.paipai = dict(self.rules["paipai"])
        self.facilities = list(self.game.get("facilities", []))
        self.dishes = list(self.rules.get("quality_dish_bases", []))
        self.decoration_facilities = [f for f in self.facilities if f.get("type") == "装饰"]
        self.decoration_names = {f["n"] for f in self.decoration_facilities}
        self.totem_facilities = [f for f in self.facilities if f.get("type") == "图腾柱"]
        self.market_snapshot = dict(self.game.get("market", {}))

    def is_decoration(self, name: str, kind: str = "", facility_type: str = "") -> bool:
        if is_decoration(name, kind, facility_type):
            return True
        return name in self.decoration_names

    @property
    def decoration_blocked_count(self) -> int:
        return len(self.decoration_names)

    def module_anchor_defaults(self) -> dict:
        p = self.root / "data" / "navigation.json"
        if p.is_file():
            return json.loads(p.read_text(encoding="utf-8"))
        return {}
