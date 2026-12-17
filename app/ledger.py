"""本地台账与原子 JSON 读写。"""
from __future__ import annotations
import datetime, json, os, time
from pathlib import Path
from typing import Any


def today_str() -> str:
    return datetime.date.today().isoformat()


def load_json(path: str | Path, default: Any) -> Any:
    p = Path(path)
    try:
        if p.is_file():
            return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        pass
    return json.loads(json.dumps(default)) if isinstance(default, (dict, list)) else default


def save_json_atomic(path: str | Path, data: Any) -> None:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(p.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, p)


def _new_daily() -> dict:
    return {"bought": {}, "sold": {}, "hatched": {}, "cooked": {}, "ground": 0, "planted": 0, "actions": 0}


class Ledger:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        default = {"schema": "hearthwatch/ledger/v1", "date": today_str(), "daily": _new_daily(), "totals": _new_daily(), "history": []}
        self.data = load_json(self.path, default)
        self.data.setdefault("daily", _new_daily())
        self.data.setdefault("totals", _new_daily())
        self.data.setdefault("history", [])

    def roll(self) -> bool:
        today = today_str()
        if self.data.get("date") != today:
            self.data["date"] = today
            self.data["daily"] = _new_daily()
            return True
        return False

    def record(self, kind: str, key: str = "", qty: int = 1) -> None:
        for bucket in (self.data["daily"], self.data["totals"]):
            if kind in ("bought", "sold", "hatched", "cooked"):
                d = bucket.setdefault(kind, {})
                if key:
                    d[key] = int(d.get(key, 0)) + int(qty)
            else:
                bucket[kind] = int(bucket.get(kind, 0)) + int(qty)
        bucket = self.data["daily"]
        bucket["actions"] = int(bucket.get("actions", 0)) + 1
        self.data["totals"]["actions"] = int(self.data["totals"].get("actions", 0)) + 1

    def log(self, node: str, verb: str, ok: bool, detail: str) -> None:
        h = self.data.setdefault("history", [])
        h.append({"ts": int(time.time() * 1000), "node": node, "verb": verb, "ok": bool(ok), "detail": str(detail)[:300]})
        if len(h) > 300:
            del h[:-300]

    def save(self) -> None:
        save_json_atomic(self.path, self.data)
