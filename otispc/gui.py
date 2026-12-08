#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""OTIS-PC Studio - giao dien cho bo 2 tool PC (Galaxy S9 / starlte).

Chay: python -m otispc.gui     (hoac OTIS-PC.exe)

Toan bo viec that van do otispc.changer / otispc.rom / otispc.backup lam;
file nay chi la lop giao dien: chay tac vu o thread rieng, day log ra console.
"""
from __future__ import annotations

import os
import queue
import subprocess
import sys
import threading
import time
import traceback
from types import SimpleNamespace

import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk

from . import apps as apps_mod
from . import batch as batch_mod
from . import backup as backup_mod
from . import cli as cli_mod
from . import changer, rom, util
from .adb import Adb, AdbError, find_adb
from .profile import Catalog, build_profile

APP_NAME = "OTIS-PC Studio"
APP_VER = "2.1"
APP_SUB = "Galaxy S9 (starlte) - cai ROM & doi profile qua ADB"

# --------------------------------------------------------------- giao dien
BG = "#14161c"
CARD = "#1b1e26"
CARD2 = "#242833"
FIELD = "#0f1117"
HEAD = "#1f2430"
BORDER = "#2e3444"
FG = "#dbe2ee"
DIM = "#8b95a8"
ACCENT = "#3d7bfd"
OK = "#3ddc84"
ERR = "#ff6b6b"
WARN = "#ffc35c"
MONO_BG = "#0a0c11"


def _font_family(root: tk.Misc, prefer=("Segoe UI", "Noto Sans", "DejaVu Sans", "Helvetica")):
    try:
        import tkinter.font as tkfont

        have = set(tkfont.families(root))
    except Exception:
        return "TkDefaultFont"
    for name in prefer:
        if name in have:
            return name
    return "TkDefaultFont"


def _mono_family(root: tk.Misc):
    try:
        import tkinter.font as tkfont

        have = set(tkfont.families(root))
    except Exception:
        return "TkFixedFont"
    for name in ("Consolas", "DejaVu Sans Mono", "Courier New", "Liberation Mono"):
        if name in have:
            return name
    return "TkFixedFont"


def _human(n: int) -> str:
    return util.human_size(n)


def _open_path(path: str) -> None:
    try:
        os.makedirs(path, exist_ok=True)
    except OSError:
        pass
    try:
        if sys.platform.startswith("win"):
            os.startfile(path)  # type: ignore[attr-defined]
        elif sys.platform == "darwin":
            subprocess.Popen(["open", path])
        else:
            subprocess.Popen(["xdg-open", path])
    except Exception:
        pass


class App(tk.Tk):
    # ------------------------------------------------------------------ init
    def __init__(self) -> None:
        super().__init__()
        self.title("%s %s" % (APP_NAME, APP_VER))
        self.configure(bg=BG)
        self.geometry("1200x840")
        self.minsize(1040, 700)

        self.q: "queue.Queue[tuple]" = queue.Queue()
        self.busy = False
        self.action_widgets: list = []
        self.device: dict = {}
        self._dev_busy = False
        self._pump_after = None

        self.f_family = _font_family(self)
        self.f_mono = _mono_family(self)
        self._style()

        self.cat = self._load_catalog()

        self._build_header()
        self._build_body()
        self._build_console()
        self._build_statusbar()

        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.after(120, self._pump)
        self.after(400, self.refresh_device)

    # ----------------------------------------------------------------- theme
    def _style(self) -> None:
        st = ttk.Style(self)
        try:
            st.theme_use("clam")
        except tk.TclError:
            pass
        fam = self.f_family
        st.configure(".", background=BG, foreground=FG, fieldbackground=FIELD,
                     bordercolor=BORDER, focuscolor=ACCENT, font=(fam, 9))
        st.configure("TFrame", background=BG)
        st.configure("Card.TFrame", background=CARD, relief="flat")
        st.configure("TLabel", background=BG, foreground=FG, font=(fam, 9))
        st.configure("Card.TLabel", background=CARD, foreground=FG, font=(fam, 9))
        st.configure("CardTitle.TLabel", background=CARD, foreground="#ffffff",
                     font=(fam, 10, "bold"))
        st.configure("Dim.TLabel", background=CARD, foreground=DIM, font=(fam, 8))
        st.configure("DimBg.TLabel", background=BG, foreground=DIM, font=(fam, 8))
        st.configure("Value.TLabel", background=CARD, foreground="#c9f7e0",
                     font=(self.f_mono, 9))
        st.configure("H1.TLabel", background=HEAD, foreground="#ffffff",
                     font=(fam, 14, "bold"))
        st.configure("H2.TLabel", background=HEAD, foreground=DIM, font=(fam, 8))
        st.configure("TNotebook", background=BG, borderwidth=0, tabmargins=(0, 4, 0, 0))
        st.configure("TNotebook.Tab", background=HEAD, foreground=DIM,
                     padding=(16, 9), borderwidth=0, font=(fam, 9))
        st.map("TNotebook.Tab", background=[("selected", CARD)],
               foreground=[("selected", "#ffffff")])
        st.configure("TButton", background=CARD2, foreground=FG, borderwidth=0,
                     padding=(12, 7), font=(fam, 9))
        st.map("TButton", background=[("active", "#333a4a"), ("disabled", "#1a1d25")],
               foreground=[("disabled", "#5a6377")])
        st.configure("Accent.TButton", background=ACCENT, foreground="#ffffff",
                     borderwidth=0, padding=(16, 9), font=(fam, 9, "bold"))
        st.map("Accent.TButton", background=[("active", "#5689ff"), ("disabled", "#2a3553")],
               foreground=[("disabled", "#7d8ba8")])
        st.configure("Danger.TButton", background="#3a2430", foreground="#ffb3b3",
                     borderwidth=0, padding=(12, 7), font=(fam, 9))
        st.map("Danger.TButton", background=[("active", "#4d2c3b")])
        st.configure("TCheckbutton", background=BG, foreground=FG, font=(fam, 9))
        st.configure("Card.TCheckbutton", background=CARD, foreground=FG, font=(fam, 9))
        st.map("Card.TCheckbutton", background=[("active", CARD)])
        st.configure("TRadiobutton", background=CARD, foreground=FG, font=(fam, 9))
        st.map("TRadiobutton", background=[("active", CARD)])
        st.configure("TEntry", fieldbackground=FIELD, foreground=FG,
                     insertcolor=FG, bordercolor=BORDER, padding=5)
        st.configure("TCombobox", fieldbackground=FIELD, foreground=FG,
                     background=CARD2, arrowcolor=FG, bordercolor=BORDER, padding=4)
        st.map("TCombobox", fieldbackground=[("readonly", FIELD)],
               foreground=[("readonly", FG)])
        st.configure("TSeparator", background=BORDER)
        st.configure("TProgressbar", background=ACCENT, troughcolor=CARD2,
                     bordercolor=CARD2, lightcolor=ACCENT, darkcolor=ACCENT)
        self.option_add("*TCombobox*Listbox.background", FIELD)
        self.option_add("*TCombobox*Listbox.foreground", FG)
        self.option_add("*TCombobox*Listbox.selectBackground", ACCENT)
        self.option_add("*TCombobox*Listbox.selectForeground", "#ffffff")

    def _load_catalog(self) -> Catalog:
        try:
            return Catalog(util.data_dir())
        except Exception as e:  # data/ thieu -> van dung duoc phan ROM/backup
            self.last_catalog_error = str(e)
            return None

    # ---------------------------------------------------------------- header
    def _build_header(self) -> None:
        bar = tk.Frame(self, bg=HEAD, height=64)
        bar.pack(fill="x", side="top")
        bar.pack_propagate(False)

        left = tk.Frame(bar, bg=HEAD)
        left.pack(side="left", padx=18, pady=10)
        tk.Label(left, text=APP_NAME, bg=HEAD, fg="#ffffff",
                 font=(self.f_family, 15, "bold")).pack(anchor="w")
        tk.Label(left, text=APP_SUB, bg=HEAD, fg=DIM,
                 font=(self.f_family, 8)).pack(anchor="w")

        right = tk.Frame(bar, bg=HEAD)
        right.pack(side="right", padx=18, pady=10)
        self.pill = tk.Label(right, text="  ●  Chưa kết nối  ", bg="#2a2f3d", fg=DIM,
                             font=(self.f_family, 9, "bold"), padx=6, pady=5)
        self.pill.pack(side="right")
        self.lbl_pill_detail = tk.Label(right, text="", bg=HEAD, fg=DIM,
                                        font=(self.f_family, 8))
        self.lbl_pill_detail.pack(side="right", padx=(0, 10))

    # ------------------------------------------------------------------ body
    def _build_body(self) -> None:
        self.nb = ttk.Notebook(self)
        self.nb.pack(fill="both", expand=True, padx=12, pady=(10, 0))

        self.tab_over = ttk.Frame(self.nb, style="TFrame")
        self.tab_rom = ttk.Frame(self.nb, style="TFrame")
        self.tab_change = ttk.Frame(self.nb, style="TFrame")
        self.tab_backup = ttk.Frame(self.nb, style="TFrame")
        self.tab_apps = ttk.Frame(self.nb, style="TFrame")
        self.tab_batch = ttk.Frame(self.nb, style="TFrame")
        self.tab_kernel = ttk.Frame(self.nb, style="TFrame")
        self.nb.add(self.tab_over, text="  Tổng quan  ")
        self.nb.add(self.tab_rom, text="  Cài ROM  ")
        self.nb.add(self.tab_change, text="  Đổi máy  ")
        self.nb.add(self.tab_backup, text="  Sao lưu / Khôi phục  ")
        self.nb.add(self.tab_apps, text="  Cài app  ")
        self.nb.add(self.tab_batch, text="  Hàng loạt  ")
        self.nb.add(self.tab_kernel, text="  Kernel (vá boot)  ")

        self._tab_overview()
        self._tab_rom()
        self._tab_change()
        self._tab_backup()
        self._tab_apps()
        self._tab_batch()
        self._tab_kernel()

    # helpers -------------------------------------------------------------
    def card(self, parent, title: str, sub: str = "") -> ttk.Frame:
        outer = ttk.Frame(parent, style="Card.TFrame")
        head = tk.Frame(outer, bg=CARD)
        head.pack(fill="x", padx=14, pady=(11, 4))
        tk.Label(head, text=title, bg=CARD, fg="#ffffff",
                 font=(self.f_family, 10, "bold")).pack(anchor="w")
        if sub:
            tk.Label(head, text=sub, bg=CARD, fg=DIM,
                     font=(self.f_family, 8), justify="left").pack(anchor="w")
        inner = ttk.Frame(outer, style="Card.TFrame")
        inner.pack(fill="both", expand=True, padx=14, pady=(2, 12))
        return outer, inner

    def kv_row(self, parent, row: int, key: str, mono: bool = True) -> tk.Label:
        tk.Label(parent, text=key, bg=CARD, fg=DIM, font=(self.f_family, 8),
                 anchor="w").grid(row=row, column=0, sticky="w", pady=2, padx=(0, 12))
        val = tk.Label(parent, text="—", bg=CARD, fg=FG,
                       font=(self.f_mono if mono else self.f_family, 9), anchor="w")
        val.grid(row=row, column=1, sticky="w", pady=2)
        return val

    def action(self, widget) -> None:
        self.action_widgets.append(widget)

    # ---------------------------------------------------------- tab: tong quan
    def _tab_overview(self) -> None:
        root = self.tab_over
        root.columnconfigure(0, weight=3, uniform="")
        root.columnconfigure(1, weight=2)
        root.rowconfigure(1, weight=1)

        c1, b1 = self.card(root, "Thiết bị", "đọc trực tiếp qua adb - không ghi gì vào máy")
        c1.grid(row=0, column=0, sticky="nsew", padx=(2, 6), pady=(4, 6))
        b1.columnconfigure(1, weight=1)

        self.dv: dict[str, tk.Label] = {}
        rows = [
            ("adb", "adb"),
            ("serial", "Serial"),
            ("state", "Trạng thái"),
            ("model", "Model"),
            ("android", "Android"),
            ("kernel", "Kernel (uname -r)"),
            ("ssaid", "Android ID (SSAID)"),
            ("vbs", "verifiedbootstate"),
            ("warranty", "Knox warranty_bit"),
            ("twrp", "TWRP"),
        ]
        for i, (k, label) in enumerate(rows):
            self.dv[k] = self.kv_row(b1, i, label)

        btns = tk.Frame(b1, bg=CARD)
        btns.grid(row=len(rows), column=0, columnspan=2, sticky="w", pady=(12, 0))
        b = ttk.Button(btns, text="Làm mới", command=self.refresh_device)
        b.pack(side="left")
        b = ttk.Button(btns, text="Reboot → Recovery", command=lambda: self.reboot("recovery"))
        b.pack(side="left", padx=6)
        self.action(b)
        b = ttk.Button(btns, text="Reboot → Android", command=lambda: self.reboot("system"))
        b.pack(side="left")
        self.action(b)

        c2, b2 = self.card(root, "Môi trường", "cần có: adb, ROM đã cài, TWRP")
        c2.grid(row=0, column=1, sticky="nsew", padx=(6, 2), pady=(4, 6))
        b2.columnconfigure(1, weight=1)
        self.ev: dict[str, tk.Label] = {}
        for i, (k, label) in enumerate([
            ("adbp", "Đường dẫn adb"),
            ("roms", "ROM trong data\\rom"),
            ("cat", "Catalog"),
            ("strat", "Chiến lược"),
            ("var", "Fingerprint bảo vệ được"),
        ]):
            self.ev[k] = self.kv_row(b2, i, label, mono=(k in ("adbp",)))
        b = ttk.Button(b2, text="Kiểm tra môi trường", command=self.doctor)
        b.grid(row=6, column=0, columnspan=2, sticky="w", pady=(12, 0))
        self.action(b)

        # --- canh bao gioi han
        c3, b3 = self.card(
            root, "Giới hạn không thể ghi đè (đọc trước khi chạy)",
            "những thứ dưới đây do phần cứng / bootloader quyết định, ghi build.prop không có tác dụng")
        c3.grid(row=1, column=0, columnspan=2, sticky="nsew", padx=2, pady=(6, 8))
        limits = [
            "Play Integrity / Key Attestation: mở bootloader là Knox eFuse 0x1, verifiedbootstate=orange "
            "→ verdict fail. Không file, không module nào sửa được trên S9.",
            "lop kiem tra thiet bi (thu vien kiem tra thiet bi cua he thong) đọc thẳng /proc/cpuinfo, /proc/meminfo, syscall → vẫn thấy Exynos 9810 / 4GB / Mali-G72.",
            "baseband, bootloader, ro.serialno: do BL/CP cấp, phải flash BL/CP khác mới đổi.",
            "Chỉ khai đúng máy thật đang chạy (chiến lược A): 3 model code cùng phần cứng, nhiều build variant ROM custom.",
            "Profile (serial / IMEI / MAC / BSSID / SSAID / GAID / GPS / thời gian cài) thì random vô hạn.",
        ]
        for line in limits:
            tk.Label(b3, text="•  " + line, bg=CARD, fg="#b9c2d4", justify="left",
                     anchor="w", wraplength=1080, font=(self.f_family, 9)).pack(
                fill="x", anchor="w", pady=2)

    # -------------------------------------------------------------- tab: ROM
    def _tab_rom(self) -> None:
        root = self.tab_rom
        root.columnconfigure(0, weight=1)

        c, b = self.card(root, "Cài ROM (Tool 1)",
                         "push ZIP sang máy → twrp install → đọc recovery.log tìm marker → reboot")
        c.grid(row=0, column=0, sticky="nsew", padx=2, pady=(4, 8))
        b.columnconfigure(1, weight=1)

        tk.Label(b, text="File ROM (.zip)", bg=CARD, fg=DIM,
                 font=(self.f_family, 8)).grid(row=0, column=0, sticky="w", pady=4)
        self.var_rom = tk.StringVar(value=self._default_rom())
        ttk.Entry(b, textvariable=self.var_rom).grid(row=0, column=1, sticky="ew", padx=8)
        ttk.Button(b, text="Chọn…", command=self.pick_rom).grid(row=0, column=2)

        tk.Label(b, text="SHA256 (tùy chọn)", bg=CARD, fg=DIM,
                 font=(self.f_family, 8)).grid(row=1, column=0, sticky="w", pady=4)
        self.var_sha = tk.StringVar()
        ttk.Entry(b, textvariable=self.var_sha).grid(row=1, column=1, sticky="ew", padx=8)
        bt = ttk.Button(b, text="Tính SHA256", command=self.calc_sha)
        bt.grid(row=1, column=2)

        self.var_format = tk.BooleanVar(value=False)
        ttk.Checkbutton(b, text="Format data trước khi cài (XÓA TOÀN BỘ /data — app, ảnh, tài khoản)",
                        variable=self.var_format,
                        style="Card.TCheckbutton").grid(row=2, column=0, columnspan=3,
                                                        sticky="w", pady=(10, 2))

        self.lbl_rom_info = tk.Label(b, text="", bg=CARD, fg=DIM, justify="left",
                                     font=(self.f_family, 8))
        self.lbl_rom_info.grid(row=3, column=0, columnspan=3, sticky="w", pady=(4, 0))

        btns = tk.Frame(b, bg=CARD)
        btns.grid(row=4, column=0, columnspan=3, sticky="w", pady=(14, 0))
        bt = ttk.Button(btns, text="Cài ROM", style="Accent.TButton", command=self.do_flash)
        bt.pack(side="left")
        self.action(bt)

        note = (
            "Lần đầu vẫn phải flash TWRP bằng Odin (máy vào Download mode, máy tính cần driver Samsung) — "
            "PC không làm thay bước đó được. Sau khi có TWRP thì tool này chạy hết.\n"
            "ROM chỉ dành cho starlte (S9 Exynos). Cài xong API phải = 32, nếu khác thì Tool 2 sẽ từ chối chạy."
        )
        c2, b2 = self.card(root, "Gộp ROM + neo thời gian thành 1 zip (flash 1 lần)",
                           "chọn ROM → ra 1 file zip: flash xong là có cả ROM lẫn neo, "
                           "không phải flash gói phụ")
        c2.grid(row=1, column=0, sticky="ew", padx=2, pady=(0, 8))
        b2.columnconfigure(1, weight=1)

        tk.Label(b2, text="Số ngày máy 'đã chạy'", bg=CARD, fg=DIM,
                 font=(self.f_family, 8)).grid(row=0, column=0, sticky="w", pady=4)
        self.var_days = tk.StringVar(value="3")
        e = ttk.Entry(b2, textvariable=self.var_days, width=8)
        e.grid(row=0, column=1, sticky="w", padx=8)
        tk.Label(b2, text="0–400 ngày. Mốc này nằm trong kernel → muốn đổi thì gộp lại "
                          "(hoặc tab Kernel vá lại boot.img).",
                 bg=CARD, fg=DIM, font=(self.f_family, 8)).grid(row=0, column=2, sticky="w")

        self.var_kmode = tk.StringVar(value="kernel")
        frm = tk.Frame(b2, bg=CARD)
        frm.grid(row=1, column=0, columnspan=3, sticky="w", pady=(6, 0))
        tk.Label(frm, text="Kiểu neo:", bg=CARD, fg=DIM,
                 font=(self.f_family, 8)).pack(side="left")
        ttk.Radiobutton(frm, text="Kernel — thay boot.img đã vá (1 zip, khuyến nghị)",
                        variable=self.var_kmode, value="kernel",
                        style="TRadiobutton",
                        command=self.update_merge_hint).pack(side="left", padx=(8, 16))
        ttk.Radiobutton(frm, text="Lớp lib — chèn LD_PRELOAD vào /system",
                        variable=self.var_kmode, value="lib",
                        style="TRadiobutton",
                        command=self.update_merge_hint).pack(side="left")

        self.lbl_merge = tk.Label(b2, text="", bg=CARD, fg=DIM, justify="left",
                                  font=(self.f_family, 8))
        self.lbl_merge.grid(row=2, column=0, columnspan=3, sticky="w", pady=(6, 0))

        btns2 = tk.Frame(b2, bg=CARD)
        btns2.grid(row=3, column=0, columnspan=3, sticky="w", pady=(12, 0))
        self.bt_merge = ttk.Button(btns2, text="Gộp → 1 zip (ROM + kernel)",
                                   style="Accent.TButton", command=self.do_merge_rom)
        self.bt_merge.pack(side="left")
        self.action(self.bt_merge)
        bt = ttk.Button(btns2, text="Gộp + Cài luôn (1 click)",
                        command=lambda: self.do_merge_rom(then_flash=True))
        bt.pack(side="left", padx=8)
        self.action(bt)
        bt = ttk.Button(btns2, text="Kiểm tra ROM có gộp được không", command=self.do_inspect_rom)
        bt.pack(side="left", padx=8)
        self.action(bt)

        c3, b3 = self.card(root, "Lưu ý", "")
        c3.grid(row=2, column=0, sticky="ew", padx=2, pady=(0, 8))
        tk.Label(b3, text=note, bg=CARD, fg="#b9c2d4", justify="left", anchor="w",
                 wraplength=1080, font=(self.f_family, 9)).pack(fill="x", anchor="w")

        self.update_rom_info()

    def _default_rom(self) -> str:
        d = util.data_dir("rom")
        try:
            for f in sorted(os.listdir(d)):
                if f.lower().endswith(".zip"):
                    return os.path.join(d, f)
        except OSError:
            pass
        return ""

    def update_rom_info(self) -> None:
        p = self.var_rom.get().strip()
        done = False
        if p and os.path.isfile(p):
            try:
                self.lbl_rom_info.configure(
                    text="%s   (%s)" % (os.path.basename(p), _human(os.path.getsize(p))),
                    fg="#9fd8b8")
                done = True
            except OSError:
                pass
        if not done:
            self.lbl_rom_info.configure(
                text="chưa có file ROM — copy ZIP ROM vào thư mục data\\rom rồi bấm Chọn…",
                fg=WARN)
        if hasattr(self, "lbl_merge"):
            self.update_merge_hint()

    def pick_rom(self) -> None:
        p = filedialog.askopenfilename(
            title="Chọn file ROM ZIP",
            initialdir=util.data_dir("rom") if os.path.isdir(util.data_dir("rom")) else util.ROOT,
            filetypes=[("ZIP ROM", "*.zip"), ("Tất cả", "*.*")])
        if p:
            self.var_rom.set(p)
            self.update_rom_info()

    def calc_sha(self) -> None:
        p = self.var_rom.get().strip()
        if not os.path.isfile(p):
            messagebox.showwarning(APP_NAME, "Chưa chọn file ROM hợp lệ.", parent=self)
            return
        self.log("đang tính sha256: %s" % os.path.basename(p), "dim")

        def work():
            h = util.sha256_file(p)
            self.q.put(("sha", h))
            self.q.put(("log", "sha256 = %s" % h, "ok"))

        threading.Thread(target=work, daemon=True).start()

    # ----------------------------------------------------------- tab: doi may
    def _tab_change(self) -> None:
        root = self.tab_change
        root.columnconfigure(0, weight=5, min=430)
        root.columnconfigure(1, weight=6)
        root.rowconfigure(0, weight=1)

        cf, b = self.card(root, "Thông số profile",
                          "model bị khóa theo SoC thật của máy - chọn sai sẽ bị từ chối")
        cf.grid(row=0, column=0, sticky="nsew", padx=(2, 6), pady=(4, 8))
        b.columnconfigure(1, weight=1)

        def lab(text, r):
            tk.Label(b, text=text, bg=CARD, fg=DIM, font=(self.f_family, 8),
                     anchor="w").grid(row=r, column=0, sticky="w", pady=4, padx=(0, 8))

        allowed = self.cat.allowed_ids() if self.cat else []
        lab("Model", 0)
        self.var_model = tk.StringVar(value="ngẫu nhiên")
        self.cb_model = ttk.Combobox(b, textvariable=self.var_model, state="readonly",
                                     values=["ngẫu nhiên"] + allowed)
        self.cb_model.grid(row=0, column=1, sticky="ew")

        lab("Quốc gia", 1)
        countries = sorted(self.cat.countries.keys()) if self.cat else ["vn"]
        self.var_country = tk.StringVar(value="vn" if "vn" in countries else countries[0])
        self.cb_country = ttk.Combobox(b, textvariable=self.var_country, state="readonly",
                                       values=countries)
        self.cb_country.grid(row=1, column=1, sticky="ew")
        self.cb_country.bind("<<ComboboxSelected>>", lambda e: self.fill_carriers())

        lab("Nhà mạng", 2)
        self.var_carrier = tk.StringVar(value="")
        self.cb_carrier = ttk.Combobox(b, textvariable=self.var_carrier, state="readonly",
                                       values=["ngẫu nhiên"])
        self.cb_carrier.grid(row=2, column=1, sticky="ew")

        lab("Seed", 3)
        seedfr = tk.Frame(b, bg=CARD)
        seedfr.grid(row=3, column=1, sticky="ew")
        self.var_seed = tk.StringVar()
        ttk.Entry(seedfr, textvariable=self.var_seed, width=14).pack(side="left")
        ttk.Button(seedfr, text="ngẫu nhiên", command=self.rand_seed).pack(side="left", padx=6)
        tk.Label(seedfr, text="để trống = random mỗi lần", bg=CARD, fg=DIM,
                 font=(self.f_family, 8)).pack(side="left")

        lab("Kernel", 4)
        kern = tk.Frame(b, bg=CARD)
        kern.grid(row=4, column=1, sticky="ew")
        self.var_kernel = tk.StringVar(value="real")
        ttk.Radiobutton(kern, text="giữ kernel thật (khuyến nghị)", value="real",
                        variable=self.var_kernel).pack(side="left")
        ttk.Radiobutton(kern, text="theo profile", value="profile",
                        variable=self.var_kernel).pack(side="left", padx=8)

        lab("Mốc thời gian", 5)
        upfr = tk.Frame(b, bg=CARD)
        upfr.grid(row=5, column=1, sticky="ew")

        up1 = tk.Frame(upfr, bg=CARD)
        up1.pack(fill="x")
        self.var_uptime = tk.StringVar(value="0")
        ttk.Entry(up1, textvariable=self.var_uptime, width=8).pack(side="left")
        tk.Label(up1, text="uptime base (0 = khớp /proc/uptime thật)", bg=CARD, fg=DIM,
                 font=(self.f_family, 8)).pack(side="left", padx=6)

        up2 = tk.Frame(upfr, bg=CARD)
        up2.pack(fill="x", pady=(5, 0))
        self.var_anchor_on = tk.BooleanVar(value=False)
        ttk.Checkbutton(up2, text="khai máy đã chạy", variable=self.var_anchor_on,
                        style="Card.TCheckbutton").pack(side="left")
        self.var_anchor_days = tk.StringVar(value="7")
        ttk.Entry(up2, textvariable=self.var_anchor_days, width=4).pack(side="left", padx=(6, 2))
        tk.Label(up2, text="ngày", bg=CARD, fg=DIM,
                 font=(self.f_family, 8)).pack(side="left")
        self.var_anchor_hours = tk.StringVar(value="0")
        ttk.Entry(up2, textvariable=self.var_anchor_hours, width=3).pack(side="left", padx=(8, 2))
        tk.Label(up2, text="giờ", bg=CARD, fg=DIM,
                 font=(self.f_family, 8)).pack(side="left")

        up3 = tk.Frame(upfr, bg=CARD)
        up3.pack(fill="x", pady=(3, 0))
        self.var_anchor_boot = tk.BooleanVar(value=True)
        ttk.Checkbutton(up3, text="giữ mốc sau mỗi lần boot (cần root, ghi service.d)",
                        variable=self.var_anchor_boot,
                        style="Card.TCheckbutton").pack(side="left")

        lab("Reset danh tính", 6)
        res = tk.Frame(b, bg=CARD)
        res.grid(row=6, column=1, sticky="ew")
        self.var_ssaid = tk.BooleanVar(value=True)
        self.var_perms = tk.BooleanVar(value=True)
        self.var_google = tk.BooleanVar(value=True)
        ttk.Checkbutton(res, text="SSAID", variable=self.var_ssaid,
                        style="Card.TCheckbutton").pack(side="left")
        ttk.Checkbutton(res, text="runtime-permissions", variable=self.var_perms,
                        style="Card.TCheckbutton").pack(side="left", padx=6)
        ttk.Checkbutton(res, text="GAID/GSF", variable=self.var_google,
                        style="Card.TCheckbutton").pack(side="left")

        lab("Xóa data app", 7)
        wf = tk.Frame(b, bg=CARD)
        wf.grid(row=7, column=1, sticky="ew")
        self.var_wipe_on = tk.BooleanVar(value=False)
        ttk.Checkbutton(wf, text="bật", variable=self.var_wipe_on,
                        style="Card.TCheckbutton").pack(side="left")
        self.var_wipe_pkg = tk.StringVar(value="com.example.app")
        ttk.Entry(wf, textvariable=self.var_wipe_pkg, width=24).pack(side="left", padx=6)

        lab("Cài APK sau khi đổi", 8)
        apkfr = tk.Frame(b, bg=CARD)
        apkfr.grid(row=8, column=1, sticky="ew")
        self.var_install_on = tk.BooleanVar(value=False)
        ttk.Checkbutton(apkfr, text="bật", variable=self.var_install_on,
                        style="Card.TCheckbutton").pack(side="left")
        ttk.Button(apkfr, text="Chọn thư mục APK…",
                   command=self.pick_apk_dir).pack(side="left", padx=6)
        self.lbl_apkdir = tk.Label(b, text="chưa chọn thư mục APK", bg=CARD, fg=DIM,
                                   anchor="w", justify="left", wraplength=380,
                                   font=(self.f_family, 8))
        self.lbl_apkdir.grid(row=9, column=0, columnspan=2, sticky="w", pady=(0, 2))

        lab("Ràng buộc", 10)
        cons = tk.Frame(b, bg=CARD)
        cons.grid(row=10, column=1, sticky="ew")
        self.var_brand = tk.StringVar(value="")
        self.var_model_like = tk.StringVar(value="")
        self.var_os = tk.StringVar(value="")
        self.var_phone_prefix = tk.StringVar(value="")
        for var, hint, w in ((self.var_brand, "brand", 9),
                             (self.var_model_like, "model", 10),
                             (self.var_os, "android", 4)):
            ttk.Entry(cons, textvariable=var, width=w).pack(side="left", padx=(0, 4))
            tk.Label(cons, text=hint, bg=CARD, fg=DIM,
                     font=(self.f_family, 7)).pack(side="left", padx=(0, 8))
        cons2 = tk.Frame(b, bg=CARD)
        cons2.grid(row=11, column=1, sticky="ew", pady=(4, 0))
        ttk.Entry(cons2, textvariable=self.var_phone_prefix, width=16).pack(side="left")
        tk.Label(cons2, text="prefix số ĐT, vd +84096[7]", bg=CARD, fg=DIM,
                 font=(self.f_family, 7)).pack(side="left", padx=6)

        self.var_extra = tk.BooleanVar(value=False)
        ttk.Checkbutton(b, text="ghi đè thêm display/CPU/RAM (không khuyến nghị)",
                        variable=self.var_extra,
                        style="Card.TCheckbutton").grid(row=12, column=0, columnspan=2,
                                                        sticky="w", pady=(8, 0))

        btns = tk.Frame(b, bg=CARD)
        btns.grid(row=13, column=0, columnspan=2, sticky="w", pady=(16, 0))
        bt = ttk.Button(btns, text="Xem trước", command=self.preview_profile)
        bt.pack(side="left")
        bt = ttk.Button(btns, text="Đổi máy", style="Accent.TButton", command=self.do_change)
        bt.pack(side="left", padx=6)
        self.action(bt)
        bt = ttk.Button(btns, text="Chỉ kiểm tra", command=self.do_verify)
        bt.pack(side="left")
        self.action(bt)

        # --- preview
        cp, bp = self.card(root, "Profile sinh ra (xem trước)",
                           "chưa ghi gì vào máy cho tới khi bấm Đổi máy")
        cp.grid(row=0, column=1, sticky="nsew", padx=(6, 2), pady=(4, 8))
        bp.rowconfigure(0, weight=1)
        bp.columnconfigure(0, weight=1)
        self.txt_prev = tk.Text(bp, bg=MONO_BG, fg="#cfe0f5", insertbackground=FG,
                                relief="flat", wrap="none", height=24,
                                font=(self.f_mono, 9), padx=10, pady=8)
        self.txt_prev.grid(row=0, column=0, sticky="nsew")
        sb = ttk.Scrollbar(bp, orient="vertical", command=self.txt_prev.yview)
        sb.grid(row=0, column=1, sticky="ns")
        self.txt_prev.configure(yscrollcommand=sb.set, state="disabled")

        self.fill_carriers()

    def fill_carriers(self) -> None:
        code = self.var_country.get()
        names = ["ngẫu nhiên"]
        if self.cat:
            c = self.cat.countries.get(code) or {}
            names += [x["name"] for x in c.get("carriers", [])]
        self.cb_carrier.configure(values=names)
        self.var_carrier.set("ngẫu nhiên")

    @staticmethod
    def _num(var, default: int = 0) -> int:
        try:
            return max(0, int(str(var.get()).strip() or default))
        except (ValueError, AttributeError):
            return default

    def rand_seed(self) -> None:
        self.var_seed.set(str(int.from_bytes(os.urandom(3), "big")))

    def _change_args(self, **over) -> SimpleNamespace:
        model = self.var_model.get()
        carrier = self.var_carrier.get()
        seed_txt = self.var_seed.get().strip()
        try:
            seed = int(seed_txt) if seed_txt else None
        except ValueError:
            seed = None
        try:
            uptime = max(0, int(self.var_uptime.get().strip() or "0"))
        except ValueError:
            uptime = 0
        ns = SimpleNamespace(
            cmd="change",
            adb_path=self._adb_path(quiet=True),
            serial=None,
            model=None if model in ("ngẫu nhiên", "") else model,
            country=self.var_country.get(),
            carrier=None if carrier in ("ngẫu nhiên", "") else carrier,
            seed=seed,
            kernel=self.var_kernel.get(),
            extra_hardware=bool(self.var_extra.get()),
            soc_lock="exynos9810",
            force_model=False,
            no_reset_ssaid=not self.var_ssaid.get(),
            no_reset_perms=not self.var_perms.get(),
            no_reset_google=not self.var_google.get(),
            wipe_package=(self.var_wipe_pkg.get().strip()
                          if self.var_wipe_on.get() else None),
            install_dir=(getattr(self, "_apk_dir", "") if self.var_install_on.get() else ""),
            brand=self.var_brand.get().strip(),
            model_like=self.var_model_like.get().strip(),
            os_major=int(self.var_os.get().strip() or 0)
            if self.var_os.get().strip().isdigit() else 0,
            phone_prefix=self.var_phone_prefix.get().strip(),
            uptime_s=uptime,
            anchor_days=(self._num(self.var_anchor_days, 0)
                         if self.var_anchor_on.get() else 0),
            anchor_hours=(self._num(self.var_anchor_hours, 0)
                          if self.var_anchor_on.get() else 0),
            anchor_boot=bool(self.var_anchor_boot.get()),
            dry_run=False,
            verify_only=False,
            no_reboot=False,
            yes=False,
            recovery_timeout=300,
            apply_timeout=900,
            boot_timeout=900,
        )
        for k, v in over.items():
            setattr(ns, k, v)
        return ns

    def preview_profile(self) -> None:
        if not self.cat:
            messagebox.showerror(APP_NAME, "Không đọc được data\\models.json.")
            return
        ns = self._change_args()
        try:
            prof = build_profile(
                self.cat, ns.model, ns.country, ns.carrier, ns.seed,
                {"kernel": ns.kernel, "extra_hardware": ns.extra_hardware,
                 "uptime_s": ns.uptime_s, "brand": ns.brand,
                 "model_like": ns.model_like, "os_major": ns.os_major,
                 "phone_prefix": ns.phone_prefix})
        except Exception as e:
            messagebox.showerror(APP_NAME, str(e))
            return
        text = prof.summary()
        text += "\n\n--- khoá ghi vào build.prop: %d suffix + %d exact ---" % (
            len(prof.props_suffix()), len(prof.props_exact()))
        text += "\n--- file /system/Utils: %d ---" % len(prof.utils_files())
        text += "\n--- build variant: %s ---" % prof.variant.get("date_utc", "?")
        if prof.f.get("soc") != "exynos9810":
            text += "\n\n!! CẢNH BÁO: SoC %s khác phần cứng máy — tool sẽ từ chối." % prof.f.get("soc")
        self.txt_prev.configure(state="normal")
        self.txt_prev.delete("1.0", "end")
        self.txt_prev.insert("1.0", text)
        self.txt_prev.configure(state="disabled")
        self.log("xem trước profile: %s %s / %s" % (prof.f["brand"], prof.f["model"],
                                                    prof.f["fingerprint"][:60] + "…"),
                 "dim")

    def pick_apk_dir(self) -> None:
        d = filedialog.askdirectory(title="Chọn thư mục chứa APK cần cài sau khi đổi máy")
        if not d:
            return
        self._apk_dir = d
        try:
            sets = apps_mod.scan_folder(d)
            txt = "%s  (%d bộ APK)" % (d, len(sets))
            self.lbl_apkdir.configure(text=txt, fg="#9fd8b8")
            self.var_install_on.set(True)
            self.log("thư mục APK: %s — %d bộ" % (d, len(sets)), "dim")
        except Exception as e:
            self._apk_dir = ""
            self.var_install_on.set(False)
            self.lbl_apkdir.configure(text="không đọc được: %s" % e, fg=ERR)

    def do_change(self) -> None:
        if not self._need_device():
            return
        ns = self._change_args()
        self.run_task("Đổi máy", lambda log: changer.run(ns, log))

    def do_verify(self) -> None:
        if not self._need_device():
            return
        ns = self._change_args(verify_only=True, dry_run=False)
        self.run_task("Kiểm tra profile", lambda log: changer.run(ns, log))

    def doctor(self) -> None:
        adb_path = self._adb_path()
        if not adb_path:
            return
        ns = SimpleNamespace(cmd="doctor", adb_path=adb_path, serial=None)
        self.run_task("Kiểm tra môi trường", lambda log: cli_mod.cmd_doctor(ns, log))

    def do_flash(self) -> None:
        p = self.var_rom.get().strip()
        if not p or not os.path.isfile(p):
            messagebox.showwarning(APP_NAME, "Chưa chọn file ROM .zip hợp lệ.")
            return
        if not self._need_device():
            return
        ns = SimpleNamespace(
            cmd="flash", adb_path=self._adb_path(quiet=True), serial=None,
            rom=p, sha=(self.var_sha.get().strip() or None),
            format=bool(self.var_format.get()), yes=False,
            recovery_timeout=300, install_timeout=1800, boot_timeout=900)
        self.run_task("Cài ROM", lambda log: rom.run(ns, log))

    def _merge_days(self) -> int:
        raw = (self.var_days.get() or "").strip()
        try:
            days = int(raw or "3")
        except ValueError:
            raise util.Abort("Số ngày phải là số nguyên (0–400).")
        if days < 0 or days > 400:
            raise util.Abort("Số ngày phải trong 0–400.")
        return days

    def _merge_mode(self) -> str:
        try:
            return self.var_kmode.get() or "kernel"
        except Exception:
            return "kernel"

    def do_inspect_rom(self) -> None:
        p = self.var_rom.get().strip()
        if not p or not os.path.isfile(p):
            messagebox.showwarning(APP_NAME, "Chưa chọn file ROM .zip hợp lệ.")
            return
        from . import rommerge as rm
        mode = self._merge_mode()

        def work(log):
            info = rm.inspect_zip(p)
            log("file       : %s" % os.path.basename(p))
            log("kích thước : %s / %d mục" % (util.human_size(int(info["size"])),
                                              info["entries"]))
            log("kiểu ROM   : %s" % info["kind"])
            log("boot.img   : %s — kernel %s%s" % (
                info.get("kernel_entry") or "(không có)",
                info.get("kernel_state") or "?",
                (" / đã vá %s ngày" % info.get("kernel_days"))
                if info.get("kernel_days") else ""))
            log("ROM ghi boot.img từ gói: %s" % ("có" if info.get("kernel_flashes") else "KHÔNG"))
            if mode == "kernel":
                kp = rm.kernel_plan(p)
                if kp["ok"]:
                    log("gộp được — bấm 'Gộp → 1 zip'. Kết quả: ROM + kernel trong 1 file.",
                        "ok")
                    return 0
                log("KHÔNG gộp kernel được: %s" % kp["reason"], "err")
                log("→ dùng goi kernel rieng (tab Kernel) hoac chuyen sang kieu 'Lop lib'.")
                return 1
            if info["merged"]:
                log("đã gộp sẵn lớp lib (mốc %s ngày)" % info["days_current"], "ok")
                return 0
            try:
                rm._check_supported(info)
            except util.Abort as e:
                log("KHÔNG gộp được: %s" % e, "err")
                return 1
            log("gộp được (lớp lib) — bấm 'Gộp → 1 zip'.", "ok")
            return 0

        self.run_task("Kiểm tra ROM", work)
        self.update_merge_hint()

    def update_merge_hint(self) -> None:
        p = self.var_rom.get().strip()
        mode = self._merge_mode()
        if hasattr(self, "bt_merge"):
            self.bt_merge.configure(text=("Gộp → 1 zip (ROM + kernel)" if mode == "kernel"
                                          else "Gộp → 1 zip (ROM + lớp lib)"))
        if not (p and os.path.isfile(p)):
            self.lbl_merge.configure(text="chọn ROM trước đã.", fg=WARN)
            return
        base = os.path.splitext(os.path.basename(p))[0]
        if mode == "kernel":
            self.lbl_merge.configure(
                text=("file ra: %s-FULL.zip (ghi cạnh ROM gốc) + .sha256\n"
                      "Thay đúng mục boot.img bằng ảnh đã vá kernel; mọi mục còn lại giữ "
                      "nguyên từng byte. Flash 1 lần = ROM + neo." % base),
                fg=DIM)
        else:
            self.lbl_merge.configure(
                text=("file ra: %s-MERGED.zip (ghi cạnh ROM gốc) + .sha256\n"
                      "Chèn lớp libtime_anchor (LD_PRELOAD) — nhẹ, nhưng chỉ ăn ở tầng libc."
                      % base), fg=DIM)

    def do_merge_rom(self, then_flash: bool = False) -> None:
        p = self.var_rom.get().strip()
        if not p or not os.path.isfile(p):
            messagebox.showwarning(APP_NAME, "Chưa chọn file ROM .zip hợp lệ.")
            return
        try:
            days = self._merge_days()
        except util.Abort as e:
            messagebox.showwarning(APP_NAME, str(e))
            return
        from . import rommerge as rm
        mode = self._merge_mode()

        base = os.path.splitext(os.path.basename(p))[0]
        suffix = "-FULL.zip" if mode == "kernel" else "-MERGED.zip"
        out = os.path.join(os.path.dirname(os.path.abspath(p)), base + suffix)
        if os.path.exists(out):
            if not messagebox.askyesno(APP_NAME, "Đã có %s — ghi đè?" % os.path.basename(out)):
                return
        holder = {}

        def work(log):
            if mode == "kernel":
                res = rm.merge_kernel(p, out, days=days, log=log, overwrite=True)
            else:
                res = rm.merge(p, out, days=days, log=log, overwrite=True)
            side = rm.write_sha_sidecar(out)
            log("sha256: %s" % res["sha256"], "ok")
            log("file sha256: %s" % os.path.basename(side))
            holder["out"] = out
            holder["sha"] = res["sha256"]
            return 0

        def done(rc):
            if rc == 0 and holder.get("out"):
                self.var_rom.set(holder["out"])
                self.var_sha.set(holder.get("sha", ""))
                self.update_rom_info()
                self.update_merge_hint()
                self._append_console(
                    "đã đặt file ROM = bản gộp (%s) — bấm Cài ROM là flash 1 lần" %
                    ("ROM + kernel" if mode == "kernel" else "ROM + lớp lib"), "ok")
                if then_flash:
                    self._append_console("gộp xong → cài luôn (1 click)", "ok")
                    self.after(400, self.do_flash)

        self.run_task("Gộp ROM" + (" + kernel" if mode == "kernel" else " + neo"),
                      work, on_done=done)

    # --------------------------------------------------------- tab: sao luu
    def _tab_backup(self) -> None:
        root = self.tab_backup
        root.columnconfigure(0, weight=1)
        root.columnconfigure(1, weight=1)
        root.rowconfigure(1, weight=1)

        cb, b = self.card(root, "Sao lưu",
                          "nén trên máy rồi kéo về out\\backups — cần root (hoặc TWRP đã giải mã)")
        cb.grid(row=0, column=0, sticky="nsew", padx=(2, 6), pady=(4, 8))
        b.columnconfigure(1, weight=1)
        b.rowconfigure(1, weight=1)

        tk.Label(b, text="Phạm vi", bg=CARD, fg=DIM, font=(self.f_family, 8)).grid(
            row=0, column=0, sticky="w", pady=4)
        self.var_what = tk.StringVar(value="all")
        ttk.Combobox(b, textvariable=self.var_what, state="readonly",
                     values=["all", "app", "profile", "data"]).grid(
            row=0, column=1, sticky="ew", padx=8)

        tk.Label(b, text="App cần backup", bg=CARD, fg=DIM, font=(self.f_family, 8),
                 anchor="nw").grid(row=1, column=0, sticky="nw", pady=4)
        lf = tk.Frame(b, bg=CARD)
        lf.grid(row=1, column=1, sticky="nsew", padx=8, pady=4)
        lf.columnconfigure(0, weight=1)
        lf.rowconfigure(0, weight=1)
        self.lst_apps = tk.Listbox(lf, selectmode="extended", bg=MONO_BG, fg="#cfe0f5",
                                   relief="flat", selectbackground=ACCENT,
                                   selectforeground="#ffffff", font=(self.f_mono, 9),
                                   height=8, activestyle="none")
        self.lst_apps.grid(row=0, column=0, sticky="nsew")
        sb = ttk.Scrollbar(lf, orient="vertical", command=self.lst_apps.yview)
        sb.grid(row=0, column=1, sticky="ns")
        self.lst_apps.configure(yscrollcommand=sb.set)
        ab = tk.Frame(b, bg=CARD)
        ab.grid(row=2, column=1, sticky="w", padx=8)
        ttk.Button(ab, text="Đọc app trên máy", command=self.load_apps).pack(side="left")
        ttk.Button(ab, text="Chọn tất cả", command=lambda: self.lst_apps.select_set(0, "end")
                   ).pack(side="left", padx=4)
        ttk.Button(ab, text="Bỏ chọn", command=lambda: self.lst_apps.select_clear(0, "end")
                   ).pack(side="left")

        tk.Label(b, text="Thêm package", bg=CARD, fg=DIM, font=(self.f_family, 8)).grid(
            row=3, column=0, sticky="w", pady=4)
        self.var_bk_pkg = tk.StringVar(value="")
        ttk.Entry(b, textvariable=self.var_bk_pkg).grid(row=3, column=1, sticky="ew", padx=8)
        tk.Label(b, text="gõ tay nếu app không có trong danh sách — nhiều app cách nhau dấu phẩy",
                 bg=CARD, fg=DIM, font=(self.f_family, 7)).grid(
            row=4, column=1, sticky="w", padx=8)

        tk.Label(b, text="Ghi chú", bg=CARD, fg=DIM, font=(self.f_family, 8)).grid(
            row=5, column=0, sticky="w", pady=4)
        self.var_bk_note = tk.StringVar(value="")
        ttk.Entry(b, textvariable=self.var_bk_note).grid(row=5, column=1, sticky="ew", padx=8)

        opt = tk.Frame(b, bg=CARD)
        opt.grid(row=6, column=0, columnspan=2, sticky="w", pady=(8, 0))
        self.var_all_apps = tk.BooleanVar(value=False)
        self.var_bk_apk = tk.BooleanVar(value=True)
        self.var_bk_ext = tk.BooleanVar(value=False)
        ttk.Checkbutton(opt, text="tất cả app (-3)", variable=self.var_all_apps,
                        style="Card.TCheckbutton").pack(side="left")
        ttk.Checkbutton(opt, text="kèm APK", variable=self.var_bk_apk,
                        style="Card.TCheckbutton").pack(side="left", padx=8)
        ttk.Checkbutton(opt, text="kèm /sdcard/Android/data", variable=self.var_bk_ext,
                        style="Card.TCheckbutton").pack(side="left")

        btns = tk.Frame(b, bg=CARD)
        btns.grid(row=7, column=0, columnspan=2, sticky="w", pady=(14, 0))
        bt = ttk.Button(btns, text="Sao lưu", style="Accent.TButton", command=self.do_backup)
        bt.pack(side="left")
        self.action(bt)
        bt = ttk.Button(btns, text="Mở thư mục backup",
                        command=lambda: _open_path(util.out_dir("backups")))
        bt.pack(side="left", padx=6)

        cr, b2 = self.card(root, "Khôi phục / Xóa app",
                           "restore ghi đè dữ liệu hiện tại trên máy")
        cr.grid(row=0, column=1, sticky="nsew", padx=(6, 2), pady=(4, 8))
        b2.columnconfigure(0, weight=1)

        self.lbl_bk = tk.Label(b2, text="file backup: chưa chọn", bg=CARD, fg=DIM,
                               anchor="w", justify="left", font=(self.f_family, 8),
                               wraplength=470)
        self.lbl_bk.grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 6))

        bt = ttk.Button(b2, text="Chọn file backup…", command=self.pick_backup)
        bt.grid(row=1, column=0, sticky="w")
        bt = ttk.Button(b2, text="Khôi phục", style="Danger.TButton", command=self.do_restore)
        bt.grid(row=2, column=0, sticky="w", pady=6)
        self.action(bt)
        self.var_reinstall = tk.BooleanVar(value=True)
        ttk.Checkbutton(b2, text="cài lại APK có trong bản backup",
                        variable=self.var_reinstall,
                        style="Card.TCheckbutton").grid(row=3, column=0, sticky="w")
        self.var_with_config = tk.BooleanVar(value=True)
        ttk.Checkbutton(b2, text="khôi phục TẤT CẢ: cấu hình máy + dữ liệu app (cần TWRP)",
                        variable=self.var_with_config,
                        style="Card.TCheckbutton").grid(row=4, column=0, sticky="w")

        tk.Label(b2, text="Xóa toàn bộ dữ liệu app (cookie/session):", bg=CARD, fg=DIM,
                 font=(self.f_family, 8)).grid(row=5, column=0, sticky="w", pady=(12, 2))
        wf = tk.Frame(b2, bg=CARD)
        wf.grid(row=6, column=0, sticky="ew")
        self.var_wipe2 = tk.StringVar(value="com.example.app")
        ttk.Entry(wf, textvariable=self.var_wipe2, width=34).pack(side="left")
        bt = ttk.Button(wf, text="Xóa data app", style="Danger.TButton", command=self.do_wipe)
        bt.pack(side="left", padx=6)
        self.action(bt)

        cl, bl = self.card(root, "Các bản backup đã có", "bấm đúp để chọn khôi phục")
        cl.grid(row=1, column=0, columnspan=2, sticky="nsew", padx=2, pady=(0, 8))
        bl.columnconfigure(0, weight=1)
        bl.rowconfigure(0, weight=1)
        self.lst_bk = tk.Listbox(bl, bg=MONO_BG, fg="#cfe0f5", relief="flat",
                                 selectbackground=ACCENT, selectforeground="#ffffff",
                                 font=(self.f_mono, 9), height=7, activestyle="none")
        self.lst_bk.grid(row=0, column=0, sticky="nsew")
        sb = ttk.Scrollbar(bl, orient="vertical", command=self.lst_bk.yview)
        sb.grid(row=0, column=1, sticky="ns")
        self.lst_bk.configure(yscrollcommand=sb.set)
        self.lst_bk.bind("<Double-Button-1>", lambda e: self.pick_backup())
        bt = ttk.Button(bl, text="Làm mới danh sách", command=self.refresh_backups)
        bt.grid(row=1, column=0, sticky="w", pady=(8, 0))

        self.refresh_backups()

    # ------------------------------------------------------------ tab: cai app
    def _tab_apps(self) -> None:
        root = self.tab_apps
        root.columnconfigure(0, weight=3)
        root.columnconfigure(1, weight=2)
        root.rowconfigure(0, weight=1)

        c1, b = self.card(root, "Cài APK từ thư mục PC",
                          "1 file .apk, bộ split (base + split_config), .xapk / .apks đều được")
        c1.grid(row=0, column=0, sticky="nsew", padx=(2, 6), pady=(4, 8))
        b.columnconfigure(0, weight=1)
        b.rowconfigure(2, weight=1)

        f1 = tk.Frame(b, bg=CARD)
        f1.grid(row=0, column=0, sticky="ew")
        ttk.Button(f1, text="Chọn thư mục APK…", command=self.pick_install_dir).pack(side="left")
        self.lbl_apkset = tk.Label(f1, text="chưa chọn", bg=CARD, fg=DIM,
                                   font=(self.f_family, 8), anchor="w", wraplength=520)
        self.lbl_apkset.pack(side="left", padx=8)

        self.lst_sets = tk.Listbox(b, selectmode="extended", bg=MONO_BG, fg="#cfe0f5",
                                   relief="flat", selectbackground=ACCENT,
                                   selectforeground="#ffffff", font=(self.f_mono, 9),
                                   height=10, activestyle="none")
        self.lst_sets.grid(row=2, column=0, sticky="nsew", pady=6)
        sb = ttk.Scrollbar(b, orient="vertical", command=self.lst_sets.yview)
        sb.grid(row=2, column=1, sticky="ns", pady=6)
        self.lst_sets.configure(yscrollcommand=sb.set)

        opt = tk.Frame(b, bg=CARD)
        opt.grid(row=3, column=0, columnspan=2, sticky="w")
        self.var_apk_downgrade = tk.BooleanVar(value=True)
        self.var_apk_uninstall = tk.BooleanVar(value=False)
        ttk.Checkbutton(opt, text="cho bản thấp hơn (-d)", variable=self.var_apk_downgrade,
                        style="Card.TCheckbutton").pack(side="left")
        ttk.Checkbutton(opt, text="lỗi chữ ký thì gỡ bản cũ rồi cài", variable=self.var_apk_uninstall,
                        style="Card.TCheckbutton").pack(side="left", padx=8)

        btns = tk.Frame(b, bg=CARD)
        btns.grid(row=4, column=0, columnspan=2, sticky="w", pady=(12, 0))
        bt = ttk.Button(btns, text="Cài tất cả", style="Accent.TButton",
                        command=lambda: self.do_install(False))
        bt.pack(side="left")
        self.action(bt)
        bt = ttk.Button(btns, text="Chỉ cài mục đã chọn",
                        command=lambda: self.do_install(True))
        bt.pack(side="left", padx=6)
        self.action(bt)

        c2, b2 = self.card(root, "App đang cài trên máy",
                           "đọc bằng pm list packages -3 — tick để gỡ (xóa cả app + dữ liệu)")
        c2.grid(row=0, column=1, sticky="nsew", padx=(6, 2), pady=(4, 8))
        b2.columnconfigure(0, weight=1)
        b2.rowconfigure(0, weight=1)
        self.lst_installed = tk.Listbox(b2, bg=MONO_BG, fg="#cfe0f5", relief="flat",
                                        selectbackground=ACCENT, font=(self.f_mono, 9),
                                        height=14, activestyle="none")
        self.lst_installed.grid(row=0, column=0, sticky="nsew")
        sb = ttk.Scrollbar(b2, orient="vertical", command=self.lst_installed.yview)
        sb.grid(row=0, column=1, sticky="ns")
        self.lst_installed.configure(yscrollcommand=sb.set)
        self.lbl_appcount = tk.Label(b2, text="chưa đọc", bg=CARD, fg=DIM,
                                     font=(self.f_family, 8), anchor="w")
        self.lbl_appcount.grid(row=1, column=0, columnspan=2, sticky="w", pady=(6, 0))
        bt = ttk.Button(b2, text="Đọc danh sách app", command=self.load_apps)
        bt.grid(row=2, column=0, sticky="w", pady=(6, 0))
        bt = ttk.Button(b2, text="Gỡ app đã chọn", style="Danger.TButton",
                        command=self.do_uninstall)
        bt.grid(row=3, column=0, sticky="w", pady=(6, 0))
        self.action(bt)

    def load_apps(self) -> None:
        if not self._need_device():
            return
        adb_path = self._adb_path(quiet=True)
        serial = self.device.get("serial")

        def work():
            try:
                adb = Adb(adb_path, serial=serial, log=lambda m: None)
                pk = apps_mod.list_packages(adb, third_party=True)
                self.q.put(("apps", pk, ""))
            except Exception as e:
                self.q.put(("apps", [], str(e)))

        threading.Thread(target=work, daemon=True).start()
        self.log("đang đọc danh sách app trên máy…", "dim")

    def _fill_apps(self, pk: list, err: str) -> None:
        if err:
            self.log("đọc danh sách app lỗi: %s" % err, "err")
            return
        cur = set()
        for i in range(self.lst_apps.size()):
            if self.lst_apps.selection_includes(i):
                cur.add(self.lst_apps.get(i))
        self.lst_apps.delete(0, "end")
        self.lst_installed.delete(0, "end")
        for p in pk:
            self.lst_apps.insert("end", p)
            self.lst_installed.insert("end", p)
        for i in range(self.lst_apps.size()):
            if self.lst_apps.get(i) in cur:
                self.lst_apps.selection_set(i)
        self.lbl_appcount.configure(text="%d app cài thêm trên máy" % len(pk), fg="#9fd8b8")
        self.log("đọc được %d app" % len(pk), "ok")

    def pick_install_dir(self) -> None:
        d = filedialog.askdirectory(title="Chọn thư mục chứa APK")
        if not d:
            return
        try:
            sets = apps_mod.scan_folder(d)
        except Exception as e:
            messagebox.showwarning(APP_NAME, str(e))
            return
        self._apk_sets = sets
        self._install_dir = d
        self.lbl_apkset.configure(text="%s  (%d bộ)" % (d, len(sets)), fg="#9fd8b8")
        self.lst_sets.delete(0, "end")
        for st in sets:
            size = sum(os.path.getsize(f) for f in st["files"] if os.path.isfile(f))
            self.lst_sets.insert("end", "%-42s %-8s %s" % (
                st["label"][:42], st["kind"], _human(size)))

    def do_install(self, only_selected: bool) -> None:
        if not getattr(self, "_apk_sets", None):
            messagebox.showwarning(APP_NAME, "Chưa chọn thư mục APK.")
            return
        if not self._need_device():
            return
        sets = self._apk_sets
        if only_selected:
            idx = list(self.lst_sets.curselection())
            sets = [s for i, s in enumerate(sets) if i in idx]
            if not sets:
                messagebox.showwarning(APP_NAME, "Chưa chọn bộ APK nào.")
                return
        adb_path = self._adb_path(quiet=True)
        serial = self.device.get("serial")
        downgrade = bool(self.var_apk_downgrade.get())
        uninstall = bool(self.var_apk_uninstall.get())

        def work(log):
            adb = Adb(adb_path, serial=serial, log=lambda m: None)
            adb.pick_one()
            apps_mod.ensure_android(adb, timeout=600, log=log)
            res = apps_mod.install_sets(adb, sets, log, allow_downgrade=downgrade,
                                        grant=True, uninstall_first=uninstall)
            ok = len([r for r in res if r["ok"]])
            log("")
            log("kết quả: %d/%d bộ cài được" % (ok, len(res)))
            for r in res:
                if not r["ok"]:
                    log("  LỖI %s: %s" % (r["label"], r["msg"]))
            return 0 if ok == len(res) else 1

        self.run_task("Cài APK", work)

    def refresh_backups(self) -> None:
        self.lst_bk.delete(0, "end")
        self._backups = []
        d = util.out_dir("backups")
        try:
            files = sorted((f for f in os.listdir(d) if f.endswith(".tar.gz")), reverse=True)
        except OSError:
            files = []
        for f in files:
            p = os.path.join(d, f)
            try:
                size = _human(os.path.getsize(p))
            except OSError:
                size = "?"
            self._backups.append(p)
            self.lst_bk.insert("end", "%s   (%s)" % (f, size))
        if not files:
            self.lst_bk.insert("end", "  — chưa có bản backup nào —")

    def pick_backup(self) -> None:
        sel = self.lst_bk.curselection()
        if sel and getattr(self, "_backups", None):
            idx = sel[0]
            if idx < len(self._backups):
                self._backup_file = self._backups[idx]
                self.lbl_bk.configure(text="file backup: %s" % os.path.basename(self._backup_file),
                                      fg="#9fd8b8")
                return
        p = filedialog.askopenfilename(
            title="Chọn file backup",
            initialdir=util.out_dir("backups"),
            filetypes=[("Backup", "*.tar.gz"), ("Tất cả", "*.*")])
        if p:
            self._backup_file = p
            self.lbl_bk.configure(text="file backup: %s" % os.path.basename(p), fg="#9fd8b8")

    def _backup_packages(self) -> list:
        pkgs = [self.lst_apps.get(i) for i in self.lst_apps.curselection()]
        manual = self.var_bk_pkg.get().strip()
        if manual:
            for chunk in manual.replace(";", ",").split(","):
                for p in chunk.split():
                    if p and p not in pkgs:
                        pkgs.append(p)
        return pkgs

    def do_backup(self) -> None:
        if not self._need_device():
            return
        pkgs = self._backup_packages()
        all_apps = bool(self.var_all_apps.get())
        what = self.var_what.get()
        if what in ("app", "all") and not pkgs and not all_apps:
            messagebox.showwarning(
                APP_NAME,
                "Chưa chọn app nào.\n\nBấm «Đọc app trên máy» rồi chọn app cần backup,\n"
                "hoặc tick «tất cả app (-3)», hoặc gõ tay tên package.")
            return
        ns = SimpleNamespace(cmd="backup", adb_path=self._adb_path(quiet=True), serial=None,
                             what=what, package=",".join(pkgs), packages=pkgs,
                             all_apps=all_apps,
                             no_apk=not bool(self.var_bk_apk.get()),
                             with_external=bool(self.var_bk_ext.get()),
                             note=self.var_bk_note.get().strip(),
                             timeout=1800, recovery_timeout=300)
        self.run_task("Sao lưu", lambda log: backup_mod.do_backup(ns, log),
                      on_done=lambda rc: self.refresh_backups())

    def do_restore(self) -> None:
        f = getattr(self, "_backup_file", "")
        if not f or not os.path.isfile(f):
            messagebox.showwarning(APP_NAME, "Chưa chọn file backup.")
            return
        if not self._need_device():
            return
        ns = SimpleNamespace(cmd="restore", adb_path=self._adb_path(quiet=True), serial=None,
                             file=f, packages=None, only=None, timeout=1800,
                             no_reboot=False, yes=False, clean=True,
                             reinstall=bool(self.var_reinstall.get()), list_only=False,
                             with_config=bool(self.var_with_config.get()),
                             recovery_timeout=300, boot_timeout=600)
        self.run_task("Khôi phục", lambda log: backup_mod.do_restore(ns, log))

    def do_wipe(self) -> None:
        if not self._need_device():
            return
        pkg = self.var_wipe2.get().strip()
        if "." not in pkg:
            messagebox.showwarning(APP_NAME, "Package không hợp lệ (ví dụ com.example.app).")
            return
        ns = SimpleNamespace(cmd="wipe-app", adb_path=self._adb_path(quiet=True), serial=None,
                             package=pkg, packages=[p.strip() for p in pkg.split(",") if p.strip()],
                             yes=False, recovery_timeout=300)
        self.run_task("Xóa data app", lambda log: backup_mod.do_wipe_app(ns, log))


    # ------------------------------------------------------------ tab: hang loat
    def _tab_batch(self) -> None:
        root = self.tab_batch
        root.columnconfigure(0, weight=2)
        root.columnconfigure(1, weight=3)
        root.rowconfigure(0, weight=1)

        c1, b1 = self.card(root, "Thiết bị", "tick nhiều máy để chạy cùng lúc")
        c1.grid(row=0, column=0, sticky="nsew", padx=(2, 6), pady=(4, 8))
        b1.columnconfigure(0, weight=1)
        b1.rowconfigure(0, weight=1)
        self.lst_dev = tk.Listbox(b1, selectmode="extended", bg=MONO_BG, fg="#cfe0f5",
                                  relief="flat", selectbackground=ACCENT,
                                  selectforeground="#ffffff", font=(self.f_mono, 9),
                                  height=10, activestyle="none")
        self.lst_dev.grid(row=0, column=0, sticky="nsew")
        sb = ttk.Scrollbar(b1, orient="vertical", command=self.lst_dev.yview)
        sb.grid(row=0, column=1, sticky="ns")
        self.lst_dev.configure(yscrollcommand=sb.set)
        self.lbl_devcount = tk.Label(b1, text="chưa quét", bg=CARD, fg=DIM,
                                     font=(self.f_family, 8), anchor="w")
        self.lbl_devcount.grid(row=1, column=0, columnspan=2, sticky="w", pady=(6, 0))
        db = tk.Frame(b1, bg=CARD)
        db.grid(row=2, column=0, columnspan=2, sticky="w", pady=(6, 0))
        ttk.Button(db, text="Quét thiết bị", command=self.scan_devices).pack(side="left")
        ttk.Button(db, text="Chọn tất cả",
                   command=lambda: self.lst_dev.select_set(0, "end")).pack(side="left", padx=4)
        ttk.Button(db, text="Bỏ chọn",
                   command=lambda: self.lst_dev.select_clear(0, "end")).pack(side="left")

        c2, b2 = self.card(root, "Chạy hàng loạt",
                           "mỗi máy chạy lần lượt, xong máy này mới sang máy khác")
        c2.grid(row=0, column=1, sticky="nsew", padx=(6, 2), pady=(4, 8))
        for i in range(2):
            b2.columnconfigure(i, weight=1)

        acts = [
            ("Random & Change ALL", lambda: self.run_batch(
                "Change ALL", batch_mod.change_all)),
            ("Backup ALL", lambda: self.run_batch(
                "Backup ALL", batch_mod.backup_all)),
            ("Backup + Change ALL", lambda: self.run_batch(
                "Backup + Change ALL", batch_mod.backup_change_all)),
            ("Change + Factory ALL", lambda: self.run_batch(
                "Change + Factory ALL", batch_mod.change_factory_all)),
            ("Backup + Change + Factory", lambda: self.run_batch(
                "Backup + Change + Factory", batch_mod.backup_change_factory_all)),
            ("Wipe app ALL", lambda: self.run_batch("Wipe ALL", batch_mod.wipe_all)),
            ("Uninstall app ALL", lambda: self.run_batch(
                "Uninstall ALL", batch_mod.uninstall_all)),
            ("Restore ALL…", self.do_restore_all),
        ]
        for i, (text, cmd) in enumerate(acts):
            bt = ttk.Button(b2, text=text, style="Accent.TButton" if i < 5 else "TButton",
                            command=cmd)
            bt.grid(row=i // 2, column=i % 2, sticky="ew", padx=3, pady=4)
            self.action(bt)

        self.var_rotate = tk.BooleanVar(value=False)
        ttk.Checkbutton(b2, text="Restore ALL: xoay vòng file (máy 1←file 1, máy 2←file 2…)",
                        variable=self.var_rotate,
                        style="Card.TCheckbutton").grid(row=4, column=0, columnspan=2,
                                                        sticky="w", pady=(6, 0))

        cp, bp = self.card(root, "Proxy / Factory",
                           "proxy dạng host:port (không user/pass) — áp cho các máy đã tick")
        cp.grid(row=1, column=0, columnspan=2, sticky="ew", padx=2, pady=(0, 8))
        bp.columnconfigure(3, weight=1)
        self.var_proxy = tk.StringVar(value="")
        ttk.Entry(bp, textvariable=self.var_proxy, width=24).grid(row=0, column=0, sticky="w")
        bt = ttk.Button(bp, text="Set proxy ALL",
                        command=lambda: self.do_proxy(False))
        bt.grid(row=0, column=1, padx=6)
        self.action(bt)
        bt = ttk.Button(bp, text="Xóa proxy ALL", command=lambda: self.do_proxy(True))
        bt.grid(row=0, column=2)
        self.action(bt)
        bt = ttk.Button(bp, text="Factory 1 máy đang chọn", style="Danger.TButton",
                        command=self.do_factory)
        bt.grid(row=1, column=0, columnspan=2, sticky="w", pady=(10, 0))
        self.action(bt)

    def scan_devices(self) -> None:
        adb_path = self._adb_path(quiet=True)
        if not adb_path:
            messagebox.showerror(APP_NAME, "Chưa có adb.exe trong bin\\.")
            return
        self.log("đang quét thiết bị…", "dim")

        def work():
            rows = []
            try:
                adb = Adb(adb_path, log=lambda m: None)
                for serial, state in adb.devices():
                    model = ""
                    if state in ("device", "recovery"):
                        try:
                            model = adb.getprop("ro.product.model") if adb.serial == serial else ""
                            tmp = Adb(adb_path, serial=serial, log=lambda m: None)
                            model = tmp.getprop("ro.product.model")
                        except Exception:
                            model = ""
                    rows.append((serial, model, state))
                self.q.put(("devs", rows, ""))
            except Exception as e:
                self.q.put(("devs", [], str(e)))

        threading.Thread(target=work, daemon=True).start()

    def _fill_devices(self, rows, err) -> None:
        if err:
            self.log("quét thiết bị lỗi: %s" % err, "err")
            return
        self.lst_dev.delete(0, "end")
        for serial, model, state in rows:
            self.lst_dev.insert("end", "%-18s %-14s %s" % (serial, model or "?", state))
        self._device_rows = rows
        ok = [r for r in rows if r[2] in ("device", "recovery")]
        self.lbl_devcount.configure(text="%d máy sẵn sàng / %d cổng" % (len(ok), len(rows)),
                                    fg="#9fd8b8" if ok else WARN)
        self.log("quét được %d máy" % len(ok), "ok")

    def selected_serials(self) -> list:
        rows = getattr(self, "_device_rows", []) or []
        out = []
        for i in self.lst_dev.curselection():
            if i < len(rows):
                out.append(rows[i][0])
        if not out and self.device.get("serial"):
            out = [self.device["serial"]]
        return out

    def _batch_args(self, **over) -> SimpleNamespace:
        ns = self._change_args()
        pkgs = self._backup_packages()
        ns.serials = self.selected_serials() or None
        ns.what = self.var_what.get()
        ns.packages = pkgs
        ns.package = ",".join(pkgs)
        ns.all_apps = bool(self.var_all_apps.get())
        ns.no_apk = not bool(self.var_bk_apk.get())
        ns.with_external = bool(self.var_bk_ext.get())
        ns.note = self.var_bk_note.get().strip()
        ns.timeout = 1800
        ns.clean = True
        ns.reinstall = True
        ns.list_only = False
        ns.with_config = True
        for k, v in over.items():
            setattr(ns, k, v)
        return ns

    def run_batch(self, name: str, fn) -> None:
        serials = self.selected_serials()
        if not serials:
            messagebox.showwarning(APP_NAME, "Chưa chọn máy nào ở danh sách bên trái.")
            return
        ns = self._batch_args()
        self.run_task(name, lambda log: fn(ns, log))

    def do_restore_all(self) -> None:
        files = filedialog.askopenfilenames(
            title="Chọn file backup (chọn 1 hoặc nhiều)",
            initialdir=util.out_dir("backups"),
            filetypes=[("Backup", "*.tar.gz"), ("Tất cả", "*.*")])
        if not files:
            return
        serials = self.selected_serials()
        if not serials:
            messagebox.showwarning(APP_NAME, "Chưa chọn máy nào.")
            return
        ns = self._batch_args(files=list(files), file=files[0],
                              rotate=bool(self.var_rotate.get()))
        self.run_task("Restore ALL", lambda log: batch_mod.restore_all(ns, log))

    def do_proxy(self, clear: bool) -> None:
        serials = self.selected_serials()
        if not serials:
            messagebox.showwarning(APP_NAME, "Chưa chọn máy nào.")
            return
        target = self.var_proxy.get().strip()
        if not clear and ":" not in target:
            messagebox.showwarning(APP_NAME, "Nhập proxy dạng host:port (vd 103.1.2.3:8080).")
            return
        ns = SimpleNamespace(cmd="proxy", adb_path=self._adb_path(quiet=True),
                             serials=serials, proxy=target, clear=clear,
                             boot_timeout=600, yes=False, recovery_timeout=300)
        self.run_task("Proxy", lambda log: batch_mod.proxy_all(ns, log))

    def do_factory(self) -> None:
        serials = self.selected_serials()
        if not serials:
            messagebox.showwarning(APP_NAME, "Chưa chọn máy nào.")
            return
        ns = SimpleNamespace(cmd="factory", adb_path=self._adb_path(quiet=True),
                             serial=serials[0], yes=False, no_reboot=False,
                             install_dir=(getattr(self, "_apk_dir", "")
                                          if self.var_install_on.get() else None),
                             recovery_timeout=300, boot_timeout=900)
        self.run_task("Factory reset", lambda log: rom.do_factory(ns, log))

    def do_uninstall(self) -> None:
        idx = list(self.lst_installed.curselection())
        pkgs = [self.lst_installed.get(i) for i in idx]
        if not pkgs:
            messagebox.showwarning(APP_NAME, "Tick app cần gỡ ở danh sách bên phải.")
            return
        if not messagebox.askyesno(APP_NAME, "Gỡ %d app (xóa cả app + dữ liệu)?" % len(pkgs)):
            return
        ns = SimpleNamespace(cmd="uninstall", adb_path=self._adb_path(quiet=True),
                             serial=None, packages=pkgs, package=",".join(pkgs),
                             boot_timeout=600, yes=True, recovery_timeout=300)

        def work(log):
            adb = Adb(ns.adb_path, serial=self.device.get("serial"), log=log)
            adb.pick_one()
            apps_mod.ensure_android(adb, timeout=600, log=log)
            rows = apps_mod.uninstall_packages(adb, pkgs, log)
            return 0 if all(r[1] for r in rows) else 1

        self.run_task("Gỡ app", work, on_done=lambda rc: self.load_apps())

    # --------------------------------------------------------- tab: kernel
    def _tab_kernel(self) -> None:
        root = self.tab_kernel
        root.columnconfigure(0, weight=1)

        c, b = self.card(
            root, "Neo thời gian ở mức kernel (vá boot.img · v4)",
            "không module, không root, không đụng /system — app đọc bằng syscall thô hay vDSO đều thấy cùng một mốc\n"
            "6 điểm: monotonic/boottime · /proc/uptime · jiffies · btime · boot_id · CLOCK_MONOTONIC_RAW (cả syscall và vDSO)")
        c.grid(row=0, column=0, sticky="ew", padx=2, pady=(4, 8))
        b.columnconfigure(1, weight=1)

        tk.Label(b, text="Ảnh nguồn", bg=CARD, fg=DIM,
                 font=(self.f_family, 8)).grid(row=0, column=0, sticky="w", pady=4)
        self.var_kimg = tk.StringVar(value=self._default_kimg())
        ttk.Entry(b, textvariable=self.var_kimg).grid(row=0, column=1, sticky="ew", padx=8)
        bt = ttk.Button(b, text="Chọn…", command=self.pick_kimg)
        bt.grid(row=0, column=2)
        self.action(bt)
        tk.Label(b, text="boot.img của ROM, hoặc file ROM .zip (tool tự lấy boot.img bên trong)",
                 bg=CARD, fg=DIM, font=(self.f_family, 8)).grid(row=1, column=1, sticky="w", padx=8)

        self.lbl_kinfo = tk.Label(b, text="chưa đọc — bấm «Đọc trạng thái»", bg=CARD, fg=DIM,
                                  justify="left", font=(self.f_mono, 8))
        self.lbl_kinfo.grid(row=2, column=0, columnspan=3, sticky="w", pady=(8, 0))

        rowb = tk.Frame(b, bg=CARD)
        rowb.grid(row=3, column=0, columnspan=3, sticky="w", pady=(10, 0))
        bt = ttk.Button(rowb, text="Đọc trạng thái", command=self.do_kinspect)
        bt.pack(side="left")
        self.action(bt)
        bt = ttk.Button(rowb, text="Lưu boot gốc + ZIP khôi phục", command=self.do_ksave_orig)
        bt.pack(side="left", padx=8)
        self.action(bt)

        c2, b2 = self.card(root, "Vá / đổi mốc",
                           "ảnh .img để fastboot flash boot, hoặc ZIP để TWRP → Install")
        c2.grid(row=1, column=0, sticky="ew", padx=2, pady=(0, 8))
        b2.columnconfigure(1, weight=1)

        tk.Label(b2, text="Số ngày máy 'đã chạy'", bg=CARD, fg=DIM,
                 font=(self.f_family, 8)).grid(row=0, column=0, sticky="w", pady=4)
        self.var_kdays = tk.StringVar(value="3")
        ttk.Entry(b2, textvariable=self.var_kdays, width=8).grid(row=0, column=1, sticky="w", padx=8)
        tk.Label(b2, text="1–365 · cộng vào uptime, trừ vào btime; CLOCK_REALTIME không đổi",
                 bg=CARD, fg=DIM, font=(self.f_family, 8)).grid(row=0, column=2, sticky="w")

        tk.Label(b2, text="boot_id (tùy chọn)", bg=CARD, fg=DIM,
                 font=(self.f_family, 8)).grid(row=1, column=0, sticky="w", pady=4)
        self.var_kbootid = tk.StringVar(value="")
        ttk.Entry(b2, textvariable=self.var_kbootid).grid(row=1, column=1, sticky="ew", padx=8)
        tk.Label(b2, text="để trống = giữ boot_id cũ, hoặc sinh ngẫu nhiên (mỗi máy một cái)",
                 bg=CARD, fg=DIM, font=(self.f_family, 8)).grid(row=1, column=2, sticky="w")

        self.lbl_kresult = tk.Label(b2, text="", bg=CARD, fg=DIM, justify="left",
                                    font=(self.f_mono, 8))
        self.lbl_kresult.grid(row=2, column=0, columnspan=3, sticky="w", pady=(6, 0))

        rowb2 = tk.Frame(b2, bg=CARD)
        rowb2.grid(row=3, column=0, columnspan=3, sticky="w", pady=(12, 0))
        bt = ttk.Button(rowb2, text="Vá & lưu .img", style="Accent.TButton",
                        command=lambda: self.do_kpatch(False))
        bt.pack(side="left")
        self.action(bt)
        bt = ttk.Button(rowb2, text="Vá & tạo ZIP flash TWRP",
                        command=lambda: self.do_kpatch(True))
        bt.pack(side="left", padx=8)
        self.action(bt)

        c3, b3 = self.card(root, "Trước khi flash", "")
        c3.grid(row=2, column=0, sticky="ew", padx=2, pady=(0, 8))
        tk.Label(b3, justify="left", anchor="w", wraplength=1080, bg=CARD, fg="#b9c2d4",
                 font=(self.f_family, 9),
                 text=(
                     "· Chỉ dùng cho kernel 4.9.325 của ROM này — ảnh kernel khác tool sẽ từ chối, không vá bừa.\n"
                     "· Đang bật libtime_anchor.so (neo mức libc) thì tắt trước, không thì cộng 2 lần: "
                     "TWRP → Terminal → sh /system/bin/otis_set_anchor 0 → reboot.\n"
                     "· Giữ file boot gốc ở thư mục out\\kernel để đường lui; hỏng thì flash ZIP khôi phục.\n"
                     "· Play Integrity / TEE vẫn fail khi bootloader mở — bản vá này không liên quan."
                 )).pack(fill="x", anchor="w")

    def _k_out(self, name: str) -> str:
        return os.path.join(util.out_dir("kernel"), name)

    def _default_kimg(self) -> str:
        for d in (util.data_dir("rom"), util.out_dir("kernel")):
            try:
                for f in sorted(os.listdir(d)):
                    if f.lower().endswith((".img", ".zip")):
                        return os.path.join(d, f)
            except OSError:
                pass
        return ""

    def pick_kimg(self) -> None:
        p = filedialog.askopenfilename(
            title="Chọn boot.img hoặc ROM .zip",
            initialdir=util.data_dir("rom") if os.path.isdir(util.data_dir("rom")) else util.ROOT,
            filetypes=[("Boot image / ROM", "*.img *.zip"), ("Tất cả", "*.*")])
        if p:
            self.var_kimg.set(p)
            self.lbl_kinfo.configure(text="đã chọn: %s — bấm «Đọc trạng thái»"
                                          % os.path.basename(p), fg=FG)

    def _kin_src(self):
        p = self.var_kimg.get().strip()
        if not p or not os.path.isfile(p):
            messagebox.showwarning(APP_NAME, "Chưa chọn boot.img hoặc ROM .zip hợp lệ.", parent=self)
            return None
        return p

    def _k_days(self) -> int:
        try:
            d = int(self.var_kdays.get().strip())
        except ValueError:
            raise util.Abort("Số ngày phải là số nguyên 1–365.")
        if not 1 <= d <= 365:
            raise util.Abort("Số ngày phải trong 1–365.")
        return d

    def do_kinspect(self) -> None:
        p = self._kin_src()
        if not p:
            return
        from . import kpatcher as kp
        holder = {}

        def work(log):
            log("đọc %s …" % os.path.basename(p))
            try:
                info = kp.inspect_file(p)
            except kp.KErr as e:
                log(str(e))
                return 1
            except Exception as e:
                log("không đọc được: %s" % e)
                return 1
            holder["info"] = info
            log("kích thước %s · sha256 %s…" % (_human(info["size"]), info["sha256"][:16]))
            if info["state"] == "patched":
                log("ĐÃ VÁ v4: %s ngày · boot_id %s" % (info["days"], info["boot_id"]))
            elif info["state"] == "partial":
                log("ĐÃ VÁ bản cũ v3 (%s ngày, boot_id %s) — còn thiếu MONOTONIC_RAW, bấm Vá để bổ sung"
                    % (info["days"], info["boot_id"]))
            elif info["state"] == "orig":
                log("kernel GỐC (chưa vá) — vá được")
            else:
                log("KHÔNG khớp kernel của ROM này — tool sẽ từ chối vá")
            return 0

        self.run_task("Đọc kernel", work, on_done=lambda rc: self._kinspect_done(holder))

    def _kinspect_done(self, holder) -> None:
        info = holder.get("info")
        if not info:
            return
        if info["state"] == "patched":
            self.lbl_kinfo.configure(
                text="ĐÃ VÁ v4 · %s ngày · boot_id %s\n%s · sha256 %s"
                     % (info["days"], info["boot_id"], _human(info["size"]), info["sha256"][:32]),
                fg=OK)
            if info.get("days"):
                self.var_kdays.set(str(info["days"]))
            if info.get("boot_id"):
                self.var_kbootid.set(info["boot_id"])
        elif info["state"] == "partial":
            self.lbl_kinfo.configure(
                text="ĐÃ VÁ v3 (thiếu MONOTONIC_RAW) · %s ngày · boot_id %s\n%s · bấm «Vá» để nâng lên v4"
                     % (info["days"], info["boot_id"], _human(info["size"])), fg=WARN)
            if info.get("days"):
                self.var_kdays.set(str(info["days"]))
            if info.get("boot_id"):
                self.var_kbootid.set(info["boot_id"])
        elif info["state"] == "orig":
            self.lbl_kinfo.configure(
                text="KERNEL GỐC (chưa vá) · %s · sha256 %s"
                     % (_human(info["size"]), info["sha256"][:32]), fg=WARN)
        else:
            self.lbl_kinfo.configure(
                text="KHÔNG KHỚP kernel 4.9.325 của ROM này — không vá được (tool sẽ từ chối)",
                fg=ERR)

    def do_kpatch(self, want_zip: bool = False) -> None:
        p = self._kin_src()
        if not p:
            return
        try:
            days = self._k_days()
        except util.Abort as e:
            messagebox.showwarning(APP_NAME, str(e), parent=self)
            return
        bid = self.var_kbootid.get().strip()
        from . import kpatcher as kp
        if bid:
            try:
                kp.parse_uuid(bid)
            except kp.KErr as e:
                messagebox.showwarning(APP_NAME, str(e), parent=self)
                return

        base = os.path.splitext(os.path.basename(p))[0]
        dst = self._k_out("%s-ANCHOR-%dd.img" % (base, days))
        zpath = self._k_out("%s-ANCHOR-%dd.zip" % (base, days))
        holder = {}

        def work(log):
            try:
                r = kp.build_image(p, days, bid, out_path=dst)
            except kp.KErr as e:
                log(str(e))
                return 1
            holder.update(r)
            log("vá xong: %s (%s)" % (os.path.basename(dst), _human(r["bytes"])))
            log("%d byte thay đổi · %d ngày · boot_id %s" % (r["diff"], r["days"], r["boot_id"]))
            log("sha256: %s" % r["sha256"])
            if want_zip:
                kp.make_flash_zip(dst, zpath, "OTIS KERNEL ANCHOR %d ngay" % days)
                holder["zip"] = zpath
                log("zip flash: %s (%s)" % (os.path.basename(zpath), _human(os.path.getsize(zpath))))
            return 0

        self.run_task("Vá kernel (%d ngày)" % days, work, on_done=lambda rc: self._kpatch_done(rc, holder))

    def _kpatch_done(self, rc: int, holder) -> None:
        if rc != 0 or not holder.get("out"):
            return
        txt = "đã lưu: %s" % holder["out"]
        if holder.get("zip"):
            txt += "\nzip flash: %s" % holder["zip"]
        self.lbl_kresult.configure(text=txt, fg=OK)
        self._append_console("kernel: %d ngày · %s" % (holder["days"], holder["boot_id"]), "ok")
        self.do_kinspect()

    def do_ksave_orig(self) -> None:
        p = self._kin_src()
        if not p:
            return
        from . import kpatcher as kp
        base = os.path.splitext(os.path.basename(p))[0]
        dst = self._k_out("%s-BOOT-GOC.img" % base)
        zpath = self._k_out("%s-RESTORE.zip" % base)
        holder = {}

        def work(log):
            try:
                boot = kp.load_boot(p)
            except kp.KErr as e:
                log(str(e))
                return 1
            with open(dst, "wb") as f:
                f.write(boot)
            kp.make_flash_zip(dst, zpath, "OTIS - KHOI PHUC KERNEL GOC")
            holder["img"] = dst
            holder["zip"] = zpath
            log("boot gốc: %s (%s)" % (os.path.basename(dst), _human(len(boot))))
            log("zip khôi phục: %s" % os.path.basename(zpath))
            return 0

        def done(rc):
            if rc == 0 and holder.get("img"):
                self._kpatch_done(0, {"out": holder["img"], "zip": holder.get("zip"),
                                      "days": 0, "boot_id": "(boot gốc)"})

        self.run_task("Lưu boot gốc", work, on_done=done)

    # -------------------------------------------------------------- console
    def _build_console(self) -> None:
        wrap = tk.Frame(self, bg=BG)
        wrap.pack(fill="both", padx=12, pady=(6, 0))

        head = tk.Frame(wrap, bg=BG)
        head.pack(fill="x")
        tk.Label(head, text="NHẬT KÝ", bg=BG, fg=DIM,
                 font=(self.f_family, 8, "bold")).pack(side="left")
        for txt, cmd in (("Xoá", self.clear_log),
                         ("Mở Logs", lambda: _open_path(os.path.join(util.ROOT, "Logs"))),
                         ("Lưu log…", self.save_log)):
            ttk.Button(head, text=txt, command=cmd).pack(side="right", padx=(6, 0))

        box = tk.Frame(wrap, bg=BORDER, bd=0)
        box.pack(fill="both", expand=True, pady=(4, 0))
        self.console = tk.Text(box, bg=MONO_BG, fg="#c3ccda", relief="flat",
                               height=11, wrap="word", insertbackground=FG,
                               font=(self.f_mono, 9), padx=10, pady=8)
        self.console.pack(side="left", fill="both", expand=True)
        sb = ttk.Scrollbar(box, orient="vertical", command=self.console.yview)
        sb.pack(side="right", fill="y")
        self.console.configure(yscrollcommand=sb.set, state="disabled")
        self.console.tag_configure("ok", foreground=OK)
        self.console.tag_configure("err", foreground=ERR)
        self.console.tag_configure("warn", foreground=WARN)
        self.console.tag_configure("dim", foreground="#6f7a8d")
        self.console.tag_configure("hi", foreground="#7fb3ff")
        self.console.tag_configure("title", foreground="#ffffff")

    def log(self, msg: str, tag: str = "") -> None:
        """Thread-safe: chi day vao queue, main thread moi ghi widget."""
        self.q.put(("log", str(msg), tag))

    def _append_console(self, msg: str, tag: str = "") -> None:
        self.console.configure(state="normal")
        stamp = time.strftime("%H:%M:%S")
        self.console.insert("end", "%s  " % stamp, ("dim",))
        self.console.insert("end", msg + "\n", (tag,) if tag else ())
        # gioi han bo nho
        if int(self.console.index("end-1c").split(".")[0]) > 4000:
            self.console.delete("1.0", "1200.0")
        self.console.see("end")
        self.console.configure(state="disabled")

    def clear_log(self) -> None:
        self.console.configure(state="normal")
        self.console.delete("1.0", "end")
        self.console.configure(state="disabled")

    def save_log(self) -> None:
        p = filedialog.asksaveasfilename(
            title="Lưu nhật ký", defaultextension=".log",
            initialfile="otis-pc-gui-%s.log" % time.strftime("%Y%m%d-%H%M%S"),
            initialdir=os.path.join(util.ROOT, "Logs"))
        if not p:
            return
        try:
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, "w", encoding="utf-8") as f:
                f.write(self.console.get("1.0", "end"))
            messagebox.showinfo(APP_NAME, "Đã lưu:\n%s" % p)
        except OSError as e:
            messagebox.showerror(APP_NAME, "Không lưu được: %s" % e)

    # ------------------------------------------------------------- statusbar
    def _build_statusbar(self) -> None:
        bar = tk.Frame(self, bg=HEAD, height=34)
        bar.pack(fill="x", side="bottom")
        bar.pack_propagate(False)
        self.pb = ttk.Progressbar(bar, mode="indeterminate", length=140)
        self.pb.pack(side="left", padx=(14, 10), pady=8)
        self.lbl_status = tk.Label(bar, text="Sẵn sàng", bg=HEAD, fg=DIM,
                                   font=(self.f_family, 9))
        self.lbl_status.pack(side="left")
        tk.Label(bar, text="%s · android SDK platform-tools" % APP_VER, bg=HEAD, fg="#5c6577",
                 font=(self.f_family, 8)).pack(side="right", padx=14)

    def set_status(self, text: str) -> None:
        self.lbl_status.configure(text=text)

    # --------------------------------------------------------------- helpers
    def _adb_path(self, quiet: bool = False):
        try:
            return find_adb(util.ROOT)
        except AdbError as e:
            if not quiet:
                messagebox.showerror(APP_NAME, str(e))
            return None

    def _need_device(self) -> bool:
        if not self._adb_path(quiet=True):
            messagebox.showerror(
                APP_NAME,
                "Chưa có adb.exe.\n\nCopy adb.exe + AdbWinApi.dll + AdbWinUsbApi.dll "
                "vào thư mục bin\\ cạnh file chạy (hoặc cài Android platform-tools).")
            return False
        if not self.device.get("serial"):
            messagebox.showwarning(APP_NAME, "Chưa thấy thiết bị. Bật USB debugging rồi cắm cáp, "
                                             "bấm Làm mới ở tab Tổng quan.")
            return False
        return True

    # ---------------------------------------------------------------- device
    def refresh_device(self) -> None:
        if self._dev_busy:
            return
        self._dev_busy = True

        def work():
            info = {"ts": time.time()}
            try:
                adb_path = find_adb(util.ROOT)
            except AdbError as e:
                info["error"] = str(e)
                self.q.put(("device", info))
                return
            info["adb"] = adb_path
            adb = Adb(adb_path, log=lambda m: None)
            try:
                devs = adb.devices()
            except AdbError as e:
                info["error"] = str(e)
                self.q.put(("device", info))
                return
            info["devices"] = devs
            if not devs:
                info["error"] = "không có thiết bị"
                self.q.put(("device", info))
                return
            serial, state = devs[0]
            info.update(serial=serial, state=state, multi=len(devs) > 1)
            adb.serial = serial
            try:
                info["twrp"] = adb.is_twrp()
                if info["twrp"]:
                    info["twrp_ver"] = adb.getprop("ro.twrp.version")
                else:
                    info["model"] = "%s %s" % (adb.getprop("ro.product.brand"),
                                               adb.getprop("ro.product.model"))
                    info["android"] = "%s (API %s)" % (adb.getprop("ro.build.version.release"),
                                                       adb.getprop("ro.build.version.sdk"))
                    info["kernel"] = adb.shell("uname -r", timeout=20).strip()
                    info["ssaid"] = adb.shell("settings get secure android_id", timeout=20).strip()
                info["vbs"] = adb.getprop("ro.boot.verifiedbootstate")
                info["warranty"] = adb.getprop("ro.boot.warranty_bit")
            except AdbError as e:
                info["error"] = str(e)
            self.q.put(("device", info))

        def runner():
            try:
                work()
            finally:
                self._dev_busy = False

        threading.Thread(target=runner, daemon=True).start()

    def _apply_device(self, info: dict) -> None:
        self.device = info
        state = info.get("state")
        if info.get("error") and not state:
            self.pill.configure(text="  ●  Chưa kết nối  ", bg="#2a2f3d", fg=DIM)
            self.lbl_pill_detail.configure(text=info.get("error", "")[:60])
        elif state == "recovery" or info.get("twrp"):
            self.pill.configure(text="  ●  TWRP  ", bg="#3a2f16", fg=WARN)
            self.lbl_pill_detail.configure(text=info.get("twrp_ver", "") or "")
        elif state == "device":
            self.pill.configure(text="  ●  Đã kết nối  ", bg="#16311f", fg=OK)
            self.lbl_pill_detail.configure(text=info.get("model", ""))
        elif state == "unauthorized":
            self.pill.configure(text="  ●  Chưa cấp quyền  ", bg="#3a2f16", fg=WARN)
            self.lbl_pill_detail.configure(text="bấm Allow trên màn hình máy")
        else:
            self.pill.configure(text="  ●  %s  " % (state or "?"), bg="#2a2f3d", fg=DIM)
            self.lbl_pill_detail.configure(text="")

        d = self.dv
        d["adb"].configure(text=(os.path.basename(info.get("adb") or "") or "—"))
        d["serial"].configure(text=info.get("serial") or "—")
        st = {"device": "Android (usb debugging)", "recovery": "TWRP (recovery)",
              "unauthorized": "unauthorized", "offline": "offline"}.get(state or "", state or "—")
        d["state"].configure(text=st)
        d["model"].configure(text=info.get("model") or "—")
        d["android"].configure(text=info.get("android") or "—")
        d["kernel"].configure(text=info.get("kernel") or "—")
        d["ssaid"].configure(text=info.get("ssaid") or "—")
        vbs = info.get("vbs") or "—"
        d["vbs"].configure(text=vbs, fg=(OK if vbs == "green" else WARN if vbs != "—" else FG))
        wb = info.get("warranty") or "—"
        d["warranty"].configure(text=wb, fg=(FG if wb in ("0", "—") else WARN))
        d["twrp"].configure(text=(info.get("twrp_ver") or "no") if info.get("twrp") else "no")

        e = self.ev
        e["adbp"].configure(text=info.get("adb") or "chưa có")
        e["roms"].configure(text=self._rom_summary())
        if self.cat:
            e["cat"].configure(text="%d model · %d quốc gia" % (len(self.cat.models),
                                                               len(self.cat.countries)))
            e["strat"].configure(text=(self.cat.strategy or {}).get("label", "?"))
            total = sum(len(m.get("build_variants") or []) for m in self.cat.models
                        if m["id"] in self.cat.allowed_ids())
            e["var"].configure(text="%d build variant + profile random vô hạn" % total)
        else:
            e["cat"].configure(text="LỖI: thiếu data\\models.json")

    def _rom_summary(self) -> str:
        d = util.data_dir("rom")
        try:
            z = [f for f in os.listdir(d) if f.lower().endswith(".zip")]
        except OSError:
            return "thư mục data\\rom không có"
        return ("%d file: " % len(z)) + ", ".join(z[:2]) if z else "chưa có (copy ZIP vào data\\rom)"

    def reboot(self, mode: str) -> None:
        adb_path = self._adb_path()
        if not adb_path or not self._need_device():
            return
        if not messagebox.askyesno(APP_NAME, "Reboot máy sang %s?" % mode):
            return
        serial = self.device.get("serial")

        def work():
            adb = Adb(adb_path, serial=serial, log=lambda m: None)
            try:
                adb.reboot(mode)
                self.q.put(("log", "đã gửi lệnh reboot %s" % mode, "ok"))
            except AdbError as e:
                self.q.put(("log", "reboot lỗi: %s" % e, "err"))

        threading.Thread(target=work, daemon=True).start()
        self.after(6000, self.refresh_device)

    # ------------------------------------------------------------ task infra
    def run_task(self, name: str, fn, on_done=None) -> None:
        if self.busy:
            messagebox.showinfo(APP_NAME, "Đang chạy một tác vụ khác — đợi xong đã.")
            return
        self.busy = True
        self.set_status("Đang chạy: %s — không rút cáp" % name)
        self.pb.start(12)
        self._set_actions(False)
        self.q.put(("log", "──────── %s ────────" % name, "title"))

        def log(msg):
            self.q.put(("log", str(msg), ""))

        def work():
            rc = 1
            t0 = time.time()
            try:
                rc = fn(log) or 0
            except util.Abort as e:
                self.q.put(("log", "", ""))
                self.q.put(("log", "DỪNG: %s" % e, "err"))
                rc = 1
            except AdbError as e:
                self.q.put(("log", "LỖI ADB: %s" % e, "err"))
                rc = 1
            except Exception:
                self.q.put(("log", "LỖI KHÔNG MONG ĐỢI:\n" + traceback.format_exc(), "err"))
                rc = 1
            self.q.put(("done", name, rc, int(time.time() - t0), on_done))

        threading.Thread(target=work, daemon=True).start()

    def _set_actions(self, enabled: bool) -> None:
        for w in self.action_widgets:
            try:
                w.configure(state=("normal" if enabled else "disabled"))
            except tk.TclError:
                pass

    # ------------------------------------------------------------------ pump
    def _pump(self) -> None:
        try:
            while True:
                item = self.q.get_nowait()
                kind = item[0]
                if kind == "log":
                    self._append_console(item[1], item[2])
                elif kind == "device":
                    self._apply_device(item[1])
                elif kind == "sha":
                    self.var_sha.set(item[1])
                elif kind == "devs":
                    self._fill_devices(item[1], item[2])
                elif kind == "apps":
                    self._fill_apps(item[1], item[2])
                elif kind == "ask":
                    question, token = item[1]
                    ev, box = item[2], item[3]
                    try:
                        if token:
                            ans = simpledialog.askstring(
                                "Xác nhận",
                                "%s\n\nGõ đúng: %s" % (question, token), parent=self)
                            box["ok"] = (ans or "").strip() == token
                        else:
                            box["ok"] = messagebox.askyesno("Xác nhận", question, parent=self)
                    finally:
                        ev.set()
                elif kind == "done":
                    name, rc, secs, cb = item[1], item[2], item[3], item[4]
                    self.busy = False
                    self.pb.stop()
                    self._set_actions(True)
                    if rc == 0:
                        self.set_status("Xong: %s (0 OK, %ds)" % (name, secs))
                        self._append_console("✔ %s xong sau %ds — exit 0" % (name, secs), "ok")
                    else:
                        self.set_status("%s kết thúc với lỗi (rc=%s, %ds)" % (name, rc, secs))
                        self._append_console("✘ %s kết thúc rc=%s sau %ds" % (name, rc, secs), "err")
                    if cb:
                        try:
                            cb(rc)
                        except Exception:
                            pass
                    self.refresh_device()
        except queue.Empty:
            pass
        self._pump_after = self.after(120, self._pump)

    def _on_close(self) -> None:
        if self.busy:
            if not messagebox.askyesno(
                    APP_NAME,
                    "Đang chạy tác vụ. Thoát giữa lúc đang ghi ROM/profile có thể làm máy kẹt.\n"
                    "Vẫn thoát?"):
                return
        if self._pump_after:
            try:
                self.after_cancel(self._pump_after)
            except Exception:
                pass
        self.destroy()


# --------------------------------------------------------------------- main
def _confirm_hook_factory(app: App):
    def gui_confirm(question: str, token: str = None, assume_yes: bool = False) -> bool:
        """Thay util.confirm: core module hoi -> hien hop thoai tren main thread."""
        if assume_yes:
            return True
        ev = threading.Event()
        box = {"ok": False}
        app.q.put(("ask", (question, token), ev, box))
        ev.wait()
        return box["ok"]

    return gui_confirm


def _selftest(app: App) -> int:
    """Kiem tra wiring GUI khong can bam tay: tab, xem truoc, dry-run qua thread+log."""
    import time as _t

    out_lines: list[str] = []

    def emit(msg: str) -> None:
        out_lines.append(msg)
        try:
            if sys.stdout is not None:
                print(msg)
        except Exception:
            pass

    app.update()
    app.preview_profile()
    app.update()
    prev = app.txt_prev.get("1.0", "end").strip()
    emit("SELFTEST preview_lines=%d" % len(prev.splitlines()))
    emit("SELFTEST preview_head=%s" % " | ".join(prev.splitlines()[:3]))

    n = app.nb.index("end")
    for i in range(n):
        app.nb.select(i)
        app.update()
    emit("SELFTEST tabs=%d ok" % n)

    # tab Cai ROM: phan gop neo
    emit("SELFTEST merge days=%s hint=%s"
         % (app._merge_days(), "yes" if app.lbl_merge.cget("text") else "empty"))

    emit("SELFTEST merge mode=%s btn=%s"
         % (app._merge_mode(), app.bt_merge.cget("text")))

    # gop ROM that (neu co chi dinh) - chung minh payload nam trong goi
    rom_path = os.environ.get("OTIS_SELFTEST_ROM", "")
    if rom_path and os.path.isfile(rom_path):
        # kieu kernel: 1 zip gom ROM + kernel
        try:
            import zipfile as _zf2

            from . import rommerge as _rm2

            out_k = os.path.join(util.out_dir("selftest"), "full-kernel.zip")
            res_k = _rm2.merge_kernel(rom_path, out_k, days=4, log=lambda m: None,
                                      overwrite=True)
            with _zf2.ZipFile(out_k) as z:
                boot = z.read("boot.img")
            from . import kpatcher as _kp
            cur = _kp.read_params(boot)
            emit("SELFTEST merge-kernel ok size=%d sha=%s days=%s bootid=%s entries=%d"
                 % (res_k["size"], res_k["sha256"][:12], cur["days"], cur["boot_id"],
                    len(_zf2.ZipFile(out_k).namelist())))
        except Exception as e:
            emit("SELFTEST merge-kernel FAILED: %s" % e)
        try:
            import zipfile as _zf

            from . import rommerge as _rm
            out = os.path.join(util.out_dir("selftest"), "merged.zip")
            res = _rm.merge(rom_path, out, days=4, log=lambda m: None, overwrite=True)
            with _zf.ZipFile(out) as z:
                names = z.namelist()
            emit("SELFTEST merge ok size=%d sha=%s entries=%d payload=%s"
                 % (res["size"], res["sha256"][:12], len(names),
                    "otis/install.sh" in names and "otis/libtime_anchor.so" in names))
        except Exception as e:
            emit("SELFTEST merge FAILED: %s" % e)

    # bat moc thoi gian de kiem tra ca duong moi (khong cham may)
    app.var_anchor_on.set(True)
    app.var_anchor_days.set("7")
    app.update()
    ns = app._change_args(dry_run=True)
    emit("SELFTEST anchor_args days=%s hours=%s boot=%s"
         % (ns.anchor_days, ns.anchor_hours, ns.anchor_boot))
    app.run_task("dry-run", lambda log: changer.run(ns, log))
    t0 = _t.time()
    while app.busy and _t.time() - t0 < 120:
        app.update()
        _t.sleep(0.05)
    txt = app.console.get("1.0", "end")
    lines = [l for l in txt.splitlines() if l.strip()]
    emit("SELFTEST busy=%s console_lines=%d" % (app.busy, len(lines)))
    for l in lines[-10:]:
        emit("  | " + l)

    # tab Kernel: doc trang thai + va that (neu co anh chi dinh)
    kimg = os.environ.get("OTIS_SELFTEST_KIMG", "")
    if kimg and os.path.isfile(kimg):
        from . import kpatcher as _kp
        try:
            info = _kp.inspect_file(kimg)
            emit("SELFTEST kernel_in state=%s days=%s boot=%s size=%d"
                 % (info["state"], info["days"], info["boot_id"], info["size"]))
        except Exception as e:
            emit("SELFTEST kernel_in FAILED: %s" % e)
        app.nb.select(app.tab_kernel)
        app.var_kimg.set(kimg)
        app.var_kdays.set("4")
        app.var_kbootid.set("")
        app.update()
        app.do_kpatch(False)
        t1 = _t.time()
        while app.busy and _t.time() - t1 < 180:
            app.update()
            _t.sleep(0.05)
        emit("SELFTEST kernel_patch busy=%s result=%s"
             % (app.busy, (app.lbl_kresult.cget("text") or "").split("\n")[0]))
        tail = [l for l in app.console.get("1.0", "end").splitlines() if l.strip()][-8:]
        for l in tail:
            emit("  K| " + l)

    try:
        with open(os.path.join(util.ROOT, "selftest.txt"), "w", encoding="utf-8") as f:
            f.write("ROOT=%s\n" % util.ROOT)
            f.write("frozen=%s\n" % getattr(sys, "frozen", False))
            f.write("\n".join(out_lines) + "\n")
    except OSError as e:
        emit("SELFTEST cannot write file: %s" % e)

    app.destroy()
    return 0


def main() -> int:
    if sys.platform.startswith("win"):
        try:
            import ctypes

            ctypes.windll.shcore.SetProcessDpiAwareness(1)  # type: ignore[attr-defined]
        except Exception:
            pass
    app = App()
    util.confirm = _confirm_hook_factory(app)  # type: ignore[assignment]
    app.log("%s %s — sẵn sàng." % (APP_NAME, APP_VER), "title")
    app.log("thư mục tool: %s" % util.ROOT, "dim")
    try:
        adbp = find_adb(util.ROOT)
        app.log("adb: %s" % adbp, "dim")
    except AdbError as e:
        app.log("adb: CHƯA CÓ — %s" % e, "warn")
    if "--selftest" in sys.argv:
        return _selftest(app)
    app.mainloop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
