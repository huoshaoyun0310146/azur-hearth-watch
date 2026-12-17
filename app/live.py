"""实机后端：ADB 静帧 + Windows OCR + 锚点宏（默认只读；巡航/动作需显式开启并校准）。"""
from __future__ import annotations
import json, time
from pathlib import Path
from .device import AdbDevice, DeviceError
from .vision import WindowsOcrVision, OcrError
from .parsers import classify_screen, parse_screen, flat_text
from .ledger import load_json


MODULE_SCREEN = {"home": "home", "shop": "shop", "farm": "farm", "mill": "mill", "table": "table", "hatch": "hatch", "totem": "totem", "pets": "pets", "market": "market"}


class MacroRunner:
    def __init__(self, backend):
        self.b = backend

    @staticmethod
    def find_line(lines, keywords):
        for kw in keywords or []:
            kw = str(kw)
            if not kw:
                continue
            for l in lines:
                if kw in l.flat:
                    return l
        return None

    def run(self, steps, ctx):
        b = self.b
        for i, step in enumerate(steps or []):
            try:
                if "wait" in step:
                    time.sleep(float(step["wait"]))
                    continue
                if step.get("back"):
                    b.device.back()
                    time.sleep(b.settle)
                    b.invalidate()
                    continue
                if "swipe" in step:
                    nx1, ny1, nx2, ny2 = step["swipe"]
                    w, h = b.frame_size()
                    b.device.swipe(int(nx1 * w), int(ny1 * h), int(nx2 * w), int(ny2 * h), 450)
                    time.sleep(b.settle)
                    b.invalidate()
                    continue
                if "key" in step:
                    b.device.key(str(step["key"]))
                    time.sleep(0.4)
                    continue
                w, h = b.frame_size()
                if "tap_xy" in step:
                    nx, ny = step["tap_xy"]
                    b.device.tap(int(nx * w), int(ny * h))
                    time.sleep(b.settle)
                    b.invalidate()
                    continue
                kws = step.get("tap_text")
                if step.get("tap_target"):
                    kws = [ctx.get(step["tap_target"], "")]
                if kws:
                    lines = b.current_lines()
                    line = self.find_line(lines, kws)
                    if line is None:
                        return False, f"步骤{i+1}未找到文字锚点: {'/'.join(map(str, kws))}"
                    b.device.tap(line.cx, line.cy)
                    time.sleep(b.settle)
                    b.invalidate()
                    continue
                return False, f"未知步骤: {step}"
            except (DeviceError, OcrError) as e:
                return False, f"步骤{i+1}执行失败: {e}"
        return True, "ok"


class LiveBackend:
    name = "live"
    cycle_interval_s = 60.0

    def __init__(self, baseline, root, live_tour: bool | None = None, live_actions: bool | None = None):
        self.baseline = baseline
        self.root = Path(root)
        self.device = AdbDevice()
        self.vision = WindowsOcrVision(str(self.root / "app"), self.device)
        cfg = load_json(self.root / "data" / "navigation.json", {})
        override = load_json(self.root / "state" / "anchors.json", {})
        if isinstance(override, dict):
            for k, v in override.items():
                if isinstance(v, dict) and isinstance(cfg.get(k), dict):
                    cfg[k].update(v)
                else:
                    cfg[k] = v
        self.cfg = cfg
        self.settle = float(cfg.get("settle_s", 1.2))
        self.live_tour = bool(cfg.get("live_tour", False) if live_tour is None else live_tour)
        self.live_actions = bool(cfg.get("live_actions", False) if live_actions is None else live_actions)
        self.runner = MacroRunner(self)
        self._lines = None
        self._screen = "unknown"
        self._t = 0.0

    def frame_size(self):
        w, h = self.vision.last_size
        if not w or not h:
            w, h = 2510, 1156
        return w, h

    def invalidate(self):
        self._t = 0.0

    def current_lines(self):
        if self._lines is not None and time.time() - self._t < 1.5:
            return self._lines
        lines = self.vision.capture()
        self._lines = lines
        self._screen = classify_screen(lines)
        self._t = time.time()
        return lines

    def current_screen(self):
        self.current_lines()
        return self._screen

    # ------------------------------------------------------------ prepare
    def prepare(self):
        try:
            serial = self.device.ensure_online()
        except DeviceError as e:
            return False, str(e)
        try:
            if not self.device.game_foreground():
                self.device.wake()
                self.device.launch_game()
                time.sleep(6.0)
                self.invalidate()
            if not self.device.game_foreground():
                return False, "游戏不在前台（请解锁手机并保持游戏运行）"
            lines = self.current_lines()
            if self._screen == "loading":
                return False, "游戏正在加载，稍后重试"
        except (DeviceError, OcrError) as e:
            return False, str(e)
        return True, f"设备 {serial} 在线 · 当前画面 {self._screen}"

    # ------------------------------------------------------------ navigation
    def _is_home(self, lines):
        return self._screen == "home" or any(k in flat_text(lines) for k in ("星临者的家园", "家园等级"))

    def _goto(self, module):
        lines = self.current_lines()
        if self._screen == MODULE_SCREEN.get(module, module):
            return True, "ok"
        # 回退到家园主界面
        for _ in range(int(self.cfg.get("back_tries", 4))):
            if self._screen == "home":
                break
            self.device.back()
            time.sleep(self.settle)
            self.invalidate()
            lines = self.current_lines()
        if module == "home":
            return (self._screen == "home"), "home" if self._screen == "home" else "未能回到主界面"
        steps = (self.cfg.get("modules", {}).get(module, {}) or {}).get("steps", [])
        ok, detail = self.runner.run(steps, {})
        if not ok:
            return False, detail
        lines = self.current_lines()
        if self._screen != MODULE_SCREEN.get(module, module):
            return False, f"未到达 {module} 界面（当前 {self._screen}）"
        return True, "ok"

    # ------------------------------------------------------------ observe
    def observe_module(self, module):
        try:
            if self.live_tour:
                ok, detail = self._goto(module)
                if not ok:
                    return {"ok": False, "module": module, "reason": detail}
            lines = self.current_lines()
            screen = self._screen
            if screen != MODULE_SCREEN.get(module, module):
                return {"ok": False, "module": module, "reason": f"当前画面 {screen}，未识别为 {module}"}
            fields = parse_screen(lines, screen, self.baseline.rules)
            return {"ok": True, "module": module, "screen": screen, "fields": fields, "lines": lines}
        except (DeviceError, OcrError) as e:
            return {"ok": False, "module": module, "reason": str(e)}

    # ------------------------------------------------------------ execute
    def execute(self, actions):
        results = []
        for a in actions:
            if not self.live_actions:
                results.append({"action": a, "ok": False, "detail": "实机自动操作未启用（默认只读识别）；在应用里开启“实机值守”并完成锚点校准后才执行"})
                continue
            try:
                ok, detail = self._goto(a.module)
                if ok:
                    steps = (self.cfg.get("verbs", {}).get(a.verb, {}) or {}).get("steps", [])
                    if not steps:
                        ok, detail = False, f"缺少动作宏: {a.verb}（请在 state/anchors.json 中校准）"
                    else:
                        ok, detail = self.runner.run(steps, a.target or {})
            except (DeviceError, OcrError) as e:
                ok, detail = False, str(e)
            results.append({"action": a, "ok": ok, "detail": detail})
        return results
