#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Lop boc ADB: goi lenh, push/pull, cho trang thai thiet bi.

Khong phu thuoc thu vien ngoai. Chay duoc tren Windows/cmd va Linux.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import time
from typing import Callable, List, Optional, Tuple

RC_TOKEN = "__OTISPC_RC="


def sh_quote(s: str) -> str:
    """Boc 1 chuoi thanh tham so an toan cho /system/bin/sh."""
    return "'" + str(s).replace("'", "'\\''") + "'"


class AdbError(RuntimeError):
    pass


def find_adb(root: str) -> str:
    """Tim adb.exe: uu tien ban dong goi trong bo tool, roi den PATH.

    Ban .exe onefile: adb + 2 DLL nam trong _MEIPASS (thu muc tam), khong nam
    canh file chay -> phai tim ca o do.
    """
    bases = []
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        bases.append(meipass)
    bases.append(root)
    for base in bases:
        for rel in ("bin/adb.exe", "bin/adb", "data/adb/adb.exe", "data/adb/adb",
                    "adb.exe", "adb"):
            p = os.path.join(base, rel)
            if os.path.isfile(p):
                return p
    for name in ("adb", "adb.exe"):
        p = shutil.which(name)
        if p:
            return p
    raise AdbError(
        "Khong thay adb. Copy adb.exe (kem AdbWinApi.dll, AdbWinUsbApi.dll) "
        "vao thu muc bin\\ cua bo tool, hoac cai Android platform-tools."
    )


def _quote(cmd: List[str]) -> List[str]:
    return cmd


class Adb:
    """Goi adb voi mot serial co dinh."""

    def __init__(self, adb_path: str, serial: Optional[str] = None,
                 log: Optional[Callable[[str], None]] = None):
        self.adb = adb_path
        self.serial = serial
        self.log = log or (lambda _m: None)

    # ---------------------------------------------------------------- core
    def base(self, serial: Optional[str] = None) -> List[str]:
        cmd = [self.adb]
        s = serial or self.serial
        if s:
            cmd += ["-s", s]
        return cmd

    def raw(self, args: List[str], timeout: int = 60,
            serial: Optional[str] = None,
            check: bool = False) -> Tuple[int, str, str]:
        cmd = self.base(serial) + list(args)
        self.log("adb " + " ".join(args))
        try:
            proc = subprocess.run(cmd, capture_output=True, timeout=timeout)
        except subprocess.TimeoutExpired:
            raise AdbError("adb qua thoi gian cho (%ss): %s" % (timeout, " ".join(args)))
        out = proc.stdout.decode("utf-8", "replace")
        err = proc.stderr.decode("utf-8", "replace")
        if check and proc.returncode != 0:
            raise AdbError("adb loi (%s): %s%s" % (proc.returncode, out.strip(), err.strip()))
        return proc.returncode, out, err

    # --------------------------------------------------------------- shell
    def shell(self, cmd: str, timeout: int = 60, serial: Optional[str] = None) -> str:
        rc, out, err = self.raw(["shell", cmd], timeout=timeout, serial=serial)
        if rc != 0 and not out:
            raise AdbError("adb shell loi (%s): %s" % (rc, err.strip()))
        return out

    def shell_rc(self, cmd: str, timeout: int = 60,
                 serial: Optional[str] = None) -> Tuple[int, str, str]:
        """Chay shell va lay ca exit code cua lenh tren may."""
        wrapped = "%s; echo %s$?" % (cmd, RC_TOKEN)
        rc, out, err = self.raw(["shell", wrapped], timeout=timeout, serial=serial)
        m = re.search(re.escape(RC_TOKEN) + r"(\d+)", out)
        if m:
            code = int(m.group(1))
            out = out[:m.start()] + out[m.end():]
        else:
            code = rc
        return code, out.strip(), err.strip()

    def exec_out(self, argv: List[str], timeout: int = 1200,
                 serial: Optional[str] = None) -> Tuple[int, str]:
        """Chay mot chuong trinh TWRP (twrp install / twrp format ...)."""
        text = " ".join(argv)
        rc, out, err = self.shell_rc(text, timeout=timeout, serial=serial)
        return rc, (out + ("\n" + err if err else "")).strip()

    # -------------------------------------------------------------- device
    def devices(self) -> List[Tuple[str, str]]:
        rc, out, _ = self.raw(["devices"], timeout=20)
        res: List[Tuple[str, str]] = []
        for line in out.splitlines():
            line = line.strip()
            if not line or line.lower().startswith("list of devices"):
                continue
            if line.startswith("*"):
                continue
            parts = line.split()
            if len(parts) >= 2:
                res.append((parts[0], parts[1]))
        return res

    def state(self) -> str:
        for serial, st in self.devices():
            if self.serial is None or serial == self.serial:
                return st
        return "none"

    def wait_state(self, want, timeout: float = 300, poll: float = 2.0) -> str:
        want_set = {want} if isinstance(want, str) else set(want)
        deadline = time.time() + timeout
        last = "none"
        while time.time() < deadline:
            st = self.state()
            if st != last:
                self.log("trang thai: %s" % st)
                last = st
            if st in want_set:
                return st
            time.sleep(poll)
        raise AdbError("Khong vao duoc trang thai %s sau %ss (dang: %s)"
                       % ("/".join(sorted(want_set)), int(timeout), last))

    def ready_serials(self) -> List[str]:
        """Tat ca may dang san sang (device/recovery) - dung cho che do nhieu may."""
        return [s for s, st in self.devices() if st in ("device", "recovery")]

    def pick_one(self) -> str:
        devs = self.devices()
        ok = [(s, st) for s, st in devs if st in ("device", "recovery")]
        if self.serial:
            # da chi dinh may (--serial / che do nhieu may) -: dung dung may do
            for s, st in ok:
                if s == self.serial:
                    return s
            raise AdbError("Khong thay may %s (dang co: %s)"
                           % (self.serial, ", ".join(s for s, _ in ok) or "trong"))
        if not ok:
            raise AdbError("Khong thay may nao san sang (adb devices: %s). "
                           "Bat USB debugging / vao TWRP roi cam lai cap." % (devs or "trong"))
        if len(ok) > 1:
            raise AdbError("Dang cam nhieu may (%s). Chi cam MOT may S9." %
                           ", ".join(s for s, _ in ok))
        self.serial = ok[0][0]
        return ok[0][0]

    # ----------------------------------------------------------- quyen root
    def has_root(self) -> bool:
        """May co root that khong (Android: su -c id -u == 0). TWRP = luon root."""
        try:
            if self.is_twrp():
                return True
        except AdbError:
            pass
        try:
            rc, out, _ = self.shell_rc("su -c 'id -u'", timeout=25)
            if rc == 0 and out.strip().splitlines()[-1:][0].strip() == "0":
                return True
        except (AdbError, IndexError):
            pass
        try:
            rc, out, _ = self.shell_rc("id -u", timeout=15)
            if rc == 0 and out.strip() == "0":
                return True
        except AdbError:
            pass
        return False

    def root_sh(self, cmd: str, timeout: int = 600) -> Tuple[int, str, str]:
        """Chay lenh voi quyen root: TWRP chay truc tiep, Android di qua su."""
        if self.is_twrp():
            return self.shell_rc(cmd, timeout=timeout)
        return self.shell_rc("su -c %s" % sh_quote(cmd), timeout=timeout)

    def getprop(self, key: str) -> str:
        try:
            return self.shell("getprop %s" % key, timeout=20).strip()
        except AdbError:
            return ""

    def is_twrp(self) -> bool:
        return bool(self.getprop("ro.twrp.version"))

    def reboot(self, mode: str = "recovery") -> None:
        try:
            self.raw(["reboot", mode], timeout=30)
        except AdbError:
            pass

    # ---------------------------------------------------------------- file
    def push(self, local: str, remote: str, timeout: int = 600) -> None:
        rc, out, err = self.raw(["push", local, remote], timeout=timeout)
        if rc != 0:
            raise AdbError("push that bai: %s -> %s (%s)" % (local, remote, (out + err).strip()))

    def pull(self, remote: str, local: str, timeout: int = 600) -> bool:
        rc, out, err = self.raw(["pull", remote, local], timeout=timeout)
        return rc == 0

    def remote_sha256(self, path: str) -> str:
        try:
            out = self.shell("sha256sum %s" % path, timeout=90)
        except AdbError:
            return ""
        parts = out.split()
        return parts[0] if parts else ""

    def remote_free_kib(self, path: str) -> int:
        try:
            out = self.shell("df -Pk %s" % path, timeout=30)
        except AdbError:
            return -1
        lines = [l for l in out.strip().splitlines() if l.strip()]
        if len(lines) < 2:
            return -1
        parts = lines[-1].split()
        try:
            return int(parts[3])
        except (IndexError, ValueError):
            return -1
