"""静帧 OCR 视觉层：一次一帧 → Windows 本地 OCR → 结构化行；帧用完即删，不录屏。"""
from __future__ import annotations
import json, os, struct, subprocess, sys, tempfile, uuid
from pathlib import Path
from .models import OcrLine
from .device import AdbDevice


class OcrError(RuntimeError):
    pass


class WindowsOcrVision:
    def __init__(self, app_dir: str, device: AdbDevice):
        self.app_dir = Path(app_dir)
        self.ps1 = self.app_dir / "ocr.ps1"
        self.device = device
        self.last_lines: list[OcrLine] = []
        self.last_size: tuple[int, int] = (0, 0)
        self.ocr_scale = 2.0

    def _frame_dir(self) -> Path:
        for cand in (Path("C:/temp/hearthwatch"), Path(tempfile.gettempdir()) / "hearthwatch"):
            try:
                cand.mkdir(parents=True, exist_ok=True)
                t = cand / ".w"
                t.write_text("ok", encoding="utf-8")
                t.unlink(missing_ok=True)
                return cand
            except OSError:
                continue
        raise OcrError("没有可写的静帧临时目录")

    def ocr_file(self, path: Path) -> list[OcrLine]:
        if not self.ps1.is_file():
            raise OcrError(f"缺少 OCR 脚本: {self.ps1}")
        try:
            p = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(self.ps1), "-Path", str(path)], capture_output=True, timeout=60)
        except FileNotFoundError as e:
            raise OcrError("未找到 PowerShell（Windows OCR 依赖）") from e
        if p.returncode != 0:
            msg = p.stderr.decode("utf-8", errors="replace")[:300]
            raise OcrError("Windows OCR 失败: " + msg)
        raw = p.stdout.decode("utf-8-sig", errors="replace").strip()
        if not raw:
            return []
        try:
            data = json.loads(raw)
        except json.JSONDecodeError as e:
            raise OcrError("OCR 输出不是 JSON") from e
        if isinstance(data, dict):
            data = [data]
        return [OcrLine.from_raw(d) for d in data]

    def capture(self) -> list[OcrLine]:
        """截取一帧静帧并识别；识别完立刻删除临时帧（不保留截图、不录屏）。"""
        d = self._frame_dir()
        png = d / f"frame_{os.getpid()}_{uuid.uuid4().hex[:6]}.png"
        scaled = None
        try:
            data = self.device.screencap(png)
            if len(data) >= 24:
                self.last_size = struct.unpack(">II", data[16:24])
            scale = 1.0
            src = png
            try:
                from PIL import Image
                if self.ocr_scale and self.ocr_scale > 1.0 and self.last_size[0] * self.ocr_scale <= 9000 and self.last_size[1] * self.ocr_scale <= 9000:
                    im = Image.open(png).convert("RGB")
                    scale = float(self.ocr_scale)
                    im = im.resize((int(im.width * scale), int(im.height * scale)), Image.LANCZOS)
                    scaled = png.with_name(png.stem + "_x.png")
                    im.save(scaled)
                    src = scaled
            except Exception:
                scale = 1.0
                src = png
            lines = self.ocr_file(src)
            if scale != 1.0:
                for l in lines:
                    l.x = int(l.x / scale); l.y = int(l.y / scale); l.w = int(l.w / scale); l.h = int(l.h / scale)
                    for w in l.words:
                        w.x = int(w.x / scale); w.y = int(w.y / scale); w.w = int(w.w / scale); w.h = int(w.h / scale)
            self.last_lines = lines
            return lines
        finally:
            for p in (png, scaled):
                if p is not None:
                    try:
                        p.unlink(missing_ok=True)
                    except OSError:
                        pass
