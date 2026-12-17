"""蓝原家园守望舱 · Tkinter 界面：主窗 + 常驻小屏。"""
from __future__ import annotations
import datetime, json, os, queue, threading, time, tkinter as tk
from pathlib import Path
from tkinter import ttk, messagebox, scrolledtext
from .constants import APP_NAME, APP_EN_NAME, VERSION, FLOW_NODES, RULES, RULE_TO_NODES
from .baseline import Baseline
from .ledger import Ledger, load_json, save_json_atomic
from .models import PlayerRequests, Snapshot, now_ms
from .engine import AutomationEngine
from .sandbox import SandboxBackend
from .live import LiveBackend

BG = "#0b1622"
PANEL = "#122233"
PANEL2 = "#182c40"
FG = "#e6f1f8"
MUTED = "#8aa4b8"
ACCENT = "#5eead4"
GOLD = "#fbbf24"
WARN = "#fca5a5"
FONT = ("Microsoft YaHei UI", 10)
FONT_B = ("Microsoft YaHei UI", 10, "bold")
FONT_T = ("Microsoft YaHei UI", 15, "bold")
MONO = ("Consolas", 9)


def fmt(v):
    return "—" if v is None else str(v)


def render_dashboard(engine: AutomationEngine, baseline: Baseline, mode: str, compact: bool = False) -> str:
    snap = engine.snapshot
    plans = engine.plans or {}
    L: list[str] = []
    ts = datetime.datetime.fromtimestamp(snap.ts / 1000).strftime("%H:%M:%S") if snap.ts else "—"
    mode_txt = "演练沙盘" if mode == "sandbox" else "实机值守"
    L.append(f"◆ 蓝原家园守望舱 · {mode_txt} · 快照 {ts}")
    L.append(f"【家园】等级 Lv.{fmt(snap.level)} · 硬币 {fmt(snap.coins)}")
    sp = plans.get("shop") or {}
    mm = {"today_only": "只买今日限定（之后不再出售）", "max_spend": "无今日限定 → 现有硬币最大化购买", "none": "今日无可买种子", "unknown": "待识别"}
    L.append("【栗栗花小铺·R2】" + mm.get(sp.get("mode"), "—"))
    for b in (sp.get("buys") or []):
        L.append(f"   · {b['name']} ×{b['qty']} · {b['cost']} 硬币（{b['reason']}）")
    for n in (sp.get("notes") or [])[:(2 if compact else 5)]:
        L.append("   · " + n)
    f = snap.farm
    fg = plans.get("farm_gate") or {}
    L.append(f"【农田·R4】耕地 {fmt(f.current)}/{fmt(f.cap)} · 成熟 {fmt(f.ripe_plots)} · 缺水 {fmt(f.dry_plots)} · 空地 {fmt(f.empty_plots)}")
    if fg.get("message"):
        L.append("   · " + fg["message"])
    pl = plans.get("plant") or {}
    if pl.get("picks"):
        L.append("   · 播种: " + "、".join(f"{p['name']}×{p['packs']}" for p in pl["picks"]))
    pp = plans.get("paipai") or {}
    L.append(f"【派派磨粉·R3】派派 {fmt(snap.paipai)} · 派派粉 {fmt(snap.paipai_powder)} · 磨坊 {'有' if snap.mills else '无/未知'}")
    if pp.get("grind"):
        L.append(f"   · 磨粉 {pp['grind']['qty']} → 派派粉")
    if pp.get("cook"):
        L.append(f"   · 只做金色: {pp['cook']['dish']} ×{pp['cook']['qty']}")
    for n in (pp.get("notes") or [])[:3]:
        L.append("   · " + n)
    tf = plans.get("table_food") or {}
    ta = plans.get("table_add") or {}
    placed = {True: "已放置", False: "未放置", None: "待识别"}.get(snap.table.placed)
    L.append(f"【奇波餐桌·R3】{placed} · 当前食物: {'、'.join(snap.table.food_types) or '无/待识别'}")
    if tf.get("food"):
        L.append(f"   · 单一耐饱普通料理: {tf['food']}（饱腹 {tf.get('satiety')}）")
    if ta.get("reason"):
        L.append("   · " + ta["reason"])
    hp = plans.get("hatch") or {}
    empty = sum(1 for sl in snap.hatch_slots if sl.get("state") == "empty") if snap.hatch_slots else None
    L.append(f"【孵化桩·R1】空槽 {fmt(empty)} · 蛋 {len([e for e in snap.eggs if e.count > 0])} 种 · 卡 {len([k for k, v in snap.cards.items() if v > 0])} 种")
    aff = [e for e in snap.eggs if e.count > 0 and e.ordinary and e.traits]
    if aff:
        L.append("   · 词条普通蛋: " + "、".join(f"{e.name}×{e.count}[{'+'.join(e.traits)}]" for e in aff))
    for p in (hp.get("plan") or [])[:6]:
        L.append(f"   · 槽{p['slot']} {p['egg']} → {p['card']}（权重 {p['weight']}）")
    if hp.get("deferred"):
        L.append(f"   · 顺延 {len(hp['deferred'])} 枚: " + "；".join(f"{d['egg']}({d['reason']})" for d in hp['deferred'][:3]))
    for n in (hp.get("notes") or [])[:2]:
        L.append("   · " + n)
    tg = plans.get("totem_gate") or {}
    L.append(f"【图腾柱·R5】已放置 {fmt(snap.totems.placed)}/{fmt(snap.totems.total)} · 不自动升级")
    if tg.get("message"):
        L.append("   · " + tg["message"])
    pd = plans.get("pets") or {}
    workers = pd.get("locked") or snap.workers
    L.append("【工作奇波·R7】" + ("、".join(f"{w.get('post')}={w.get('pet')}" for w in workers) if workers else "待识别"))
    L.append("   · " + (pd.get("note") or "已放置奇波锁定，不擅自改动"))
    if pd.get("empty_posts"):
        L.append("   · 空岗（仅提示）: " + "、".join(pd["empty_posts"][:6]))
    sl = plans.get("sales") or {}
    L.append(f"【货品出售·R8】当日财报 {'已识别' if sl.get('report_known') else '未识别'} · 提升项 {len(sl.get('boosted') or [])}")
    if sl.get("boosted"):
        L.append("   · 财报提升: " + "、".join(sl["boosted"][:6]) + (" …" if len(sl["boosted"]) > 6 else ""))
    if sl.get("sell"):
        L.append("   · 卖出计划: " + "；".join(f"{x['name']}×{x['qty']}({x['reason']})" for x in sl["sell"]))
    for n in (sl.get("notes") or [])[:2]:
        L.append("   · " + n)
    L.append(f"【装饰拦截·R6】已屏蔽 {plans.get('decorations_blocked', baseline.decoration_blocked_count)} 类装饰 · 本轮拦截 {len(plans.get('decoration_blocks') or [])} 项")
    evs = engine.events[-(4 if compact else 8):]
    if evs:
        L.append("【最近动态】")
        for ev in evs:
            L.append("   " + ev.line())
    return "\n".join(L)


class MiniScreen(tk.Toplevel):
    def __init__(self, app: "HearthWatchApp"):
        super().__init__(app)
        self.app = app
        self.title("守望舱 · 小屏")
        self.configure(bg=BG)
        sw = self.winfo_screenwidth()
        sh = self.winfo_screenheight()
        w, h = min(500, max(420, sw // 3)), min(820, max(600, sh - 160))
        self.geometry(f"{w}x{h}+{max(0, sw - w - 24)}+{max(0, (sh - h) // 2)}")
        self.minsize(420, 600)
        try:
            self.attributes("-topmost", True)
        except tk.TclError:
            pass
        top = tk.Frame(self, bg=PANEL)
        top.pack(fill="x")
        tk.Label(top, text="◆ 蓝原家园守望舱 · 离线小屏", bg=PANEL, fg=ACCENT, font=FONT_B).pack(side="left", padx=10, pady=8)
        self.top_btn = tk.Button(top, text="置顶:开", command=self.toggle_top, bg=PANEL2, fg=FG, relief="flat", font=FONT, cursor="hand2")
        self.top_btn.pack(side="right", padx=4)
        tk.Button(top, text="暂停/继续", command=app.toggle_run, bg=PANEL2, fg=FG, relief="flat", font=FONT, cursor="hand2").pack(side="right", padx=4)
        self.txt = tk.Text(self, bg=BG, fg=FG, font=("Microsoft YaHei UI", 9), wrap="word", relief="flat", padx=10, pady=8, insertbackground=FG)
        self.txt.pack(fill="both", expand=True)
        self.txt.configure(state="disabled")
        self.protocol("WM_DELETE_WINDOW", self.on_close)
        self.refresh()

    def toggle_top(self):
        cur = bool(self.attributes("-topmost"))
        self.attributes("-topmost", not cur)
        self.top_btn.configure(text="置顶:" + ("关" if cur else "开"))

    def on_close(self):
        self.app.mini = None
        self.destroy()

    def refresh(self):
        if not self.winfo_exists():
            return
        text = render_dashboard(self.app.engine, self.app.baseline, self.app.mode, compact=True)
        text += "\n" + "─" * 28 + "\n" + self.app.status_line()
        self.txt.configure(state="normal")
        self.txt.delete("1.0", "end")
        self.txt.insert("1.0", text)
        self.txt.configure(state="disabled")


class HearthWatchApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.root_dir = Path(__file__).resolve().parent.parent
        self.state_dir = self.root_dir / "state"
        self.state_dir.mkdir(exist_ok=True)
        self.title(f"{APP_NAME} v{VERSION}")
        self.configure(bg=BG)
        self.geometry("1180x860")
        ico = self.root_dir / "assets" / "icon.ico"
        if ico.is_file():
            try:
                self.iconbitmap(str(ico))
            except tk.TclError:
                pass
        self.baseline = Baseline(self.root_dir)
        self.settings_path = self.state_dir / "settings.json"
        self.settings = load_json(self.settings_path, {"mode": "sandbox", "live_tour": False, "live_actions": False})
        self.mode = self.settings.get("mode", "sandbox")
        self.running = False
        self.auto_next = False
        self.worker: threading.Thread | None = None
        self.q: queue.Queue = queue.Queue()
        self.mini: MiniScreen | None = None
        self.engine: AutomationEngine | None = None
        self.cycle_count = 0
        self.last_done = "尚未运行"
        self.requests = PlayerRequests.from_dict(load_json(self.state_dir / "requests.json", {}))
        self._build_style()
        self._build_ui()
        self._build_engine()
        self._load_requests_into_form()
        self.after(200, self._drain_queue)
        self.after(1000, self._clock_tick)
        self.after(600, self._autostart)
        self.protocol("WM_DELETE_WINDOW", self._on_close)

    # ------------------------------------------------------------ style
    def _build_style(self):
        st = ttk.Style(self)
        try:
            st.theme_use("clam")
        except tk.TclError:
            pass
        st.configure("TNotebook", background=BG, borderwidth=0)
        st.configure("TNotebook.Tab", background=PANEL, foreground=MUTED, padding=(14, 7), font=FONT)
        st.map("TNotebook.Tab", background=[("selected", PANEL2)], foreground=[("selected", ACCENT)])
        st.configure("TFrame", background=BG)
        st.configure("TLabel", background=BG, foreground=FG, font=FONT)
        st.configure("TCheckbutton", background=BG, foreground=FG, font=FONT)
        st.configure("TCombobox", fieldbackground=PANEL2, background=PANEL2, foreground=FG)

    def _btn(self, parent, text, cmd, bg=PANEL2, fg=FG, font=FONT):
        return tk.Button(parent, text=text, command=cmd, bg=bg, fg=fg, activebackground=ACCENT, activeforeground="#06222a", relief="flat", font=font, padx=10, pady=5, cursor="hand2")

    # ------------------------------------------------------------ UI layout
    def _build_ui(self):
        header = tk.Frame(self, bg=PANEL)
        header.pack(fill="x")
        left = tk.Frame(header, bg=PANEL)
        left.pack(side="left", padx=14, pady=8)
        tk.Label(left, text="◆ " + APP_NAME, bg=PANEL, fg=ACCENT, font=FONT_T).pack(anchor="w")
        tk.Label(left, text=f"{APP_EN_NAME} · 蓝色星原家园中枢全自动值守 + 离线小屏 · v{VERSION}", bg=PANEL, fg=MUTED, font=("Microsoft YaHei UI", 9)).pack(anchor="w")
        right = tk.Frame(header, bg=PANEL)
        right.pack(side="right", padx=12, pady=8)
        self.var_mode = tk.StringVar(value=self.mode)
        for val, txt in (("sandbox", "演练沙盘"), ("live", "实机值守")):
            tk.Radiobutton(right, text=txt, variable=self.var_mode, value=val, command=self._on_mode_change, bg=PANEL, fg=FG, selectcolor=PANEL2, activebackground=PANEL, activeforeground=ACCENT, font=FONT).pack(side="left", padx=3)
        self.btn_run = self._btn(right, "▶ 开始值守", self.start_run, bg=ACCENT, fg="#06222a", font=FONT_B)
        self.btn_run.pack(side="left", padx=6)
        self._btn(right, "⏭ 单步一轮", self.step_once).pack(side="left", padx=6)
        self._btn(right, "🖥 打开小屏", self.open_mini, bg=GOLD, fg="#2b1a00", font=FONT_B).pack(side="left", padx=6)
        self.var_tour = tk.BooleanVar(value=bool(self.settings.get("live_tour")))
        self.var_actions = tk.BooleanVar(value=bool(self.settings.get("live_actions")))
        opts = tk.Frame(header, bg=PANEL)
        opts.pack(side="right", padx=8)
        tk.Checkbutton(opts, text="实机巡航(需校准)", variable=self.var_tour, command=self._save_settings, bg=PANEL, fg=MUTED, selectcolor=PANEL2, activebackground=PANEL, activeforeground=FG, font=("Microsoft YaHei UI", 9)).pack(anchor="e")
        tk.Checkbutton(opts, text="实机自动操作(需校准)", variable=self.var_actions, command=self._save_settings, bg=PANEL, fg=MUTED, selectcolor=PANEL2, activebackground=PANEL, activeforeground=FG, font=("Microsoft YaHei UI", 9)).pack(anchor="e")
        self.status_var = tk.StringVar(value="就绪")
        tk.Label(self, textvariable=self.status_var, bg=PANEL2, fg=MUTED, font=("Microsoft YaHei UI", 9), anchor="w", padx=12).pack(fill="x")

        nb = ttk.Notebook(self)
        nb.pack(fill="both", expand=True, padx=10, pady=8)
        self.nb = nb
        # tab 1 dashboard
        t1 = tk.Frame(nb, bg=BG)
        nb.add(t1, text="实时概览")
        self.dash = tk.Text(t1, bg=BG, fg=FG, font=("Microsoft YaHei UI", 10), wrap="word", relief="flat", padx=12, pady=10)
        self.dash.pack(fill="both", expand=True)
        self.dash.configure(state="disabled")
        # tab 2 requests
        t2 = tk.Frame(nb, bg=BG)
        nb.add(t2, text="玩家需求（静态偏好/一次性请求）")
        self._build_requests_tab(t2)
        # tab 3 log
        t3 = tk.Frame(nb, bg=BG)
        nb.add(t3, text="动作日志")
        self.log = scrolledtext.ScrolledText(t3, bg=BG, fg=FG, font=MONO, relief="flat", padx=10, pady=8, state="disabled")
        self.log.pack(fill="both", expand=True)
        # tab 4 calibration
        t4 = tk.Frame(nb, bg=BG)
        nb.add(t4, text="校准 / 实机")
        self._build_calib_tab(t4)
        # tab 5 flow
        t5 = tk.Frame(nb, bg=BG)
        nb.add(t5, text="流程图与 8 条规则")
        flow_txt = self._flow_text()
        ft = scrolledtext.ScrolledText(t5, bg=BG, fg=FG, font=("Microsoft YaHei UI", 10), wrap="word", relief="flat", padx=12, pady=10)
        ft.pack(fill="both", expand=True)
        ft.insert("1.0", flow_txt)
        ft.configure(state="disabled")

    def _build_requests_tab(self, t2):
        pad = {"padx": 12, "pady": 4}
        tk.Label(t2, text="这里填写的是“需求/偏好”（静态），不是实时数据。实时状态由 OCR 自动识别，不要求玩家手填。", fg=GOLD, bg=BG, font=FONT).grid(row=0, column=0, columnspan=4, sticky="w", padx=12, pady=(10, 6))
        tk.Label(t2, text="耕地目标（达到上限后按此修改；留空=保持等待）").grid(row=1, column=0, sticky="w", **pad)
        self.e_farm = tk.Entry(t2, bg=PANEL2, fg=FG, insertbackground=FG, relief="flat", font=FONT, width=12)
        self.e_farm.grid(row=1, column=1, sticky="w", **pad)
        self.var_keep = tk.BooleanVar(value=False)
        tk.Checkbutton(t2, text="保持上限、不改（确认）", variable=self.var_keep, bg=BG, fg=FG, selectcolor=PANEL2, activebackground=BG, activeforeground=FG, font=FONT).grid(row=1, column=2, sticky="w", **pad)
        tk.Label(t2, text="放满图腾后：玩家指定的升级请求（留空=不升级）").grid(row=2, column=0, sticky="w", **pad)
        self.e_totem = tk.Entry(t2, bg=PANEL2, fg=FG, insertbackground=FG, relief="flat", font=FONT, width=40)
        self.e_totem.grid(row=2, column=1, columnspan=3, sticky="w", **pad)
        tk.Label(t2, text="工作奇波变更（每行：岗位=奇波；留空=全部锁定不动）").grid(row=3, column=0, sticky="w", **pad)
        self.t_pets = tk.Text(t2, bg=PANEL2, fg=FG, insertbackground=FG, relief="flat", font=FONT, height=3, width=40)
        self.t_pets.grid(row=3, column=1, columnspan=3, sticky="w", **pad)
        tk.Label(t2, text="额外要卖的物品（每行：名称 或 名称*数量；仅这些非财报提升品会被卖）").grid(row=4, column=0, sticky="w", **pad)
        self.t_sell = tk.Text(t2, bg=PANEL2, fg=FG, insertbackground=FG, relief="flat", font=FONT, height=3, width=40)
        self.t_sell.grid(row=4, column=1, columnspan=3, sticky="w", **pad)
        tk.Label(t2, text="孵化偏好").grid(row=5, column=0, sticky="w", **pad)
        self.cb_pref = ttk.Combobox(t2, values=["星彩", "闪光", "均衡"], state="readonly", width=10, font=FONT)
        self.cb_pref.set("均衡")
        self.cb_pref.grid(row=5, column=1, sticky="w", **pad)
        tk.Label(t2, text="指定优先孵化的蛋（逗号分隔，可留空）").grid(row=6, column=0, sticky="w", **pad)
        self.e_eggs = tk.Entry(t2, bg=PANEL2, fg=FG, insertbackground=FG, relief="flat", font=FONT, width=40)
        self.e_eggs.grid(row=6, column=1, columnspan=3, sticky="w", **pad)
        tk.Label(t2, text="餐桌食物覆盖（留空=自动选耐饱普通原料料理）").grid(row=7, column=0, sticky="w", **pad)
        self.e_table = tk.Entry(t2, bg=PANEL2, fg=FG, insertbackground=FG, relief="flat", font=FONT, width=40)
        self.e_table.grid(row=7, column=1, columnspan=3, sticky="w", **pad)
        btns = tk.Frame(t2, bg=BG)
        btns.grid(row=8, column=0, columnspan=4, sticky="w", padx=8, pady=10)
        self._btn(btns, "保存需求（立即生效）", self.save_requests, bg=ACCENT, fg="#06222a", font=FONT_B).pack(side="left", padx=4)
        self._btn(btns, "清空需求", self.clear_requests).pack(side="left", padx=4)
        tk.Label(t2, text="说明：需求只表达“玩家要什么”，应用不会要求你填写任何实时游戏数据；所有实时数值来自自动 OCR。", fg=MUTED, bg=BG, font=("Microsoft YaHei UI", 9)).grid(row=9, column=0, columnspan=4, sticky="w", padx=12)

    def _build_calib_tab(self, t4):
        tk.Label(t4, text="实机说明：默认只读识别当前画面（不点屏幕、不录屏）。勾选“实机巡航/实机自动操作”后才会按锚点导航与执行；", fg=GOLD, bg=BG, font=FONT).pack(anchor="w", padx=12, pady=(10, 0))
        tk.Label(t4, text="所有锚点类动作未命中时会安全跳过，绝不盲点。可用下方“抓取当前画面并识别”查看 Windows OCR 读到的文字。", fg=MUTED, bg=BG, font=("Microsoft YaHei UI", 9)).pack(anchor="w", padx=12, pady=(0, 6))
        btns = tk.Frame(t4, bg=BG)
        btns.pack(fill="x", padx=8)
        self._btn(btns, "📷 抓取当前画面并识别（一次静帧，不保存）", self.capture_once).pack(side="left", padx=4)
        self._btn(btns, "保存 anchors.json", self.save_anchors).pack(side="left", padx=4)
        self._btn(btns, "重新载入 anchors.json", self.load_anchors).pack(side="left", padx=4)
        body = tk.Frame(t4, bg=BG)
        body.pack(fill="both", expand=True, pady=6)
        left = tk.Frame(body, bg=BG)
        left.pack(side="left", fill="both", expand=True)
        tk.Label(left, text="state/anchors.json（覆盖 data/navigation.json；可用 tap_xy 归一化坐标校准）", fg=MUTED, bg=BG, font=("Microsoft YaHei UI", 9)).pack(anchor="w", padx=12)
        self.anchors_txt = tk.Text(left, bg=PANEL, fg=FG, insertbackground=FG, relief="flat", font=MONO, width=58, height=24)
        self.anchors_txt.pack(fill="both", expand=True, padx=8, pady=4)
        right = tk.Frame(body, bg=BG)
        right.pack(side="left", fill="both", expand=True)
        tk.Label(right, text="当前画面 OCR 结果 / 识别输出", fg=MUTED, bg=BG, font=("Microsoft YaHei UI", 9)).pack(anchor="w", padx=12)
        self.calib_out = tk.Text(right, bg=PANEL, fg=FG, relief="flat", font=MONO, width=56, height=24)
        self.calib_out.pack(fill="both", expand=True, padx=8, pady=4)
        self.load_anchors()

    def _flow_text(self) -> str:
        out = ["蓝原家园守望舱 · 全自动流程图（节点编号与 docs/flowchart.md 一致）", ""]
        for nid, name, desc in FLOW_NODES:
            out.append(f"{nid}  {name}\n    {desc}")
        out.append("\n八条硬规则：")
        for k, v in RULES.items():
            out.append(f"{k}  {v}   → 节点 {', '.join(RULE_TO_NODES.get(k, []))}")
        out.append("\n硬约束：不做录屏（仅单帧静帧 OCR，用完即删）；不要求玩家自行填写实时数据。")
        return "\n".join(out)

    # ------------------------------------------------------------ requests
    def _load_requests_into_form(self):
        r = self.requests
        self.e_farm.delete(0, "end"); self.e_farm.insert(0, "" if r.farmland_target is None else str(r.farmland_target))
        self.var_keep.set(bool(r.farmland_keep))
        self.e_totem.delete(0, "end"); self.e_totem.insert(0, r.totem_upgrade_request or "")
        self.t_pets.delete("1.0", "end"); self.t_pets.insert("1.0", "\n".join(f"{c.get('post')}={c.get('pet')}" for c in (r.pet_changes or [])))
        self.t_sell.delete("1.0", "end"); self.t_sell.insert("1.0", "\n".join(r.sell_extra or []))
        self.cb_pref.set(r.hatch_preference or "均衡")
        self.e_eggs.delete(0, "end"); self.e_eggs.insert(0, "，".join(r.hatch_egg_request or []))
        self.e_table.delete(0, "end"); self.e_table.insert(0, r.table_food_override or "")

    def _read_requests_form(self) -> PlayerRequests:
        r = PlayerRequests()
        ft = self.e_farm.get().strip()
        r.farmland_target = int(ft) if ft.isdigit() else None
        r.farmland_keep = bool(self.var_keep.get())
        r.totem_upgrade_request = self.e_totem.get().strip()
        pets = []
        for line in self.t_pets.get("1.0", "end").splitlines():
            line = line.strip()
            if not line:
                continue
            for sep in ("=", "：", ":", "→"):
                if sep in line:
                    a, b = line.split(sep, 1)
                    pets.append({"post": a.strip(), "pet": b.strip()})
                    break
        r.pet_changes = pets
        r.sell_extra = [x.strip() for x in self.t_sell.get("1.0", "end").splitlines() if x.strip()]
        r.hatch_preference = self.cb_pref.get() or "均衡"
        r.hatch_egg_request = [x.strip() for x in self.e_eggs.get().replace("、", ",").replace("，", ",").replace(" ", ",").split(",") if x.strip()]
        r.table_food_override = self.e_table.get().strip()
        return r

    def save_requests(self):
        try:
            self.requests = self._read_requests_form()
        except Exception as e:
            messagebox.showerror("玩家需求", str(e)); return
        save_json_atomic(self.state_dir / "requests.json", self.requests.to_dict())
        if self.engine:
            self.engine.requests = self.requests
        self.status_var.set("玩家需求已保存（实时数据仍由 OCR 自动识别）")

    def clear_requests(self):
        self.requests = PlayerRequests()
        self._load_requests_into_form()
        save_json_atomic(self.state_dir / "requests.json", self.requests.to_dict())
        if self.engine:
            self.engine.requests = self.requests
        self.status_var.set("玩家需求已清空")

    # ------------------------------------------------------------ anchors/calib
    def load_anchors(self):
        p = self.state_dir / "anchors.json"
        txt = p.read_text(encoding="utf-8") if p.is_file() else json.dumps(load_json(self.root_dir / "data" / "navigation.json", {}), ensure_ascii=False, indent=1)
        self.anchors_txt.delete("1.0", "end")
        self.anchors_txt.insert("1.0", txt)

    def save_anchors(self):
        try:
            data = json.loads(self.anchors_txt.get("1.0", "end"))
        except Exception as e:
            messagebox.showerror("anchors.json", f"JSON 无效: {e}"); return
        save_json_atomic(self.state_dir / "anchors.json", data)
        self.status_var.set("anchors.json 已保存（下一轮重新载入生效）")

    def capture_once(self):
        def work():
            try:
                from .device import AdbDevice
                from .vision import WindowsOcrVision
                from .parsers import classify_screen
                dev = AdbDevice()
                vis = WindowsOcrVision(str(self.root_dir / "app"), dev)
                lines = vis.capture()
                scr = classify_screen(lines)
                out = [f"framesize: {vis.last_size} · screen: {scr} · OCR {len(lines)} 行", ""]
                for l in lines:
                    out.append(f"({l.x},{l.y}) {l.flat}")
                self.q.put(("calib", "\n".join(out)))
            except Exception as e:
                self.q.put(("calib", "抓取失败: " + str(e)))
        threading.Thread(target=work, daemon=True).start()

    # ------------------------------------------------------------ engine lifecycle
    def _build_engine(self):
        mode = self.mode
        self.engine = None
        try:
            if mode == "sandbox":
                backend = SandboxBackend(self.baseline)
                backend.cycle_interval_s = 2.0
                ledger = Ledger(self.state_dir / "ledger_sandbox.json")
                snap_path = self.state_dir / "snapshot_sandbox.json"
            else:
                backend = LiveBackend(self.baseline, self.root_dir, live_tour=bool(self.var_tour.get()), live_actions=bool(self.var_actions.get()))
                ledger = Ledger(self.state_dir / "ledger.json")
                snap_path = self.state_dir / "snapshot_live.json"
            self.backend = backend
            self.engine = AutomationEngine(backend, self.baseline, ledger, self.requests, snap_path)
        except Exception as e:
            self.engine = None
            self.status_var.set("初始化失败: " + str(e))
            messagebox.showwarning(APP_NAME, f"无法初始化 {mode} 后端:\n{e}")
            return False
        self.refresh_dashboard()
        return True

    def _on_mode_change(self):
        if self.worker and self.worker.is_alive():
            messagebox.showinfo(APP_NAME, "等待当前一轮结束后再切换模式"); self.var_mode.set(self.mode); return
        prev = self.mode
        self.running = False
        self.mode = self.var_mode.get()
        self.auto_next = False
        if self._build_engine():
            self._save_settings()
            self.status_var.set("已切换：" + ("演练沙盘" if self.mode == "sandbox" else "实机值守"))
            self._set_run_btn()
        else:
            self.mode = prev
            self.var_mode.set(prev)
            self._build_engine()
            self.status_var.set("切换失败，已回到：" + ("演练沙盘" if prev == "sandbox" else "实机值守"))

    def _save_settings(self):
        self.settings.update({"mode": self.mode, "live_tour": bool(self.var_tour.get()), "live_actions": bool(self.var_actions.get())})
        save_json_atomic(self.settings_path, self.settings)
        if self.mode == "live" and self.engine and not (self.worker and self.worker.is_alive()):
            self._build_engine()

    def _autostart(self):
        if self.mode == "sandbox":
            self.start_run()

    def _set_run_btn(self):
        self.btn_run.configure(text="⏸ 暂停值守" if self.running else "▶ 开始值守")

    def toggle_run(self):
        if self.running:
            self.running = False; self.auto_next = False; self._set_run_btn(); self.status_var.set("已暂停（当前轮会收尾）")
        else:
            self.start_run()

    def start_run(self):
        if not self.engine and not self._build_engine():
            return
        self.running = True
        self._set_run_btn()
        self.status_var.set("值守中…")
        self._schedule_cycle(100)

    def step_once(self):
        if not self.engine and not self._build_engine():
            return
        self.auto_next = False
        self.running = False
        self._set_run_btn()
        self._start_worker()

    def _schedule_cycle(self, delay_ms: int):
        self.after(delay_ms, self._scheduled_cycle)

    def _scheduled_cycle(self):
        if self.running:
            self._start_worker()

    def _start_worker(self):
        if self.worker and self.worker.is_alive():
            return
        if self.engine is None:
            return
        self.engine.on_event = lambda ev: self.q.put(("event", ev))
        self.worker = threading.Thread(target=self._cycle_thread, daemon=True)
        self.worker.start()

    def _cycle_thread(self):
        try:
            summary = self.engine.run_cycle()
        except Exception as e:
            summary = {"ok": False, "error": str(e), "actions": 0, "executed": 0}
        self.q.put(("done", summary))

    def _drain_queue(self):
        try:
            while True:
                kind, payload = self.q.get_nowait()
                if kind == "event":
                    self._append_log(payload.line(), payload.level)
                elif kind == "calib":
                    self.calib_out.delete("1.0", "end"); self.calib_out.insert("1.0", payload)
                elif kind == "done":
                    self.cycle_count += 1
                    ok = bool(payload.get("ok"))
                    if ok:
                        self.last_done = f"完成于 {datetime.datetime.now().strftime('%H:%M:%S')} · 动作 {payload.get('executed', 0)}/{payload.get('actions', 0)}"
                        self.status_var.set(("值守中 · " if self.running else "") + self.last_done)
                    else:
                        self.last_done = "未完成: " + str(payload.get("error", "未知错误"))
                        self.status_var.set(self.last_done)
                    self.refresh_dashboard()
                    if self.running:
                        interval = float(getattr(self.backend, "cycle_interval_s", 15.0))
                        self._schedule_cycle(int(interval * 1000))
        except queue.Empty:
            pass
        self.after(200, self._drain_queue)

    def _clock_tick(self):
        self.refresh_dashboard()
        if self.mini is not None:
            try:
                self.mini.refresh()
            except tk.TclError:
                self.mini = None
        self.after(1000, self._clock_tick)

    def _append_log(self, line: str, level: str = "info"):
        self.log.configure(state="normal")
        self.log.insert("end", line + "\n")
        # keep last ~400 lines
        if int(self.log.index("end-1c").split(".")[0]) > 600:
            self.log.delete("1.0", "200.0")
        self.log.see("end")
        self.log.configure(state="disabled")

    def refresh_dashboard(self):
        if not self.engine:
            return
        try:
            txt = render_dashboard(self.engine, self.baseline, self.mode, compact=False)
        except Exception as e:
            txt = f"渲染失败: {e}"
        self.dash.configure(state="normal")
        self.dash.delete("1.0", "end")
        self.dash.insert("1.0", txt)
        self.dash.configure(state="disabled")

    def status_line(self) -> str:
        mode = "演练沙盘" if self.mode == "sandbox" else "实机值守"
        return f"模式: {mode} · {'值守中' if self.running else '已暂停'} · {self.last_done} · 已完成 {self.cycle_count} 轮"

    def open_mini(self):
        if self.mini is None or not self.mini.winfo_exists():
            self.mini = MiniScreen(self)
        else:
            self.mini.lift()

    def _on_close(self):
        self.running = False
        try:
            if self.engine:
                self.engine.save()
        except Exception:
            pass
        self.destroy()


def main(open_mini: bool = False):
    app = HearthWatchApp()
    if open_mini:
        app.after(400, app.open_mini)
    app.mainloop()


if __name__ == "__main__":
    main()