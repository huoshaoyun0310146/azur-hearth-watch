"""ADB 设备封装：静帧截图、唤醒、启动游戏与手势输入（不录屏）。"""
from __future__ import annotations
import os, re, shutil, subprocess, time
from pathlib import Path
from .constants import GAME_ACTIVITY, GAME_PACKAGE


class DeviceError(RuntimeError):
    pass


def find_adb() -> str | None:
    cands = []
    if os.environ.get("HEARTHWATCH_ADB"):
        cands.append(os.environ["HEARTHWATCH_ADB"])
    w = shutil.which("adb")
    if w:
        cands.append(w)
    for root in (os.environ.get("ANDROID_HOME"), os.environ.get("ANDROID_SDK_ROOT")):
        if root:
            cands.append(os.path.join(root, "platform-tools", "adb.exe"))
            cands.append(os.path.join(root, "platform-tools", "adb"))
    cands += [
        r"C:\AndroidDev\sdk\platform-tools\adb.exe",
        os.path.expandvars(r"%LOCALAPPDATA%\Android\Sdk\platform-tools\adb.exe"),
    ]
    for c in cands:
        if c and os.path.isfile(c):
            return c
    return None


class AdbDevice:
    def __init__(self, adb: str | None = None, serial: str | None = None):
        self.adb = adb or find_adb()
        self.serial = serial
        if not self.adb:
            raise DeviceError("未找到 adb（请安装 Android platform-tools 或设置 HEARTHWATCH_ADB）")

    def _cmd(self, *args: str) -> list[str]:
        cmd = [self.adb]
        if self.serial:
            cmd += ["-s", self.serial]
        return cmd + list(args)

    def _run(self, *args: str, timeout: float = 20, binary: bool = False):
        p = subprocess.run(self._cmd(*args), capture_output=True, timeout=timeout)
        if binary:
            return p
        out = p.stdout.decode("utf-8", errors="replace")
        err = p.stderr.decode("utf-8", errors="replace")
        if p.returncode != 0:
            raise DeviceError(f"adb {' '.join(args)} 失败: {err.strip()[:200]}")
        return out

    def list_devices(self) -> list[tuple[str, str]]:
        out = self._run("devices")
        res = []
        for line in out.splitlines()[1:]:
            parts = line.split()
            if len(parts) >= 2:
                res.append((parts[0], parts[1]))
        return res

    def ensure_online(self) -> str:
        devs = self.list_devices()
        if self.serial:
            if any(s == self.serial and st == "device" for s, st in devs):
                return self.serial
            raise DeviceError(f"设备 {self.serial} 不在线")
        for s, st in devs:
            if st == "device":
                self.serial = s
                return s
        raise DeviceError("没有在线的 Android 设备（请用 USB 连接并开启 USB 调试）")

    def shell(self, *args: str, timeout: float = 20) -> str:
        return self._run("shell", *args, timeout=timeout)

    def screencap(self, dest: str | Path, timeout: float = 25) -> bytes:
        p = self._run("exec-out", "screencap", "-p", timeout=timeout, binary=True)
        data = p.stdout
        if p.returncode != 0 or not data.startswith(b"\x89PNG"):
            raise DeviceError("截取静帧失败（设备可能休眠或未授权调试）")
        Path(dest).write_bytes(data)
        return data

    def tap(self, x: int, y: int) -> None:
        self.shell("input", "tap", str(int(x)), str(int(y)))

    def swipe(self, x1: int, y1: int, x2: int, y2: int, ms: int = 400) -> None:
        self.shell("input", "swipe", str(int(x1)), str(int(y1)), str(int(x2)), str(int(y2)), str(int(ms)))

    def key(self, code: str) -> None:
        self.shell("input", "keyevent", code)

    def back(self) -> None:
        self.key("KEYCODE_BACK")

    def wake(self) -> None:
        try:
            self.key("KEYCODE_WAKEUP")
            self.shell("wm", "dismiss-keyguard")
        except DeviceError:
            pass

    def launch_game(self) -> None:
        self.shell("am", "start", "-n", GAME_ACTIVITY)

    def current_focus(self) -> str:
        try:
            out = self.shell("dumpsys", "window")
        except DeviceError:
            return ""
        m = re.search(r"mCurrentFocus=Window\{[^}]*\s([^\s}]+)", out)
        return m.group(1) if m else ""

    def game_foreground(self) -> bool:
        return GAME_PACKAGE in self.current_focus()

    def screen_size(self) -> tuple[int, int]:
        out = self.shell("wm", "size")
        m = re.search(r"(\d+)x(\d+)", out)
        return (int(m.group(1)), int(m.group(2))) if m else (0, 0)
