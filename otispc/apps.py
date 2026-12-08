#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Cai APK len may qua adb.

Ho tro:
  - 1 file .apk
  - nhieu file split trong cung thu muc (base.apk + split_config.*.apk) -> install-multiple
  - .xapk / .apks / .apkm (file zip) -> tu giai nen roi cai (kem OBB neu co)
  - ca thu muc: quet het .apk ben trong (1 cap thu muc con)

Chay tren PC, khong can app nao tren may.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import time
import zipfile
from typing import Dict, List, Optional, Tuple

from . import util
from .adb import Adb, AdbError

BUNDLE_EXT = (".xapk", ".apks", ".apkm", ".apkz")
WORK = "apk-work"

# Loi hay gap khi cai tren may da doi profile / may Trung Quoc
REASONS: Dict[str, str] = {
    "INSTALL_FAILED_ALREADY_EXISTS": "app da co (can -r)",
    "INSTALL_FAILED_VERSION_DOWNGRADE": "ban APK thap hon ban dang cai (can -d)",
    "INSTALL_FAILED_UPDATE_INCOMPATIBLE": "chu ky khac ban dang cai -> phai go app cu truoc",
    "INSTALL_FAILED_INSUFFICIENT_STORAGE": "het dung luong tren may",
    "INSTALL_FAILED_INVALID_APK": "file APK hong / bi cat khi copy",
    "INSTALL_FAILED_INVALID_URI": "duong dan tren may loi",
    "INSTALL_FAILED_NO_MATCHING_ABIS": "APK khong co ABI cho may nay (vd chi arm64, may 32-bit)",
    "INSTALL_FAILED_OLDER_SDK": "APK doi Android moi hon may dang chay",
    "INSTALL_FAILED_DEPRECATED_SDK_VERSION": "APK qua cu so voi Android dang chay",
    "INSTALL_FAILED_USER_RESTRICTED": "may chan cai tu nguon ngoai (bat Cai dat > Cai tu nguon khac)",
    "INSTALL_FAILED_VERIFICATION_FAILURE": "Play Protect chan -> tat Verify apps roi cai lai",
    "INSTALL_FAILED_TEST_ONLY": "APK test-only (da thu -t)",
    "INSTALL_PARSE_FAILED_NO_CERTIFICATES": "APK khong ky / hong chu ky",
    "INSTALL_PARSE_FAILED_NOT_APK": "file khong phai APK that",
    "INSTALL_FAILED_MISSING_SHARED_LIBRARY": "APK can thu vien he thong may khong co",
    "INSTALL_FAILED_CONFLICTING_PROVIDER": "trung provider voi app khac da cai",
    "INSTALL_FAILED_DUPLICATE_PERMISSION": "trung ten permission voi app khac",
    "INSTALL_FAILED_SHARED_USER_INCOMPATIBLE": "dung chung user id khong khop",
}


# ------------------------------------------------------------------ helpers
def wait_android(adb: Adb, timeout: int = 600, log=None) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            if adb.getprop("sys.boot_completed") == "1":
                return True
        except AdbError:
            pass
        time.sleep(3)
    return False


def ensure_android(adb: Adb, timeout: int = 600, log=None) -> None:
    """Cai APK phai lam luc may dang chay Android (TWRP khong co pm)."""
    if not adb.is_twrp():
        return
    if log:
        log("dang o TWRP -: reboot sang Android de cai APK")
    adb.reboot("system")
    time.sleep(4)
    if not wait_android(adb, timeout, log):
        raise util.Abort("May khong boot vao Android sau %ss - khong cai APK duoc." % timeout)


def list_packages(adb: Adb, third_party: bool = True) -> List[str]:
    flag = "-3" if third_party else ""
    out = adb.shell("pm list packages %s" % flag, timeout=120)
    pkgs = []
    for line in out.splitlines():
        line = line.strip()
        if line.startswith("package:"):
            pkgs.append(line.split(":", 1)[1].strip())
    return sorted(set(pkgs))


def list_package_paths(adb: Adb, third_party: bool = True) -> Dict[str, str]:
    """pkg -> duong dan APK dang cai. Dung de biet vua cai app nao (ke ca cai de)."""
    flag = "-3" if third_party else ""
    try:
        out = adb.shell("pm list packages -f %s" % flag, timeout=180)
    except AdbError:
        return {}
    res: Dict[str, str] = {}
    for line in out.splitlines():
        line = line.strip()
        if not line.startswith("package:"):
            continue
        body = line[len("package:"):]
        if "=" not in body:
            continue
        path, pkg = body.rsplit("=", 1)
        res[pkg.strip()] = path.strip()
    return res


def pm_paths(adb: Adb, pkg: str) -> List[str]:
    """Cac duong dan APK cua 1 package (base + split)."""
    try:
        out = adb.shell("pm path %s" % pkg, timeout=60)
    except AdbError:
        return []
    return [l.split(":", 1)[1].strip() for l in out.splitlines()
            if l.strip().startswith("package:")]


def _apk_size(files: List[str]) -> int:
    return sum(os.path.getsize(f) for f in files if os.path.isfile(f))


def _label(path: str) -> str:
    base = os.path.basename(path)
    return os.path.splitext(base)[0]


def _extract_bundle(path: str, log=None) -> Dict:
    """Giai nen .xapk/.apks -> danh sach apk + obb (neu co)."""
    dest = os.path.join(util.out_dir(WORK), "%s-%s" % (
        os.path.splitext(os.path.basename(path))[0], os.urandom(3).hex()))
    os.makedirs(dest, exist_ok=True)
    apks: List[str] = []
    obb: List[str] = []
    pkg_hint = ""
    with zipfile.ZipFile(path) as z:
        for info in z.infolist():
            if info.is_dir():
                continue
            name = info.filename.replace("\\", "/")
            low = name.lower()
            if low == "manifest.json":
                try:
                    meta = json.loads(z.read(info).decode("utf-8", "replace"))
                    pkg_hint = (meta.get("package_name") or meta.get("package") or "").strip()
                except Exception:
                    pass
                continue
            if low.endswith(".apk"):
                flat = os.path.basename(name)
                out = os.path.join(dest, "apk", flat)
                os.makedirs(os.path.dirname(out), exist_ok=True)
                with z.open(info) as src, open(out, "wb") as dst:
                    shutil.copyfileobj(src, dst)
                apks.append(out)
            elif "/android/obb/" in low or low.startswith("android/obb/"):
                flat = os.path.join(dest, "obb", name.split("Android/obb/", 1)[-1])
                os.makedirs(os.path.dirname(flat), exist_ok=True)
                with z.open(info) as src, open(flat, "wb") as dst:
                    shutil.copyfileobj(src, dst)
                obb.append(flat)
    if log:
        log("  giai nen %s: %d apk%s" % (os.path.basename(path), len(apks),
                                          ", %d obb" % len(obb) if obb else ""))
    # sap xep: base/master truoc
    apks.sort(key=lambda p: (0 if re.search(r"base|master", os.path.basename(p).lower()) else 1,
                             os.path.basename(p)))
    return {"files": apks, "obb": obb, "pkg_hint": pkg_hint,
            "label": os.path.splitext(os.path.basename(path))[0],
            "kind": "bundle", "src": path}


def scan_folder(folder: str, log=None) -> List[Dict]:
    """Quet thu muc -> danh sach bo APK can cai.

    Moi muc tra ve: {label, files, obb, pkg_hint, kind, src}
    """
    if os.path.isfile(folder):
        root, name = os.path.dirname(folder), folder
        entries = [name]
        dirs: List[str] = []
    else:
        root = folder
        entries = []
        dirs = []
        try:
            for n in sorted(os.listdir(folder)):
                p = os.path.join(folder, n)
                if os.path.isdir(p):
                    dirs.append(p)
                else:
                    entries.append(p)
        except OSError as e:
            raise util.Abort("Khong doc duoc thu muc %s: %s" % (folder, e))

    sets: List[Dict] = []

    # 1) file le trong thu muc goc
    flat_apks = [p for p in entries if p.lower().endswith(".apk")]
    for p in entries:
        low = p.lower()
        if low.endswith(BUNDLE_EXT):
            sets.append(_extract_bundle(p, log))

    if flat_apks:
        if len(flat_apks) == 1:
            sets.append({"label": _label(flat_apks[0]), "files": flat_apks, "obb": [],
                         "pkg_hint": "", "kind": "single", "src": flat_apks[0]})
        else:
            # nhieu apk roi trong 1 thu muc: coi la 1 bo split neu ten giong nhau
            sets.append({"label": "split (%d apk)" % len(flat_apks), "files": sorted(flat_apks),
                         "obb": [], "pkg_hint": "", "kind": "split",
                         "src": os.path.dirname(flat_apks[0])})

    # 2) thu muc con: 1 thu muc = 1 bo (split hoac 1 apk)
    for d in dirs:
        inner = []
        for dirpath, _dirn, files in os.walk(d):
            for f in files:
                if f.lower().endswith(".apk"):
                    inner.append(os.path.join(dirpath, f))
                elif f.lower().endswith(BUNDLE_EXT):
                    sets.append(_extract_bundle(os.path.join(dirpath, f), log))
        if not inner:
            continue
        inner.sort(key=lambda p: (0 if re.search(r"base|master", os.path.basename(p).lower()) else 1,
                                  os.path.basename(p)))
        sets.append({"label": os.path.basename(d), "files": inner, "obb": [],
                     "pkg_hint": "", "kind": "split" if len(inner) > 1 else "single",
                     "src": d})

    if not sets:
        raise util.Abort("Khong thay file .apk / .xapk / .apks nao trong: %s" % folder)
    return sets


def _parse_result(text: str) -> Tuple[bool, str]:
    if re.search(r"\bSuccess\b", text):
        return True, "OK"
    m = re.search(r"Failure\s*\[([^\]]+)\]", text)
    reason = m.group(1).strip() if m else ""
    if not reason:
        m = re.search(r"Error:\s*(.+)", text)
        reason = m.group(0).strip() if m else text.strip()[:200]
    hint = REASONS.get(reason, "")
    return False, "%s%s" % (reason or "khong ro", (" - " + hint) if hint else "")


# ------------------------------------------------------------------- install
def install_sets(adb: Adb, sets: List[Dict], log,
                 allow_downgrade: bool = True, grant: bool = True,
                 uninstall_first: bool = False, dry: bool = False) -> List[Dict]:
    """Cai tung bo APK. Tra ve bang ket qua tung bo."""
    results: List[Dict] = []
    total = len(sets)
    for i, s in enumerate(sets, 1):
        label = s.get("label") or "?"
        files = s["files"]
        if not files:
            results.append({"ok": False, "label": label, "pkg": s.get("pkg_hint", ""),
                            "msg": "khong co file apk", "secs": 0})
            continue
        size = _apk_size(files)
        log("[%d/%d] %s  (%d file, %s)" % (i, total, label, len(files),
                                            util.human_size(size)))
        if dry:
            for f in files:
                log("        %s" % os.path.basename(f))
            results.append({"ok": True, "label": label, "pkg": s.get("pkg_hint", ""),
                            "msg": "dry-run", "secs": 0})
            continue

        before = list_package_paths(adb, third_party=False)
        t0 = time.time()
        cmd = ["install-multiple"] if len(files) > 1 else ["install"]
        cmd += ["-r", "-t"]
        if allow_downgrade:
            cmd.append("-d")
        if grant:
            cmd.append("-g")
        cmd += files
        try:
            _rc, out, err = adb.raw(cmd, timeout=1800)
            text = (out or "") + "\n" + (err or "")
        except AdbError as e:
            text = str(e)
        ok, msg = _parse_result(text)
        after = list_package_paths(adb, third_party=False)
        new = sorted(p for p, path in after.items() if before.get(p) != path)
        pkg = (new[0] if len(new) == 1 else "") or s.get("pkg_hint") or ""

        if not ok and uninstall_first and pkg:
            log("        cai that bai -: go ban cu %s roi cai lai" % pkg)
            adb.raw(["uninstall", pkg], timeout=300)
            try:
                _rc, out, err = adb.raw(cmd, timeout=1800)
                text = (out or "") + "\n" + (err or "")
            except AdbError as e:
                text = str(e)
            ok, msg = _parse_result(text)
            after = list_package_paths(adb, third_party=False)
            new = sorted(p for p, path in after.items() if before.get(p) != path)
            pkg = (new[0] if len(new) == 1 else "") or s.get("pkg_hint") or ""

        secs = int(time.time() - t0)
        log("        %s%s  (%ds)" % ("OK" if ok else "LOI: ", "" if ok else msg, secs))
        if ok and not pkg:
            log("        (khong xac dinh duoc package - kiem tra lai bang tab Cai app)")

        # OBB di kem .xapk
        if ok and pkg and s.get("obb"):
            for obb in s["obb"]:
                name = os.path.basename(obb)
                remote = "/sdcard/Android/obb/%s/%s" % (pkg, name)
                try:
                    adb.shell("mkdir -p /sdcard/Android/obb/%s" % pkg, timeout=60)
                    adb.push(obb, remote, timeout=1800)
                    log("        obb -> %s" % remote)
                except AdbError as e:
                    log("        obb loi: %s" % e)

        results.append({"ok": ok, "label": label, "pkg": pkg, "msg": msg, "secs": secs})
    return results


def install_from_dir(adb: Adb, folder: str, log, **opts) -> List[Dict]:
    ensure_android(adb, timeout=int(opts.get("boot_timeout", 600) or 600), log=log)
    sets = scan_folder(folder, log)
    log("thay %d bo APK can cai" % len(sets))
    free = adb.remote_free_kib("/data")
    need = _apk_size([f for s in sets for f in s["files"]])
    if free > 0:
        log("dung luong trong /data: %s | APK can: %s"
            % (util.human_size(free * 1024), util.human_size(need)))
        if need > free * 1024 * 0.95:
            raise util.Abort("Khong du dung luong tren may de cai (%s can, %s con)."
                             % (util.human_size(need), util.human_size(free * 1024)))
    kw = {k: v for k, v in opts.items()
          if k in ("allow_downgrade", "grant", "uninstall_first", "dry")}
    return install_sets(adb, sets, log, **kw)


# -------------------------------------------------------------- uninstall
def uninstall_packages(adb: Adb, pkgs: List[str], log) -> List[Tuple[str, bool, str]]:
    """Go app: xoa app + du lieu (khac WIPE la chi xoa du lieu)."""
    rows: List[Tuple[str, bool, str]] = []
    for pkg in pkgs:
        rc, out, err = adb.shell_rc("pm uninstall --user 0 %s" % pkg, timeout=600)
        ok = rc == 0 and "success" in (out + err).lower()
        msg = (out + err).strip().splitlines()[-1:] or ""
        msg = msg[0] if msg else ""
        if ok:
            # don sach thu muc con lai (ke ca /data/app) neu con root
            try:
                adb.root_sh("rm -rf /data/app/*/%s-* /data/data/%s /data/user_de/0/%s "
                            "/data/media/0/Android/data/%s 2>/dev/null; true"
                            % (pkg, pkg, pkg, pkg), timeout=600)
            except AdbError:
                pass
        log("  %-42s %s %s" % (pkg, "OK" if ok else "LOI", "" if ok else msg[:60]))
        rows.append((pkg, ok, msg))
    return rows


def split_pkgs(value) -> List[str]:
    """Nhan str ('a,b') hoac list -> danh sach package sach."""
    if not value:
        return []
    if isinstance(value, str):
        value = [value]
    out: List[str] = []
    for v in value:
        for p in str(v).replace(";", ",").split(","):
            p = p.strip()
            if p and p not in out:
                out.append(p)
    return out


def do_uninstall(args, log) -> int:
    adb = Adb(args.adb_path, serial=args.serial, log=log)
    adb.pick_one()
    pkgs = split_pkgs(getattr(args, "packages", None)) or split_pkgs(
        getattr(args, "package", ""))
    if not pkgs:
        raise util.Abort("Chua chon app nao de go (--package com.a,com.b).")
    ensure_android(adb, timeout=getattr(args, "boot_timeout", 600), log=log)
    log("go %d app: %s" % (len(pkgs), ", ".join(pkgs)))
    rows = uninstall_packages(adb, pkgs, log)
    bad = [r for r in rows if not r[1]]
    log("xong: %d/%d go duoc" % (len(rows) - len(bad), len(rows)))
    return 0 if not bad else 1


# ------------------------------------------------------------------ proxy
def set_proxy(adb: Adb, host: str, port: int, log) -> bool:
    """Dat proxy he thong (dang host:port, khong user/pass)."""
    cmds = [
        "settings put global http_proxy %s:%s" % (host, port),
        "settings put global global_http_proxy_host %s" % host,
        "settings put global global_http_proxy_port %s" % port,
        "settings put global global_http_proxy_exclusion_list ''",
    ]
    ok = True
    for c in cmds:
        rc, out, err = adb.shell_rc(c, timeout=120)
        if rc != 0:
            log("  LOI: %s -> %s" % (c, (out + err)[:80]))
            ok = False
    log("  proxy = %s:%s  %s" % (host, port, "OK" if ok else "LOI"))
    return ok


def clear_proxy(adb: Adb, log) -> bool:
    cmds = [
        "settings put global http_proxy :0",
        "settings delete global global_http_proxy_host",
        "settings delete global global_http_proxy_port",
        "settings delete global global_http_proxy_exclusion_list",
    ]
    ok = True
    for c in cmds:
        rc, out, err = adb.shell_rc(c, timeout=120)
        if rc != 0:
            ok = False
            log("  LOI: %s -> %s" % (c, (out + err)[:80]))
    log("  da xoa proxy  %s" % ("OK" if ok else "LOI"))
    return ok


def do_proxy(args, log) -> int:
    adb = Adb(args.adb_path, serial=args.serial, log=log)
    adb.pick_one()
    ensure_android(adb, timeout=getattr(args, "boot_timeout", 600), log=log)
    if getattr(args, "clear", False):
        return 0 if clear_proxy(adb, log) else 1
    target = (getattr(args, "proxy", "") or "").strip()
    if not target or ":" not in target:
        raise util.Abort("Can --proxy host:port (vi du --proxy 103.1.2.3:8080).")
    host, port = target.rsplit(":", 1)
    if not port.isdigit():
        raise util.Abort("Port khong hop le: %s" % port)
    return 0 if set_proxy(adb, host.strip(), int(port), log) else 1


# ----------------------------------------------------------- CLI entrypoints
def do_install(args, log) -> int:
    adb = Adb(args.adb_path, serial=args.serial, log=log)
    adb.pick_one()
    folder = args.path
    if not os.path.exists(folder):
        raise util.Abort("Khong thay: %s" % folder)
    results = install_from_dir(
        adb, folder, log,
        allow_downgrade=not getattr(args, "no_downgrade", False),
        grant=not getattr(args, "no_grant", False),
        uninstall_first=bool(getattr(args, "uninstall_first", False)),
        dry=bool(getattr(args, "dry_run", False)),
        boot_timeout=getattr(args, "boot_timeout", 600))

    ok = [r for r in results if r["ok"]]
    bad = [r for r in results if not r["ok"]]
    path = os.path.join(util.out_dir("reports"),
                        "install-%s.txt" % time.strftime("%Y%m%d-%H%M%S"))
    with open(path, "w", encoding="utf-8") as f:
        f.write("# Cai APK tu %s\n\n" % folder)
        for r in results:
            f.write("%-4s %-40s %-40s %s\n" % ("OK" if r["ok"] else "LOI",
                                               r["label"], r["pkg"] or "-", r["msg"]))
        f.write("\nTong: %d bo, OK %d, loi %d\n" % (len(results), len(ok), len(bad)))
    log("")
    log("ket qua: %d/%d bo cai duoc. Bao cao: %s" % (len(ok), len(results), path))
    for r in bad:
        log("  LOI %s: %s" % (r["label"], r["msg"]))
    return 0 if not bad else 1


def do_list(args, log) -> int:
    adb = Adb(args.adb_path, serial=args.serial, log=log)
    adb.pick_one()
    ensure_android(adb, timeout=getattr(args, "boot_timeout", 600), log=log)
    pk = list_packages(adb, third_party=not getattr(args, "all_packages", False))
    log("%d package%s tren may:" % (len(pk), "" if len(pk) == 1 else ""))
    for p in pk:
        log("  " + p)
    return 0
