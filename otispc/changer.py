#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""TOOL 2 - Doi profile (device) tren may da cai ROM, chay tren PC.

Khong cai app nao vao may: PC sinh profile, push sang, goi script chay trong
TWRP de mount SYSTEM va ghi. Sau do reboot va PC doc lai de doi chieu.

Cac che do:
  change   : sinh profile moi va ap len may
  verify   : chi doc lai va doi chieu (khong ghi gi)
  dry-run  : sinh profile + in ke hoach, khong cham vao may
"""
from __future__ import annotations

import os
import time
from typing import Dict, List, Optional, Tuple

from . import anchor as anchor_mod
from . import apps as apps_mod
from . import util
from .adb import Adb, AdbError
from .profile import Catalog, Profile, build_profile, write_bundle

SYSROOT = "/system_root"

# Goi cua Google phai clear de reset GAID / GSF ID. SSAID nam o tang he thong,
# xoa file trong TWRP (apply_profile.sh lo), Android sinh lai khi boot.
GMS_PACKAGES = ("com.google.android.gms", "com.google.android.gsf",
                "com.android.vending")

SOC_LOCK_DEFAULT = "exynos9810"

# Gia tri doc truc tiep tu may truoc khi sinh profile (uname -r cua ROM dang
# chay). uname() khong ghi de duoc bang file nen chuoi kernel phai lay tu day,
# khong duoc bia theo catalog khi da co may trong tay.
LIVE: Dict[str, str] = {}

# Field do bootloader / RIL cap, ghi vao build.prop KHONG co tac dung.
# Phai bao ro de nguoi dung khong tuong "da doi 39 truong".
NOT_FILE_CONTROLLED = {
    "ro.bootloader": "bootloader (BL) cap - chi doi bang cach flash BL khac",
    "ro.boot.baseband": "modem (CP) cap - chi doi bang cach flash CP khac",
    "gsm.version.baseband": "RIL/CP cap - khong doc tu build.prop",
    "ro.serialno": "bootloader cap tu eFuse/param - ghi file khong an",
    "ro.boot.serialno": "bootloader cap - ghi file khong an",
    "ro.boot.verifiedbootstate": "AVB - khong sua duoc tren may da mo khoa",
    "ro.boot.warranty_bit": "Knox eFuse - vinh vien 1 sau khi mo bootloader",
}


# --------------------------------------------------------------------- plan
def _soc_models(cat: Catalog, soc: str) -> List[str]:
    return [m["id"] for m in cat.models if m["soc"] == soc]


def soc_gate(prof: Profile, args, cat: Catalog, log) -> None:
    """Chan model co SoC khac phan cung that.

    ROM chi chay tren S9 Exynos 9810. Native syscall, /proc/cpuinfo va
    attestation doc phan cung that, nen khai mot model SoC khac chi tao ra
    mau thuan giua tang Java va tang native -: khong nhat quan voi phan cung.
    """
    lock = (getattr(args, "soc_lock", SOC_LOCK_DEFAULT) or "none").lower()
    if lock == "none":
        log("  soc-lock: TAT (--soc-lock none) - chi dung khi chay tren may khac S9")
        return
    if prof.f["soc"] == lock and prof.model["id"] in cat.allowed_ids():
        return

    allowed = cat.allowed_ids()
    msg = ("Model '%s' khong nam trong danh sach duoc phep (%s).\n"
           "  Chon trong: %s\n"
           "  Ly do: chien luoc (A) chi khai dung loai may that dang chay - "
           "S9 (starlte) Exynos 9810 + custom ROM AOSP 12. Model co RAM/panel/SoC "
           "khac se mau thuan voi /proc/meminfo, /proc/cpuinfo va uname()."
           % (prof.model["id"], lock, ", ".join(allowed)))
    if getattr(args, "force_model", False):
        log("")
        log("CANH BAO: --force-model, bo qua khoa SoC. Profile nay se mau thuan voi "
            "phan cung that (%s)." % prof.f["soc"])
        return
    raise util.Abort("Khoa SoC: %s" % msg)


def make_plan(args, log=None) -> Tuple[Profile, Dict[str, str], str]:
    cat = Catalog(util.data_dir())
    opts = {"kernel": args.kernel, "extra_hardware": args.extra_hardware,
            "uptime_s": getattr(args, "uptime_s", 0),
            "kernel_release_real": LIVE.get("kernel_release", ""),
            "wm_size": LIVE.get("wm_size", ""),
            "wm_density": LIVE.get("wm_density", ""),
            # rang buoc kieu "Settings" cua OneChanger: brand / model / android / prefix so
            "brand": getattr(args, "brand", "") or "",
            "model_like": getattr(args, "model_like", "") or "",
            "os_major": int(getattr(args, "os_major", 0) or 0),
            "phone_prefix": getattr(args, "phone_prefix", "") or ""}
    prof = build_profile(cat, args.model, args.country, args.carrier, args.seed, opts)
    if log:
        soc_gate(prof, args, cat, log)
    # hau to ngau nhien de 2 lan chay trong cung 1 giay khong de len bundle/backup
    runid = time.strftime("%Y%m%d-%H%M%S") + "-" + os.urandom(2).hex()
    bundle = write_bundle(prof, util.out_dir("profile", runid))
    return prof, bundle, runid


# ------------------------------------------------------------- wait helpers
def _wait_twrp(adb: Adb, timeout: int, log) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            if adb.is_twrp():
                return True
        except AdbError:
            pass
        time.sleep(2)
    return False


def _wait_android(adb: Adb, timeout: int) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            if adb.getprop("sys.boot_completed") == "1":
                return True
        except AdbError:
            pass
        time.sleep(3)
    return False


# --------------------------------------------------------- SSAID / Google
def read_ssaid(adb: Adb) -> str:
    """ANDROID_ID (SSAID) hien tai. Chi doc duoc khi dang o Android."""
    try:
        v = adb.shell("settings get secure android_id", timeout=30).strip()
    except AdbError:
        return ""
    return "" if v in ("", "null", "unknown") else v


def read_wm(adb: Adb) -> Tuple[str, str]:
    """wm size / wm density that cua ROM - khong lay tu catalog."""
    w = h = dpi = ""
    try:
        out = adb.shell("wm size", timeout=30)
        m = out.strip().splitlines()[-1] if out.strip() else ""
        if ":" in m:
            wh = m.split(":", 1)[1].strip().split("x")
            if len(wh) == 2:
                w, h = wh[0].strip(), wh[1].strip()
    except AdbError:
        pass
    try:
        out = adb.shell("wm density", timeout=30)
        m = out.strip().splitlines()[-1] if out.strip() else ""
        if ":" in m:
            dpi = m.split(":", 1)[1].strip()
    except AdbError:
        pass
    return w, h, dpi


def read_kernel_release(adb: Adb) -> str:
    """uname -r cua ROM dang chay. Dung lam kernel.release trong profile."""
    try:
        return adb.shell("uname -r", timeout=30).strip()
    except AdbError:
        return ""


def dump_getprop(adb: Adb) -> Dict[str, str]:
    """Toan bo getprop thanh dict - de diff truoc/sau thay vi tin vai dong tu khai."""
    out = ""
    try:
        out = adb.shell("getprop", timeout=90)
    except AdbError:
        return {}
    props: Dict[str, str] = {}
    for line in out.splitlines():
        line = line.strip()
        if not line.startswith("[") or "]: [" not in line:
            continue
        try:
            key, rest = line[1:].split("]: [", 1)
            val = rest.rsplit("]", 1)[0]
        except ValueError:
            continue
        props[key.strip()] = val
    return props


def read_uptime_s(adb: Adb) -> str:
    """/proc/uptime that cua may - de doi chieu voi kernel.uptimeBaseMillis."""
    try:
        out = adb.shell("cat /proc/uptime", timeout=20).strip()
    except AdbError:
        return ""
    first = out.split()[0] if out else ""
    try:
        return "%.0f" % float(first)
    except ValueError:
        return ""


def reset_google(adb: Adb, log) -> List[Tuple[str, bool, str]]:
    """pm clear GMS/GSF/Play Store -> GAID va GSF ID sinh lai.

    SSAID (Android ID) khong nam o day; no duoc xoa o tang he thong trong TWRP.
    """
    rows: List[Tuple[str, bool, str]] = []
    for pkg in GMS_PACKAGES:
        try:
            rc, out, err = adb.shell_rc("pm clear %s" % pkg, timeout=180)
        except AdbError as e:
            rows.append((pkg, False, str(e)))
            log("  %-26s LOI: %s" % (pkg, e))
            continue
        txt = (out + " " + err).strip()
        ok = rc == 0 and "success" in txt.lower()
        rows.append((pkg, ok, txt[:70]))
        log("  %-26s %s" % (pkg, "cleared" if ok else "KHONG clear duoc (%s)" % txt[:60]))
    return rows


# ------------------------------------------------------------------ verify

# Field phai kiem sau khi ghi. Key nao khong co trong props_suffix/props_exact
# thi bo qua (khong tu bia gia tri mong doi).
VERIFY_KEYS = (
    "ro.product.model", "ro.product.brand", "ro.product.device",
    "ro.product.name", "ro.product.manufacturer", "ro.product.board",
    "ro.build.fingerprint", "ro.build.id", "ro.build.version.incremental",
    "ro.build.version.release", "ro.build.version.security_patch",
    "ro.build.type", "ro.build.tags", "ro.build.user", "ro.build.host",
    "ro.build.flavor", "ro.build.description",
    "ro.product.first_api_level", "ro.system.build.fingerprint",
    "ro.vendor.build.fingerprint",
)

PROP_FILE_DIRS = (
    ("system", SYSROOT + "/system/build.prop"),
    ("vendor", SYSROOT + "/vendor/build.prop"),
    ("product", SYSROOT + "/system/product/etc/build.prop"),
    ("odm", SYSROOT + "/odm/etc/build.prop"),
)


def expected_for(prof: Profile, key: str) -> Optional[str]:
    """Gia tri mong doi cho 1 khoa, hoac None neu profile khong quan tam khoa do."""
    exact = prof.props_exact()
    if key in exact:
        return exact[key]
    for sfx, val in prof.props_suffix().items():
        if key.endswith(sfx):
            return val
    return None


def parse_props_text(text: str) -> Dict[str, str]:
    out: Dict[str, str] = {}
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        out[k.strip()] = v.strip()
    return out


def verify_files(adb: Adb, prof: Profile, log) -> List[Tuple[str, str, str, bool]]:
    """Doc lai file da ghi (dang o TWRP) va so voi profile.

    Doc CA 4 file build.prop (system/vendor/product/odm), khong chi system:
    ban truoc chi doc system -> vendor fingerprint bi bo qua im lang.
    """
    rows: List[Tuple[str, str, str, bool]] = []

    def read(path: str) -> str:
        try:
            return adb.shell("cat %s 2>/dev/null" % path, timeout=30)
        except AdbError:
            return ""

    util_dir = SYSROOT + "/system/Utils"
    for name, want in sorted(prof.utils_files().items()):
        got = read("%s/%s" % (util_dir, name)).strip()
        rows.append(("Utils/" + name, str(want), got, got == str(want)))

    merged: Dict[str, str] = {}
    missing: List[str] = []
    for label, path in PROP_FILE_DIRS:
        txt = read(path)
        if not txt.strip():
            # Partition khong ton tai (S9 khong co product partition) hoac chua
            # mount. Khong tinh la loi, nhung phai bao ro de khong tuong da va.
            missing.append(label)
            continue
        merged.update(parse_props_text(txt))
    if missing:
        log("  luu y: khong doc duoc build.prop cua: %s (partition khong co hoac "
            "chua mount) - khong tinh la loi" % ", ".join(missing))

    for key in VERIFY_KEYS:
        want = expected_for(prof, key)
        if want is None:
            continue
        got = merged.get(key, "")
        rows.append((key, want, got, got == want))

    bad = [r for r in rows if not r[3]]
    log("doc lai %d truong: %d khop, %d lech" % (len(rows), len(rows) - len(bad), len(bad)))
    for name, want, got, ok in bad:
        log("  LECH %s: mong doi %r, thuc te %r" % (name, want, got))
    return rows


def verify_runtime(adb: Adb, prof: Profile, log) -> List[Tuple[str, str, str, bool]]:
    """Sau khi boot: doc getprop de xac nhan tang framework da doi that.

    Tach 3 nhom ro rang:
      - OK      : doi duoc va khop
      - LECH    : doi duoc nhung chua khop (that bai that)
      - KHONG_DOI_DUOC : do bootloader/RIL cap, ghi file khong an (khong tinh fail)
    """
    props = dump_getprop(adb)
    rows: List[Tuple[str, str, str, bool]] = []
    not_file: List[str] = []

    for key in VERIFY_KEYS:
        want = expected_for(prof, key)
        if want is None:
            continue
        got = props.get(key, "")
        rows.append((key, want, got, got == want))

    for key, why in NOT_FILE_CONTROLLED.items():
        got = props.get(key, "")
        if not got:
            continue
        not_file.append("%s = %s  (%s)" % (key, got, why))

    bad = [r for r in rows if not r[3]]
    log("getprop sau boot: %d/%d field doi duoc khop" % (len(rows) - len(bad), len(rows)))
    if bad:
        for name, want, got, ok in bad:
            log("  LECH %s: mong doi %r, thuc te %r" % (name, want, got))
    if not_file:
        log("  %d field KHONG the doi bang file (do BL/RIL cap, khong tinh la loi):" % len(not_file))
        for line in not_file:
            log("    - " + line)
    return rows


def diff_getprop(before: Dict[str, str], after: Dict[str, str]) -> List[Tuple[str, str, str]]:
    """Diff that giua getprop truoc va sau - bang chung field nao doi that."""
    out: List[Tuple[str, str, str]] = []
    for key in sorted(set(before) | set(after)):
        b, a = before.get(key, ""), after.get(key, "")
        if b != a:
            out.append((key, b, a))
    return out


def write_prop_diff(path: str, before: Dict[str, str], after: Dict[str, str]) -> int:
    rows = diff_getprop(before, after)
    with open(path, "w", encoding="utf-8") as f:
        f.write("# getprop diff (truoc -> sau). Tong truoc=%d sau=%d, doi=%d\n"
                % (len(before), len(after), len(rows)))
        for key, b, a in rows:
            f.write("%s\n  truoc: %s\n  sau  : %s\n" % (key, b, a))
    return len(rows)


def risk_snapshot(adb: Adb, log) -> List[str]:
    """Nhung thu KHONG ghi de duoc -: in ra de nguoi dung biet truoc."""
    notes = []
    try:
        vbs = adb.getprop("ro.boot.verifiedbootstate")
        if vbs and vbs != "green":
            notes.append("verifiedbootstate=%s (may da mo bootloader - Play Integrity se fail)"
                         % vbs)
        wb = adb.getprop("ro.boot.warranty_bit")
        if wb and wb not in ("0", ""):
            notes.append("warranty_bit=%s (Knox eFuse da bi chay khi mo bootloader)" % wb)
    except AdbError:
        pass
    try:
        real_k = adb.shell("uname -r", timeout=30).strip()
        if real_k:
            notes.append("kernel that (uname -r) = %s - phai = kernel.release trong profile, "
                         "neu lech thi profile dang khai khong" % real_k)
    except AdbError:
        pass
    notes.append("baseband / bootloader / serialno: do BL va RIL cap, ghi build.prop khong "
                 "co tac dung - phai flash BL/CP moi doi")
    notes.append("CPU/RAM/panel: /proc/cpuinfo, /proc/meminfo va /sys doc phan cung that")
    notes.append("SSAID: xoa settings_ssaid.xml trong TWRP + pm clear GMS -> Android sinh lai "
                 "o lan boot sau; neu van trung thi phai format data")
    if LIVE.get("anchor"):
        notes.append("moc neo: chi doi duoc duong libc (clock_gettime) va 3 file /proc; "
                     "Aegis doc bang syscall tho / ioctl van thay gia tri that")
    else:
        notes.append("uptime: base giu ~0 de framework khop /proc/uptime that - "
                     "muon khai dai hon thi dung --anchor-days")
    for n in notes:
        log("  ! " + n)
    return notes


# --------------------------------------------------------------------- run
def run(args, log) -> int:
    a_days = int(getattr(args, "anchor_days", 0) or 0)
    a_hours = int(getattr(args, "anchor_hours", 0) or 0)
    adb = None
    serial = ""
    if not args.dry_run:
        adb = Adb(args.adb_path, serial=args.serial, log=log)
        serial = adb.pick_one()
        # Kernel phai doc tu ROM dang chay THAT (uname -r), khong bia theo catalog:
        # chuoi nay native tra ra, khai khac la tu khai man.
        if not adb.is_twrp():
            k = read_kernel_release(adb)
            if k:
                LIVE["kernel_release"] = k
                log("kernel that tren may (uname -r): %s" % k)
            w, h, dpi = read_wm(adb)
            if w and h:
                LIVE["wm_size"] = "%sx%s" % (w, h)
            if dpi:
                LIVE["wm_density"] = dpi
            if w and h:
                log("do phan giai that (wm size/density): %sx%s @ %s dpi"
                    % (w, h, dpi or "?"))

    prof, bundle, runid = make_plan(args, log)

    log("")
    log("=== PROFILE SINH RA (seed=%s) ===" % (args.seed if args.seed is not None else "random"))
    for line in prof.summary().splitlines():
        log("  " + line)
    log("")
    log("bundle: %s" % bundle["dir"])
    log("kernel=%s  extra_hardware=%s" % (args.kernel, args.extra_hardware))

    if args.dry_run:
        log("")
        if a_days or a_hours:
            log("moc neo: may se bao da chay %d ngay %d gio (chua ghi gi)"
                % (a_days, a_hours))
        log("DRY RUN: khong cham vao may. Bundle da ghi ra out\\profile\\%s" % runid)
        return 0

    log("may: %s (state=%s)" % (serial, adb.state()))

    # Anh chup TRUOC khi doi: getprop day du + SSAID + uptime.
    # Sau khi boot se diff de biet field nao doi THAT, thay vi tin may dong tu khai.
    before_props: Dict[str, str] = {}
    old_ssaid, old_uptime = "", ""
    if not adb.is_twrp():
        before_props = dump_getprop(adb)
        old_ssaid = read_ssaid(adb)
        old_uptime = read_uptime_s(adb)
        if before_props:
            log("getprop truoc khi doi: %d khoa" % len(before_props))
        if old_ssaid:
            log("SSAID truoc khi doi: %s" % old_ssaid)
        if old_uptime:
            log("/proc/uptime truoc : %ss" % old_uptime)

    # ------------------------------------------------ moc neo thoi gian
    # Dat truoc khi reboot: thu vien doc file nay luc zygote khoi dong.
    anchor_epoch = 0
    if (a_days or a_hours) and not adb.is_twrp():
        log("")
        log("=== MOC NEO THOI GIAN ===")
        try:
            epoch, boot_id = anchor_mod.make_anchor(days=a_days, hours=a_hours,
                                                    seed=args.seed)
            anchor_mod.push_anchor(adb, epoch, boot_id)
            total = a_days * 86400 + a_hours * 3600
            log("  moc      : %d (may se bao da chay %d ngay %d gio)"
                % (epoch, total // 86400, (total % 86400) // 3600))
            log("  boot_id  : %s" % boot_id)
            for name, ok, msg in anchor_mod.push_native(adb):
                log("  %-22s %s" % (name, "OK" if ok else "LOI: " + msg))
            anchor_epoch = epoch
            LIVE["anchor"] = str(epoch)
            with open(os.path.join(bundle["dir"], "anchor.txt"), "w",
                      encoding="utf-8") as f:
                f.write("%d\n%s\n" % (epoch, boot_id))
        except util.Abort as e:
            log("  ! bo qua moc neo: %s" % e)
    elif (a_days or a_hours) and adb.is_twrp():
        log("  ! dang o TWRP - khong dat duoc moc neo (phai o Android). Bo qua.")

    _romc = anchor_mod.rom_conf_path(adb)
    if _romc:
        log("")
        log("  ! ROM da cai OTIS-ROM-ANCHOR (%s)." % _romc)
        log("    Moc trong ROM duoc uu tien hon /data/local/tmp.")
        log("    Muon doi: vao TWRP chay  sh /system/bin/otis_set_anchor <so_ngay>")

    if args.verify_only:
        if adb.is_twrp():
            rows = verify_files(adb, prof, log)
        else:
            rows = verify_runtime(adb, prof, log)
        return 0 if all(r[3] for r in rows) else 1

    if not util.confirm("Ap profile '%s %s' len may?" % (prof.f["brand"], prof.f["model"]),
                        assume_yes=args.yes):
        raise util.Abort("Da huy. Khong ghi gi vao may.")

    # ---------------------------------------------------------- vao TWRP
    if not adb.is_twrp():
        log("dang o Android -: reboot vao recovery")
        adb.reboot("recovery")
        time.sleep(5)
    if not _wait_twrp(adb, args.recovery_timeout, log):
        raise util.Abort("Khong vao duoc TWRP sau %ss. Thu vao recovery bang tay roi chay lai."
                         % args.recovery_timeout)
    log("TWRP: %s" % adb.getprop("ro.twrp.version"))

    # -------------------------------------------------------------- push
    log("push bundle sang may...")
    # Push tung muc: `adb push <dir> <dir da ton tai>` se tao thu muc long nhau,
    # nen khong dung cach do.
    adb.shell("rm -rf /tmp/otispc && mkdir -p /tmp/otispc", timeout=60)
    for name in ("props.map", "props.exact", "PchangerExtra.properties", "profile.txt"):
        src = os.path.join(bundle["dir"], name)
        if os.path.isfile(src):
            adb.push(src, "/tmp/otispc/" + name, timeout=120)
    adb.push(bundle["utils_dir"], "/tmp/otispc/utils", timeout=300)
    adb.push(util.script_path("apply_profile.sh"), "/tmp/otispc/apply_profile.sh", timeout=120)
    rc, out, _ = adb.shell_rc(
        "test -f /tmp/otispc/props.map && test -d /tmp/otispc/utils && "
        "test -f /tmp/otispc/PchangerExtra.properties && test -f /tmp/otispc/apply_profile.sh",
        timeout=60)
    if rc != 0:
        raise util.Abort("Push bundle khong day du (thieu file trong /tmp/otispc).")

    # -------------------------------------------------------------- apply
    env_parts = []
    if getattr(args, "no_reset_ssaid", False):
        env_parts.append("OTISPC_RESET_SSAID=0")
    if getattr(args, "no_reset_perms", False):
        env_parts.append("OTISPC_RESET_PERMS=0")
    apply_cmd = " ".join(env_parts + ["sh /tmp/otispc/apply_profile.sh %s" % runid])
    log("chay script tren may (mount SYSTEM + backup + ghi + reset SSAID)...")
    t0 = time.time()
    rc, out, err = adb.shell_rc(apply_cmd, timeout=args.apply_timeout)
    text = (out + "\n" + err)
    for line in text.strip().splitlines():
        log("  | " + line.strip())

    steps = util.parse_markers(text, "OTISPC_STEP:")
    fails = util.parse_markers(text, "OTISPC_FAIL:")
    ok_mark = "OTISPC_OK" in text

    if fails or not ok_mark:
        msg = fails[0] if fails else "script khong tra ve OTISPC_OK (rc=%s)" % rc
        if "ROLLED_BACK" in text:
            raise util.Abort("Ghi that bai: %s\nMay DA duoc khoi phuc nguyen trang (rollback OK). "
                             "Khong co gi bi doi." % msg)
        raise util.Abort("Ghi that bai: %s\nKHONG thay rollback -: kiem tra ngay man hinh TWRP, "
                         "dung flash tiep." % msg)
    log("ghi xong sau %ds. cac buoc: %s" % (int(time.time() - t0), " -> ".join(steps)))
    for w in util.parse_markers(text, "OTISPC_WARN:"):
        log("  ! " + w)
    for d in util.parse_markers(text, "OTISPC_DATA:"):
        log("  reset: " + d)

    # --------------------------------------------------------- verify file
    log("")
    log("=== DOC LAI TU MAY ===")
    rows = verify_files(adb, prof, log)

    # ------------------------------------------------------------ reboot
    report = []
    install_rows: List[dict] = []
    reset_rows: List[Tuple[str, bool, str]] = []
    anchor_rows: List[Tuple[str, str, str, bool]] = []
    ssaid_note = ""
    if not args.no_reboot:
        log("reboot vao Android...")
        adb.exec_out(["twrp", "reboot"], timeout=60)
        if _wait_android(adb, args.boot_timeout):
            log("Android da boot.")
            rrows = verify_runtime(adb, prof, log)

            # ------------------------------------ reset Google / SSAID check
            log("")
            log("=== RESET DANH TINH TANG APP (GAID / GSF ID / SSAID) ===")
            if getattr(args, "no_reset_google", False):
                log("  bo qua pm clear Google (--no-reset-google)")
            else:
                reset_rows = reset_google(adb, log)

            # app da cache SSAID/GAID trong data cua no -> phai xoa data app moi sach
            wipe_pkg = getattr(args, "wipe_package", None)
            if wipe_pkg:
                try:
                    rc, out, err = adb.shell_rc("pm clear %s" % wipe_pkg, timeout=180)
                    ok = rc == 0 and "success" in (out + err).lower()
                except AdbError as e:
                    ok, out = False, str(e)
                log("  wipe app %-20s %s" % (wipe_pkg, "OK" if ok else "KHONG xoa duoc (%s)" % out[:50]))
                reset_rows.append((wipe_pkg, ok, "wipe-package"))

            new_ssaid = read_ssaid(adb)
            if old_ssaid and new_ssaid:
                if old_ssaid == new_ssaid:
                    if getattr(args, "no_reset_ssaid", False):
                        ssaid_note = ("SSAID khong doi (bo qua theo --no-reset-ssaid): %s"
                                      % new_ssaid)
                    else:
                        ssaid_note = ("SSAID KHONG DOI: %s -> %s  (file settings_ssaid.xml "
                                      "khong xoa duoc - kiem tra lai buoc DATA_RESET trong TWRP)"
                                      % (old_ssaid, new_ssaid))
                else:
                    ssaid_note = "SSAID da doi: %s -> %s" % (old_ssaid, new_ssaid)
            else:
                ssaid_note = "SSAID hien tai: %s (truoc: %s)" % (
                    new_ssaid or "khong doc duoc", old_ssaid or "chua ghi nhan")
            log("  " + ssaid_note)

            real_up = read_uptime_s(adb)
            if real_up and not anchor_epoch:
                log("  /proc/uptime that: %ss | kernel.uptimeBaseMillis=%sms "
                    "(base ~0 = framework khop native)" % (real_up, prof.f["uptime_base_ms"]))

            # ------------------------------------------- kiem chung moc neo
            if anchor_epoch:
                log("")
                log("=== KIEM CHUNG MOC NEO ===")
                st = anchor_mod.status(adb)
                log("  /proc/uptime : %s" % (st.get("uptime") or "?"))
                log("  btime        : %s" % (st.get("btime") or "?"))
                log("  boot_id      : %s" % (st.get("boot_id") or "?"))
                for line in (st.get("lib") or "").splitlines():
                    log("  lib " + line.strip())

                loaded = anchor_mod.lib_loaded(adb)
                if loaded:
                    log("  thu vien : da nap trong zygote (moi app deu huong)")
                    anchor_rows.append(("libc hook", "installed", "in zygote", True))
                else:
                    log("  thu vien : CHUA nap trong zygote -> chua nhung vao ROM "
                        "(xem README phan tich hop)")
                    anchor_rows.append(("libc hook", "installed", "not in zygote", False))

                okp, text = anchor_mod.probe(adb)
                log("  probe    : %s" % text)
                anchor_rows.append(("probe (libc)", "ANCHOR_OK", text[:60], okp))

                if anchor_mod.is_root(adb):
                    okproc, msg = anchor_mod.apply_proc_layer(adb)
                    log("  lop /proc: %s" % ("da ap" if okproc else "that bai: " + msg))
                    anchor_rows.append(("proc layer", "applied", msg[:60], okproc))
                    if getattr(args, "anchor_boot", False):
                        okb, msgb = anchor_mod.install_boot(adb)
                        log("  tu chay khi boot: %s" % msgb[:120])
                        anchor_rows.append(("proc autostart", "installed", msgb[:60], okb))
                else:
                    log("  lop /proc: bo qua (khong co root) - chi con tang libc")
                    anchor_rows.append(("proc layer", "root", "no root", False))

            # --- bang chung that: diff getprop truoc/sau
            if before_props:
                after_props = dump_getprop(adb)
                diff_path = os.path.join(bundle["dir"], "getprop-diff.txt")
                n = write_prop_diff(diff_path, before_props, after_props)
                log("")
                log("getprop diff: %d khoa doi that (truoc %d, sau %d) -> %s"
                    % (n, len(before_props), len(after_props), diff_path))
                if n == 0:
                    log("  CANH BAO: khong co khoa nao doi. Build.prop co the da bi ROM "
                        "nap lai tu partition khac, hoac may chua reboot dung.")
                for key, b, a in diff_getprop(before_props, after_props)[:0]:
                    pass

            log("")
            log("=== GIOI HAN (khong ghi de duoc) ===")
            notes = risk_snapshot(adb, log)

            # ---------------------------------------------- cai APK tu folder
            # Truoc day tool doi xong la het, khong cai app -> phai bam tay tung
            # file. Gio cai luon tu thu muc nguoi dung chon, ngay trong cung luot.
            inst_dir = (getattr(args, "install_dir", "") or "").strip()
            if inst_dir:
                log("")
                log("=== CAI APK TU: %s ===" % inst_dir)
                if not os.path.isdir(inst_dir):
                    log("  CANH BAO: khong thay thu muc %s - bo qua buoc cai APK" % inst_dir)
                else:
                    try:
                        ires = apps_mod.install_from_dir(
                            adb, inst_dir, log, boot_timeout=args.boot_timeout)
                        install_rows = ires
                        ok_n = len([r for r in ires if r.get("ok")])
                        log("  ket qua: %d/%d bo cai duoc" % (ok_n, len(ires)))
                        for r in ires:
                            if not r.get("ok"):
                                log("    LOI %s: %s" % (r.get("label"), r.get("msg")))
                    except util.Abort as e:
                        log("  CANH BAO: %s" % e)
                    except AdbError as e:
                        log("  CANH BAO: loi adb khi cai APK: %s" % e)
        else:
            log("CANH BAO: Android chua boot xong sau %ss." % args.boot_timeout)
            rrows, notes = [], []
    else:
        rrows, notes = [], []

    # ------------------------------------------------------------ report
    path = os.path.join(bundle["dir"], "report.txt")
    with open(path, "w", encoding="utf-8") as f:
        f.write("OTIS-PC report - run %s\n\n" % runid)
        f.write(prof.summary() + "\n\n")
        f.write("--- doc lai tu file tren may ---\n")
        for name, want, got, ok in rows:
            f.write("%-4s %-32s mong doi=%-58s thuc te=%s\n"
                    % ("OK" if ok else "LECH", name, want, got))
        if rrows:
            f.write("\n--- getprop sau boot ---\n")
            for name, want, got, ok in rrows:
                f.write("%-4s %-32s mong doi=%-58s thuc te=%s\n"
                        % ("OK" if ok else "LECH", name, want, got))
        if anchor_rows:
            f.write("\n--- moc neo thoi gian ---\n")
            for name, want, got, ok in anchor_rows:
                f.write("%-4s %-20s mong doi=%-20s thuc te=%s\n"
                        % ("OK" if ok else "LOI", name, want, got))
        if ssaid_note:
            f.write("\n--- SSAID / uptime ---\n")
            f.write(ssaid_note + "\n")
        if reset_rows:
            f.write("\n--- pm clear Google ---\n")
            for pkg, ok, msg in reset_rows:
                f.write("%-4s %-26s %s\n" % ("OK" if ok else "LOI", pkg, msg))
        if install_rows:
            f.write("\n--- cai APK sau khi doi may ---\n")
            for r in install_rows:
                f.write("%-4s %-40s %-40s %s\n" % ("OK" if r.get("ok") else "LOI",
                                                    r.get("label"), r.get("pkg") or "-",
                                                    r.get("msg")))
        if notes:
            f.write("\n--- gioi han ---\n")
            for n in notes:
                f.write("- " + n + "\n")
    log("")
    log("bao cao: %s" % path)

    bad = [r for r in rows if not r[3]]
    if bad:
        log("CO %d truong LECH o tang file. Xem report.txt." % len(bad))
        return 1
    log("XONG. Profile da ap va doc lai khop.")
    return 0
