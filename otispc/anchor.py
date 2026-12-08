#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Moc neo thoi gian (time anchor).

Sau khi doi profile, may vua reboot nen dong ho he thong chi vai phut, trong khi
ho so khai "may da dung N ngay". Module nay dat mot moc neo va kiem tra may tra
ve dung moc do o 2 tang:

  Tang libc  : libtime_anchor.so chan clock_gettime -> SystemClock.* tra ve
               dung tuoi khai bao (khong doi CLOCK_REALTIME).
  Tang file  : time_anchor.sh bind-mount /proc/uptime, /proc/stat (btime),
               /proc/sys/kernel/random/boot_id theo cung mot moc.

Khong co moc / moc sai -> ca hai tang im lang, may giu nguyen gia tri that.
"""
from __future__ import annotations

import os
import time
import uuid
from typing import Dict, List, Optional, Tuple

from . import util
from .adb import Adb, AdbError

ANCHOR = "/data/local/tmp/.otispc_anchor"
STATUS = "/data/local/tmp/.otispc_anchor_status"
LIB = "/data/local/tmp/libtime_anchor.so"
PROBE = "/data/local/tmp/anchor_probe"
SCRIPT = "/data/local/tmp/otispc_time_anchor.sh"

MAX_DAYS = 400


class AnchorError(util.Abort):
    pass


# ------------------------------------------------------------------ build
def make_anchor(days: int = 0, hours: int = 0, minutes: int = 0,
                seed: Optional[int] = None) -> Tuple[int, str]:
    """Tra ve (epoch boot gia dinh, boot_id)."""
    secs = int(days) * 86400 + int(hours) * 3600 + int(minutes) * 60
    if secs <= 0:
        raise AnchorError("So ngay/gio phai > 0.")
    if secs > MAX_DAYS * 86400:
        raise AnchorError("Toi da %d ngay." % MAX_DAYS)

    # boot_id: 32 hex, dinh dang giong kernel sinh ra
    if seed is not None:
        import random
        r = random.Random(seed)
        boot_id = "%08x-%04x-%04x-%04x-%012x" % (
            r.getrandbits(32), r.getrandbits(16), r.getrandbits(16),
            r.getrandbits(16), r.getrandbits(48))
    else:
        boot_id = str(uuid.uuid4())

    epoch = int(time.time()) - secs
    return epoch, boot_id


# ------------------------------------------------------------- push / read
def push_anchor(adb: Adb, epoch: int, boot_id: str) -> None:
    """Ghi file moc xuong may + doc lai de chac chan ghi dung."""
    tmp = util.out_dir("anchor") + "/.otispc_anchor"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        f.write("%d\n%s\n" % (epoch, boot_id))
    adb.shell("mkdir -p /data/local/tmp", timeout=30)
    adb.push(tmp, ANCHOR, timeout=60)
    adb.shell("chmod 0644 %s" % ANCHOR, timeout=30)
    back = adb.shell("cat %s" % ANCHOR, timeout=30).strip().splitlines()
    if not back or back[0].strip() != str(epoch):
        raise AnchorError("Ghi moc xuong may that bai (doc lai khong khop).")


ROM_CONF_CANDIDATES = ("/system_root/system/etc/otis_anchor.conf",
                       "/system/etc/otis_anchor.conf")


def rom_conf_path(adb: Adb) -> Optional[str]:
    """Duong dan file moc trong ROM (neu da flash OTIS-ROM-ANCHOR)."""
    for p in ROM_CONF_CANDIDATES:
        try:
            out = adb.shell("test -f %s && echo YES || echo NO" % p, timeout=20)
        except AdbError:
            continue
        if "YES" in out:
            return p
    return None


def read_anchor(adb: Adb) -> Tuple[Optional[int], str]:
    try:
        out = adb.shell("cat %s" % ANCHOR, timeout=30)
    except AdbError:
        return None, ""
    lines = [l.strip() for l in out.strip().splitlines() if l.strip()]
    if not lines:
        return None, ""
    try:
        epoch = int(lines[0])
    except ValueError:
        return None, ""
    return epoch, (lines[1] if len(lines) > 1 else "")


def assets_available() -> bool:
    return all(os.path.isfile(util.res_path("native", n))
               for n in ("libtime_anchor.so", "anchor_probe"))


def push_native(adb: Adb) -> List[Tuple[str, bool, str]]:
    """Day thu vien hook + probe + script xuong /data/local/tmp."""
    rows: List[Tuple[str, bool, str]] = []
    pairs = [
        (util.res_path("native", "libtime_anchor.so"), LIB, "0644"),
        (util.res_path("native", "anchor_probe"), PROBE, "0755"),
        (util.script_path("time_anchor.sh"), SCRIPT, "0755"),
    ]
    for local, remote, mode in pairs:
        name = os.path.basename(local)
        if not os.path.isfile(local):
            rows.append((name, False, "thieu file trong goi"))
            continue
        try:
            adb.push(local, remote, timeout=180)
            adb.shell("chmod %s %s" % (mode, remote), timeout=30)
            rows.append((name, True, remote))
        except (AdbError, OSError) as e:
            rows.append((name, False, str(e)[:60]))
    return rows


def is_root(adb: Adb) -> bool:
    try:
        return "uid=0" in adb.shell("id", timeout=20)
    except AdbError:
        return False


# ------------------------------------------------------------------ layers
def apply_proc_layer(adb: Adb) -> Tuple[bool, str]:
    """Bind-mount /proc theo moc neo. Can root."""
    try:
        out = adb.shell("sh %s apply" % SCRIPT, timeout=90)
    except AdbError as e:
        return False, str(e)[:120]
    ok = "DA AP" in out
    return ok, out.strip()[-300:]


def install_boot(adb: Adb) -> Tuple[bool, str]:
    """Cho lop /proc tu chay lai moi lan boot."""
    try:
        out = adb.shell("sh %s install" % SCRIPT, timeout=90)
    except AdbError as e:
        return False, str(e)[:120]
    return ("da cai" in out), out.strip()[-200:]


def remove_proc_layer(adb: Adb) -> Tuple[bool, str]:
    try:
        out = adb.shell("sh %s remove" % SCRIPT, timeout=90)
    except AdbError as e:
        return False, str(e)[:120]
    return ("DA GO" in out), out.strip()[-200:]


# ------------------------------------------------------------------ verify
def probe(adb: Adb) -> Tuple[bool, str]:
    """Chay probe tren may: no tu cai hook trong tien trinh cua no roi in ra
    uptime theo neo. Day la bang chung hook chay duoc tren libc cua may."""
    try:
        adb.shell("chmod 0755 %s" % PROBE, timeout=30)
        out = adb.shell(PROBE, timeout=60).strip()
    except AdbError as e:
        return False, str(e)[:160]
    if "ANCHOR_OK" not in out:
        return False, out[-200:] or "probe khong in ket qua"
    return True, out.splitlines()[-1]


def status(adb: Adb) -> Dict[str, str]:
    """Doc trang thai 3 tang: file moc, /proc, trang thai thu vien hook."""
    d: Dict[str, str] = {}
    try:
        d["uptime"] = adb.shell("cat /proc/uptime 2>/dev/null", timeout=30).strip()
        d["btime"] = adb.shell("awk '/^btime/{print $2}' /proc/stat 2>/dev/null",
                               timeout=30).strip()
        d["boot_id"] = adb.shell("cat /proc/sys/kernel/random/boot_id 2>/dev/null",
                                 timeout=30).strip()
        d["lib"] = adb.shell("cat %s 2>/dev/null" % STATUS, timeout=30).strip()
    except AdbError:
        pass
    return d


def lib_loaded(adb: Adb) -> bool:
    """Thu vien co nam trong tien trinh zygote khong (da nap truoc khi fork)."""
    try:
        out = adb.shell("cat /proc/$(pidof zygote64 2>/dev/null || pidof zygote)/maps "
                        "2>/dev/null | grep -c libtime_anchor", timeout=30)
        return out.strip().isdigit() and int(out.strip()) > 0
    except AdbError:
        return False


def clear(adb: Adb) -> None:
    remove_proc_layer(adb)
    for p in (ANCHOR, STATUS):
        try:
            adb.shell("rm -f %s" % p, timeout=30)
        except AdbError:
            pass
