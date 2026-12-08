#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""TOOL 1 - Cai ROM ROM + ROM len Galaxy S9, chay tren PC.

Day la nua dau cua bo doi: PC lo phan flash, khong can cai app nao vao may.
Trinh tu bam theo dung khuon installer goc (da chay that):
  chon 1 may -> kiem tra TWRP -> (tuy chon) format data -> push zip ->
  kiem sha256 phia may -> twrp install -> doi chieu marker trong recovery.log ->
  reboot -> cho boot xong -> kiem lai API/ten may.
"""
from __future__ import annotations

import glob
import json
import os
import time
import zipfile
from typing import Optional

from . import util
from .adb import Adb, AdbError

DEFAULT_MARKERS = ()


def rom_markers() -> tuple:
    """Chuoi bao hoan tat do ROM in ra (doc tu data/rom_markers.json, da ma hoa)."""
    import base64
    try:
        with open(util.data_dir("rom_markers.json"), encoding="utf-8") as f:
            raw = json.load(f)
        out = []
        for item in raw.get("markers_b64") or raw.get("markers") or []:
            try:
                out.append(base64.b64decode(item.encode()).decode("utf-8"))
            except Exception:
                out.append(str(item))
        return tuple(out)
    except (OSError, ValueError):
        return DEFAULT_MARKERS


def _wait_twrp(adb: Adb, timeout: int, log) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            if adb.is_twrp():
                return True
            if adb.getprop("sys.boot_completed") == "1":
                # dang o Android, chua vao recovery
                pass
        except AdbError:
            pass
        time.sleep(2)
    return False


def _wait_android(adb: Adb, timeout: int, log) -> bool:
    deadline = time.time() + timeout
    seen = False
    while time.time() < deadline:
        try:
            if adb.getprop("sys.boot_completed") == "1":
                return True
            st = adb.state()
            if st == "device" and not seen:
                seen = True
                log("may da len adb, cho Android boot xong...")
        except AdbError:
            pass
        time.sleep(3)
    return False


def find_rom(explicit: Optional[str]) -> str:
    os.makedirs(util.data_dir("rom"), exist_ok=True)
    if explicit:
        if not os.path.isfile(explicit):
            raise util.Abort("Khong thay file ROM: %s" % explicit)
        return explicit
    cands = sorted(glob.glob(os.path.join(util.data_dir("rom"), "*.zip")))
    if not cands:
        raise util.Abort(
            "Chua co ROM. Dat file ZIP cua ROM (ROM + ROM) vao thu muc "
            "data\\rom\\ roi chay lai.")
    if len(cands) > 1:
        raise util.Abort("Co nhieu ZIP trong data\\rom -: %s" %
                         ", ".join(os.path.basename(c) for c in cands))
    return cands[0]


def is_merged_rom(rom: str) -> bool:
    """ROM da duoc gop tang neo (co otis/install.sh trong zip)?"""
    try:
        with zipfile.ZipFile(rom) as z:
            return "otis/install.sh" in z.namelist()
    except (OSError, zipfile.BadZipFile):
        return False


def expected_sha(rom: str, explicit: Optional[str]) -> Optional[str]:
    if explicit:
        return explicit.strip().lower()
    side = rom + ".sha256"
    if os.path.isfile(side):
        with open(side, "r", encoding="utf-8") as f:
            tok = f.read().strip().split()
            if tok:
                return tok[0].lower()
    return None


def do_factory(args, log) -> int:
    """Factory reset: xoa sach /data trong TWRP (giu lai he thong).

    Dung khi WIPE / go app khong sach. Sau khi xong co the cai lai APK tu folder
    (--install-dir) de may co app dung tiep.
    """
    adb = Adb(args.adb_path, serial=args.serial, log=log)
    serial = adb.pick_one()
    log("may: %s" % serial)
    if not adb.is_twrp():
        log("reboot vao TWRP...")
        adb.reboot("recovery")
        time.sleep(5)
    if not _wait_twrp(adb, getattr(args, "recovery_timeout", 300), log):
        raise util.Abort("Khong vao duoc TWRP -: khong factory duoc.")
    log("TWRP: %s" % adb.getprop("ro.twrp.version"))
    if not util.confirm("Factory reset se XOA TOAN BO du lieu tren may "
                        "(app, anh, tai khoan). Tiep tuc?", token="FACTORY",
                        assume_yes=getattr(args, "yes", False)):
        raise util.Abort("Da huy.")

    ok = False
    for cmd in ("twrp format data", "twrp wipe data"):
        rc, out, err = adb.shell_rc(cmd, timeout=1800)
        log("  %-18s rc=%s %s" % (cmd, rc, (out + err).strip().splitlines()[-1:] or ""))
        if rc == 0:
            ok = True
            break
    if not ok:
        # du phong: format truc tiep partition userdata
        rc, out, err = adb.shell_rc(
            "make_ext4fs /dev/block/bootdevice/by-name/userdata 2>&1 || "
            "mke2fs -t ext4 /dev/block/bootdevice/by-name/userdata 2>&1", timeout=1800)
        log("  format truc tiep: rc=%s %s" % (rc, (out + err).strip()[:120]))
        if rc != 0:
            raise util.Abort("Factory that bai: ca twrp format va make_ext4fs deu loi.")

    for cmd in ("twrp wipe cache", "twrp wipe dalvik"):
        rc, out, err = adb.shell_rc(cmd, timeout=600)
        log("  %-18s rc=%s" % (cmd, rc))

    log("factory xong -: reboot")
    if not getattr(args, "no_reboot", False):
        adb.root_sh("reboot system", timeout=60)
        if not _wait_android(adb, getattr(args, "boot_timeout", 900), log):
            log("CANH BAO: may chua boot xong sau thoi gian cho.")

        folder = getattr(args, "install_dir", "") or ""
        if folder and os.path.isdir(folder):
            from . import apps as apps_mod
            log("")
            log("=== CAI APK SAU FACTORY: %s ===" % folder)
            try:
                res = apps_mod.install_from_dir(
                    adb, folder, log, boot_timeout=getattr(args, "boot_timeout", 900))
                log("  ket qua: %d/%d bo cai duoc"
                    % (len([r for r in res if r.get("ok")]), len(res)))
            except util.Abort as e:
                log("  CANH BAO: %s" % e)
    return 0


def run(args, log) -> int:
    adb = Adb(args.adb_path, serial=args.serial, log=log)
    rom = find_rom(args.rom)
    size = os.path.getsize(rom)
    log("ROM: %s (%s)" % (os.path.basename(rom), util.human_size(size)))

    want = expected_sha(rom, args.sha)
    if want:
        log("dang tinh sha256 cua ROM...")
        got = util.sha256_file(rom)
        if got != want:
            raise util.Abort("SHA256 ROM khong khop.\n  mong doi %s\n  thuc te  %s\n"
                             "File bi loi/hong -: tai lai." % (want, got))
        log("sha256 khop.")
    else:
        log("khong co file .sha256 di kem -: se kiem sha256 sau khi push len may.")

    serial = adb.pick_one()
    log("may: %s (state=%s)" % (serial, adb.state()))

    if adb.state() == "device" and not adb.is_twrp():
        b = adb.getprop("ro.product.device")
        log("dang o Android (ro.product.device=%s -: co the da doi profile, khong sao) "
            "-: reboot vao recovery" % b)
        adb.reboot("recovery")
        time.sleep(5)

    if not _wait_twrp(adb, args.recovery_timeout, log):
        raise util.Abort(
            "Khong vao duoc TWRP sau %ss.\n"
            "  - Neu may chua co TWRP: phai flash TWRP bang Odin MOT LAN (PC khong lam thay duoc\n"
            "    buoc nay vi S9 vao Download mode can Odin/Windows driver). Sau do chay lai tool.\n"
            "  - Neu may dang o Android ma khong reboot duoc: bat USB debugging, thu lai."
            % args.recovery_timeout)

    twrp_ver = adb.getprop("ro.twrp.version")
    log("TWRP: %s" % twrp_ver)
    rc, out, _ = adb.shell_rc("command -v twrp && command -v unzip && command -v sha256sum", timeout=30)
    if rc != 0:
        raise util.Abort("TWRP thieu lenh (twrp/unzip/sha256sum). Cap nhat TWRP roi thu lai.")

    dev = adb.getprop("ro.product.device") or adb.getprop("ro.build.product")
    if dev not in ("starlte", "starltexx"):
        raise util.Abort("May khong phai S9 Exynos (ro.product.device=%s). Tool chi ho tro starlte." % dev)

    merged = is_merged_rom(rom)
    if merged:
        log("ROM gop: co tang neo thoi gian (otis/install.sh)")
        rc, out, _ = adb.shell_rc("test -x /sbin/sh && echo YES || echo NO", timeout=30)
        if "YES" not in out:
            raise util.Abort(
                "TWRP nay khong co /sbin/sh -: khong chay duoc buoc cai tang neo trong ROM gop.\n"
                "  Cap nhat TWRP ban moi (twrp.me) roi chay lai. Khong nen flash tiep: "
                "ROM se cai nhung thieu tang neo.")

    # ------------------------------------------------------------- format
    if args.format:
        log("CANH BAO: format data se xoa toan bo /data (app, anh, tai khoan).")
        if not util.confirm("Format data va cai ROM sach?", token="FORMAT-DATA", assume_yes=args.yes):
            raise util.Abort("Da huy. Khong ghi gi vao may.")
        boot_id = adb.shell("cat /proc/sys/kernel/random/boot_id", timeout=20).strip()
        log("dang format data...")
        rc, out = adb.exec_out(["twrp", "format", "data"], timeout=600)
        log(out.strip()[-300:])
        if rc != 0:
            raise util.Abort("Format data that bai (rc=%s). Xem man hinh TWRP." % rc)
        adb.exec_out(["twrp", "wipe", "cache"], timeout=300)
        adb.reboot("recovery")
        time.sleep(8)
        if not _wait_twrp(adb, args.recovery_timeout, log):
            raise util.Abort("Sau format khong vao lai duoc TWRP.")
        new_id = adb.shell("cat /proc/sys/kernel/random/boot_id", timeout=20).strip()
        if boot_id and new_id == boot_id:
            log("canh bao: boot_id khong doi, recovery co the chua restart")
    else:
        if not util.confirm("Cai ROM (khong format data)?", assume_yes=args.yes):
            raise util.Abort("Da huy.")

    # -------------------------------------------------------------- push
    remote_dir = "/sdcard/RomInstall"
    rc, out, _ = adb.shell_rc("mkdir -p %s && test -w %s" % (remote_dir, remote_dir), timeout=60)
    if rc != 0:
        raise util.Abort("Khong ghi duoc %s (bo nho trong bi ma hoa/chua mount?). "
                         "Vao TWRP mount /data hoac dung the nho." % remote_dir)
    free = adb.remote_free_kib(remote_dir)
    if free > 0 and free * 1024 < size * 1.25:
        raise util.Abort("May chi con %s trong, can ~%s. Don bot roi thu lai."
                         % (util.human_size(free * 1024), util.human_size(int(size * 1.25))))

    remote = remote_dir + "/Pchanger.zip"
    log("dang push ROM len may...")
    adb.push(rom, remote, timeout=1800)
    local_hash = util.sha256_file(rom)
    remote_hash = adb.remote_sha256(remote)
    if remote_hash and remote_hash != local_hash:
        raise util.Abort("SHA256 tren may khong khop (push loi). Thu lai.")
    log("push xong, sha256 phia may khop.")

    # ------------------------------------------------------------ install
    log("bat dau cai ROM (co the 5-15 phut, dung rut cap)...")
    t0 = time.time()
    rc, out = adb.exec_out(["twrp", "install", remote], timeout=args.install_timeout)
    log("twrp install rc=%s sau %ds" % (rc, int(time.time() - t0)))
    for line in out.strip().splitlines()[-12:]:
        log("  | " + line.strip())

    rc2, logtext, _ = adb.shell_rc("cat /tmp/recovery.log", timeout=90)
    marker_ok = any(m in logtext for m in rom_markers())
    # luu recovery.log de doi chieu sau
    try:
        dst = os.path.join(util.ROOT, "Logs", "recovery-%s.log" % time.strftime("%Y%m%d-%H%M%S"))
        with open(dst, "w", encoding="utf-8") as f:
            f.write(logtext)
        log("da luu recovery.log")
    except OSError:
        pass

    if not marker_ok:
        raise util.Abort(
            "Khong thay marker hoan tat cua ROM trong recovery.log.\n"
            "May dang o TWRP -: dung rut cap. Xem man hinh TWRP hoac file Logs\\recovery-*.log.\n"
            "(rc=%s; 12 dong cuoi cua twrp install da in o tren)" % rc)
    log("marker hoan tat cua ROM da xac nhan.")

    # -------------------------------------------------------------- reboot
    log("reboot vao Android...")
    adb.exec_out(["twrp", "reboot"], timeout=60)
    if not _wait_android(adb, args.boot_timeout, log):
        log("CANH BAO: Android chua bao boot_completed sau %ss. May co the dang rebuild ART "
            "(lan dau co the 5-10 phut). Kiem tra bang mat tren may." % args.boot_timeout)
        return 2

    sdk = adb.getprop("ro.build.version.sdk")
    model = adb.getprop("ro.product.model")
    brand = adb.getprop("ro.product.brand")
    log("da vao Android: %s %s (API %s)" % (brand, model, sdk))

    if merged:
        log("")
        log("=== KIEM TRA TANG NEO SAU KHI FLASH ===")
        conf = ""
        for p in ("/system/etc/otis_anchor.conf",
                  "/system_root/system/etc/otis_anchor.conf"):
            try:
                out = adb.shell("cat %s 2>/dev/null" % p, timeout=30)
            except AdbError:
                out = ""
            if out.strip():
                conf = out.strip()
                break
        if conf:
            lines = [x.strip() for x in conf.splitlines() if x.strip()]
            epoch = lines[0] if lines else "?"
            try:
                days_alive = (time.time() - int(epoch)) / 86400.0
            except ValueError:
                days_alive = -1
            log("moc neo    : %s" % " / ".join(lines))
            if days_alive >= 0:
                log("may bao da chay: %.1f ngay" % days_alive)
        else:
            log("CANH BAO: khong thay /system/etc/otis_anchor.conf - tang neo chua cai duoc.")
            log("  Nguyen nhan thuong gap: TWRP khong mount duoc /system luc cai, hoac ROM")
            log("  la erofs (chi doc). ROM van boot binh thuong, chi thieu moc neo.")
        try:
            up = adb.shell("cat /proc/uptime 2>/dev/null", timeout=20).strip()
            if up:
                log("uptime thuc: %s (phai cung cap voi moc tren)" % up.split()[0])
        except AdbError:
            pass
    if sdk != "32":
        log("CANH BAO: API=%s, ROM nay can API 32. Tool 2 se tu choi chay." % sdk)
        return 3

    log("")
    log("XONG TOOL 1. Buoc tiep: chay 2-DOI-MAY.bat de tao profile moi.")
    return 0
