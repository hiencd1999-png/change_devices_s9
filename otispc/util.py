#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Tien ich dung chung: duong dan, log, xac nhan, chay buoc co bao loi."""
from __future__ import annotations

import hashlib
import os
import sys
import time
from typing import Callable, List, Optional

def _root_dir() -> str:
    """Thu muc goc cua tool.

    Khi dong goi bang PyInstaller (ban .exe), __file__ nam trong thu muc tam
    _MEIxxxx va bi xoa sau khi thoat -> phai lay thu muc chua .exe de data/,
    scripts/, Logs/, out/ nam canh file chay duoc va ghi duoc.
    """
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


ROOT = _root_dir()


def res_path(*parts: str) -> str:
    """Duong dan toi file di kem tool (payload, script, native...).

    Ban .exe dong goi kieu onefile: file nhung nam trong _MEIPASS (thu muc tam),
    khong nam canh .exe -> phai tim o ca 2 noi, uu tien noi co that.
    """
    cands = []
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        cands.append(os.path.join(meipass, *parts))
    cands.append(os.path.join(ROOT, *parts))
    for c in cands:
        if os.path.exists(c):
            return c
    return cands[-1]


def data_dir(*parts: str) -> str:
    """Thu muc data.

    File di kem (models.json, carriers.json, rom_markers.json) nam trong
    _MEIPASS khi chay ban .exe onefile -> phai doc o do.
    Rieng data\\rom la cho nguoi dung tha ROM vao -> luon nam canh file chay
    de con ghi/copy duoc.
    """
    if parts and parts[0] == "rom":
        d = os.path.join(ROOT, "data", "rom")
        try:
            os.makedirs(d, exist_ok=True)
        except OSError:
            pass
        return os.path.join(d, *parts[1:])
    p = res_path("data", *parts)
    if os.path.exists(p):
        return p
    return os.path.join(ROOT, "data", *parts)


def script_path(name: str) -> str:
    return res_path("scripts", name)


def out_dir(*parts: str) -> str:
    d = os.path.join(ROOT, "out", *parts)
    os.makedirs(d, exist_ok=True)
    return d


def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


class Log:
    def __init__(self, name: str):
        logs = os.path.join(ROOT, "Logs")
        os.makedirs(logs, exist_ok=True)
        self.path = os.path.join(logs, "%s-%s.log" % (time.strftime("%Y%m%d-%H%M%S"), name))
        self._fh = open(self.path, "w", encoding="utf-8")

    def __call__(self, msg: str) -> None:
        line = "[%s] %s" % (time.strftime("%H:%M:%S"), msg)
        print(line)
        self._fh.write(line + "\n")
        self._fh.flush()

    def close(self) -> None:
        try:
            self._fh.close()
        except Exception:
            pass


class Abort(RuntimeError):
    """Loi nghiep vu: dung va in huong dan."""


def confirm(question: str, token: Optional[str] = None, assume_yes: bool = False) -> bool:
    """Neu co token: bat go dung token. Neu khong: chi can y/yes."""
    if assume_yes:
        return True
    try:
        if token:
            print()
            print(question)
            ans = input("Go dung '%s' de tiep tuc (Enter de huy): " % token).strip()
            return ans == token
        ans = input("%s [y/N]: " % question).strip().lower()
        return ans in ("y", "yes", "c", "co", "có")
    except (EOFError, KeyboardInterrupt):
        print()
        return False


def human_size(n: int) -> str:
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if abs(n) < 1024:
            return "%.1f %s" % (n, unit)
        n /= 1024.0
    return "%.1f PB" % n


def parse_markers(text: str, prefix: str) -> List[str]:
    out = []
    for line in text.replace("\r", "\n").split("\n"):
        line = line.strip()
        if line.startswith(prefix):
            out.append(line[len(prefix):])
    return out
