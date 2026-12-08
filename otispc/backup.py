#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Backup / restore / xoa du lieu app - chay tren PC, dieu khien may qua ADB.

Ban 2.0 - sua 2 loi cua ban cu:
  1. Ban cu chi backup duoc MOT package, va khi dang o TWRP thi /data bi ma hoa
     (FBE) nen duong dan khong ton tai -> bi bo qua IM LANG, file backup chi co
     profile. Nguoi dung tuong da backup du lieu app.
     -> Ban nay: nhieu package cung luc, tu chon che do doc duoc /data that
        (Android + root, hoac TWRP da giai ma), va bao LOI RO RANG neu khong doc duoc.
  2. Ban cu khong luu APK -> restore xong khong co app de gan du lieu vao.
     -> Ban nay: kem APK (base + split) trong cung archive, restore co the cai lai.

Co che:
  - Nen tren may bang tar (chay qua su khi o Android), keo ve PC.
  - Moi archive co manifest.json (package, uid, so file, che do backup) de
    restore biet phai lam gi - khong doan.
  - Sau khi tao archive: kiem tra lai bang cach liet ke noi dung (tren may va
    tren PC) - khong tin "tar chay xong la xong".
"""
from __future__ import annotations

import json
import os
import re
import shutil
import tarfile
import time
from typing import Dict, List, Optional, Tuple

from . import apps as apps_mod
from . import util
from .adb import Adb, AdbError, sh_quote

SYSROOT = "/system_root"
STAGE = "/data/local/tmp/otispc-stage"
STAGE_REL = "data/local/tmp/otispc-stage"
TAR_REMOTE = "/data/local/tmp/otispc-backup.tar.gz"
TAR_REL = "data/local/tmp/otispc-backup.tar.gz"
MANIFEST_NAME = "manifest.json"

# Duong dan logic (tu /) cua phan "profile" - doc duoc ca khi dang o Android.
CFG_PATHS = [
    "system/Utils",
    "system/etc/PchangerExtra.properties",
    "system/build.prop",
    "vendor/build.prop",
    "odm/etc/build.prop",
    "product/etc/build.prop",
    "system_ext/etc/build.prop",
    "system/system_ext/etc/build.prop",
    "system/product/etc/build.prop",
]

# Du lieu he thong can backup khi --what data
DATA_PATHS = [
    "data/system/users/0/settings_ssaid.xml",
    "data/system/users/0/settings_secure.xml",
    "data/system/users/0/runtime-permissions.xml",
    "data/misc/keystore",
]


# ------------------------------------------------------------------ helpers
def app_paths(pkg: str, with_external: bool = False) -> List[str]:
    """Du lieu cua 1 app (duong dan logic tu /)."""
    paths = [
        "data/data/%s" % pkg,
        "data/user_de/0/%s" % pkg,
        "data/misc/profiles/ref/%s" % pkg,
        "data/misc/profiles/cur/0/%s" % pkg,
        "data/misc/profiles/cur/%s" % pkg,  # mot so ROM dat ten khac
    ]
    if with_external:
        paths += [
            "data/media/0/Android/data/%s" % pkg,
            "data/media/0/Android/obb/%s" % pkg,
        ]
    return paths


def _pkgs(args) -> List[str]:
    """Doc danh sach package tu args: packages / only / package (cai nao co truoc)."""
    for attr in ("packages", "only", "package"):
        v = getattr(args, attr, None)
        if not v:
            continue
        if isinstance(v, str):
            v = re.split(r"[,\s]+", v)
        out = []
        for p in v:
            for q in re.split(r"[,\s]+", str(p)):
                if q and q not in out:
                    out.append(q)
        if out:
            return out
    return []


def _twrp_data_readable(adb: Adb) -> bool:
    """TWRP co doc duoc /data khong (Android 12 FBE thuong la KHONG)."""
    try:
        rc, out, _ = adb.shell_rc("ls /data/data 2>/dev/null | wc -l", timeout=60)
        return rc == 0 and int((out or "0").strip().splitlines()[-1] or 0) > 0
    except (AdbError, ValueError, IndexError):
        return False


def _wait_twrp(adb: Adb, timeout: int, log=None) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            if adb.is_twrp():
                return True
        except AdbError:
            pass
        time.sleep(2)
    return False


def _ensure_twrp(adb: Adb, timeout: int, log) -> None:
    if adb.is_twrp():
        return
    log("reboot vao TWRP...")
    adb.reboot("recovery")
    time.sleep(5)
    if not _wait_twrp(adb, timeout, log):
        raise util.Abort("Khong vao duoc TWRP sau %ss." % timeout)


def _data_access(adb: Adb, timeout: int, log) -> str:
    """Dam bao doc duoc /data. Tra ve 'android-root' hoac 'twrp'."""
    if not adb.is_twrp():
        if adb.has_root():
            return "android-root"
        log("may chua co root (su) -: thu vao TWRP de doc /data")
        adb.reboot("recovery")
        time.sleep(5)
        if not _wait_twrp(adb, timeout, log):
            raise util.Abort(
                "Khong doc duoc /data: may chua root va khong vao duoc TWRP.\n"
                "  Bat root (Magisk) tren ROM roi chay lai - hoac vao TWRP bang tay.")
        if _twrp_data_readable(adb):
            return "twrp"
        raise util.Abort(
            "TWRP khong giai ma duoc /data (Android 12 dung FBE).\n"
            "  Cach xu ly: bat root (Magisk) tren ROM roi backup luc may dang chay Android,\n"
            "  hoac vao TWRP nhap mat khau giai ma (neu ROM co) roi chay lai.")
    if _twrp_data_readable(adb):
        return "twrp"
    raise util.Abort(
        "Dang o TWRP nhung /data dang ma hoa - khong doc duoc du lieu app.\n"
        "  Bat root (Magisk) roi backup luc may dang chay Android, hoac nhap mat khau\n"
        "  giai ma trong TWRP truoc khi chay lai.")


def _exists(adb: Adb, path: str, timeout: int = 30) -> bool:
    q = sh_quote(path)
    try:
        rc, _, _ = adb.root_sh("test -e %s" % q, timeout=timeout)
        if rc == 0:
            return True
    except AdbError:
        pass
    try:
        rc, _, _ = adb.shell_rc("test -e %s" % q, timeout=timeout)
        return rc == 0
    except AdbError:
        return False


def _size_kb(adb: Adb, path: str) -> int:
    q = sh_quote(path)
    for runner in (adb.root_sh, adb.shell_rc):
        try:
            rc, out, _ = runner("du -sk %s 2>/dev/null" % q, timeout=300)
            if rc == 0 and out.strip():
                return int(out.split()[0])
        except (AdbError, ValueError, IndexError):
            continue
    return 0


def _apk_paths(adb: Adb, pkg: str) -> List[str]:
    """APK cua package: pm path (Android) hoac glob /data/app (TWRP)."""
    paths = []
    if not adb.is_twrp():
        paths = apps_mod.pm_paths(adb, pkg)
    if not paths:
        try:
            rc, out, _ = adb.root_sh(
                "ls -1 /data/app/*/%s-*/*.apk 2>/dev/null" % pkg, timeout=60)
            if rc == 0:
                paths = [l.strip() for l in out.splitlines() if l.strip().endswith(".apk")]
        except AdbError:
            pass
    return paths


def _free_kb(adb: Adb, path: str = "/data") -> int:
    return adb.remote_free_kib(path)


# ------------------------------------------------------------------ manifest
def _write_manifest_local(doc: dict, path: str) -> str:
    with open(path, "w", encoding="utf-8") as f:
        json.dump(doc, f, ensure_ascii=False, indent=1)
    return path


def read_manifest(archive: str) -> Optional[dict]:
    """Doc manifest.json trong archive (None neu la ban backup cu)."""
    try:
        with tarfile.open(archive, "r:gz") as tf:
            m = None
            for mem in tf.getmembers():
                if mem.name.endswith(MANIFEST_NAME):
                    m = mem
                    break
            if not m:
                return None
            fh = tf.extractfile(m)
            if not fh:
                return None
            return json.loads(fh.read().decode("utf-8", "replace"))
    except (tarfile.TarError, OSError, ValueError):
        return None


def list_archive(archive: str) -> Tuple[List[str], int]:
    """(danh sach ten member, tong so byte da giai nen)."""
    names: List[str] = []
    total = 0
    with tarfile.open(archive, "r:gz") as tf:
        for mem in tf.getmembers():
            names.append(mem.name)
            total += mem.size
    return names, total


def list_backups(folder: Optional[str] = None, note: str = "", model: str = "") -> List[dict]:
    """Liet ke file backup kem manifest, loc theo ghi chu / dong may."""
    folder = folder or os.path.join(util.ROOT, "out", "backups")
    out: List[dict] = []
    try:
        names = sorted((f for f in os.listdir(folder) if f.endswith(".tar.gz")), reverse=True)
    except OSError:
        return out
    for fn in names:
        p = os.path.join(folder, fn)
        man = read_manifest(p) or {}
        dev = man.get("device") or {}
        item = {"path": p, "name": fn, "size": os.path.getsize(p),
                "created": man.get("created", ""), "note": man.get("note", ""),
                "model": dev.get("model", ""), "sdk": dev.get("sdk", ""),
                "packages": [x.get("name") for x in man.get("packages") or []]}
        if note and note.lower() not in (item["note"] + " " + fn).lower():
            continue
        if model and model.lower() not in (item["model"] + " " + fn).lower():
            continue
        out.append(item)
    return out


# ------------------------------------------------------------------- backup
def do_backup(args, log) -> int:
    adb = Adb(args.adb_path, serial=args.serial, log=log)
    adb.pick_one()
    what = getattr(args, "what", "all") or "all"
    pkgs = _pkgs(args)
    if getattr(args, "all_apps", False) and what in ("app", "all"):
        pkgs = apps_mod.list_packages(adb, third_party=True)
        log("--all-apps: %d app cua nguoi dung" % len(pkgs))
    if what in ("app", "all") and not pkgs:
        raise util.Abort("Chua chon app nao de backup.\n"
                         "  Chon it nhat 1 package (vd com.example.app), hoac dung --all-apps.")
    include_apk = not getattr(args, "no_apk", False)
    with_ext = bool(getattr(args, "with_external", False))
    timeout = int(getattr(args, "timeout", 1800) or 1800)
    recovery_timeout = int(getattr(args, "recovery_timeout", 300) or 300)

    need_data = bool(pkgs) or what == "data"
    mode = "android"
    if need_data or what == "profile":
        mode = _data_access(adb, recovery_timeout, log) if need_data else (
            "twrp" if adb.is_twrp() else "android-root")
    log("che do doc: %s" % mode)
    if need_data and not adb.has_root() and not adb.is_twrp():
        raise util.Abort("Khong co quyen doc /data.")

    # ---------------------------------------------------------- 1. liet ke
    sel: List[Tuple[str, str]] = []          # (duong dan trong tar, duong dan tren may)
    pkg_info: Dict[str, dict] = {}

    if what in ("profile", "all"):
        for rel in CFG_PATHS:
            if _exists(adb, "/" + rel):
                sel.append((rel, "/" + rel))
            elif adb.is_twrp() and rel.startswith("system/"):
                alt = "%s/%s" % (SYSROOT, rel)
                if _exists(adb, alt):
                    sel.append((alt.lstrip("/"), alt))
        if not any(t.startswith("system") for t, _ in sel):
            log("  CANH BAO: khong thay file profile nao (system/Utils, build.prop...)")

    if what in ("app", "all"):
        for pkg in pkgs:
            info = {"name": pkg, "uid": 0, "paths": [], "missing": []}
            for rel in app_paths(pkg, with_ext):
                if _exists(adb, "/" + rel):
                    sel.append((rel, "/" + rel))
                    info["paths"].append(rel)
            try:
                rc, out, _ = adb.root_sh("stat -c %%u /data/data/%s 2>/dev/null" % pkg,
                                         timeout=60)
                if rc == 0 and out.strip().isdigit():
                    info["uid"] = int(out.strip())
            except AdbError:
                pass
            if not info["paths"]:
                info["missing"].append("khong thay du lieu (app chua cai / sai package / "
                                       "data dang ma hoa)")
                log("  THIEU: %s - khong co duong dan du lieu nao ton tai" % pkg)
            else:
                kb = sum(_size_kb(adb, "/" + p) for p in info["paths"])
                info["size_kb"] = kb
                log("  %-40s %8s  (%d duong dan)"
                    % (pkg, util.human_size(kb * 1024), len(info["paths"])))
            pkg_info[pkg] = info

    if what == "data":
        for rel in DATA_PATHS:
            if _exists(adb, "/" + rel):
                sel.append((rel, "/" + rel))

    if not sel:
        raise util.Abort(
            "Khong co duong dan nao ton tai de backup.\n"
            "  Kiem tra: package dung chua (pm list packages), app da cai chua,\n"
            "  va /data co doc duoc khong (can root hoac TWRP da giai ma).")

    # ---------------------------------------------------------- 2. APK
    apk_map: Dict[str, List[str]] = {}
    if include_apk and pkgs:
        total_apk = 0
        plan: Dict[str, List[str]] = {}
        for pkg in pkgs:
            paths = _apk_paths(adb, pkg)
            if paths:
                plan[pkg] = paths
                total_apk += sum(_size_kb(adb, p) * 1024 for p in paths)
        free = _free_kb(adb, "/data")
        if plan and free > 0 and total_apk > free * 1024 * 0.9:
            log("  CANH BAO: khong du cho de copy APK (%s can, %s con) - bo qua APK"
                % (util.human_size(total_apk), util.human_size(free * 1024)))
            plan = {}
        if plan:
            adb.root_sh("rm -rf %s && mkdir -p %s/apks && chmod 777 %s"
                        % (STAGE, STAGE, STAGE), timeout=120)
            for pkg, paths in plan.items():
                d = "%s/apks/%s" % (STAGE, pkg)
                adb.root_sh("mkdir -p %s" % d, timeout=60)
                names = []
                for i, p in enumerate(paths):
                    base = os.path.basename(p)
                    if not base or base in names:
                        base = "%02d_%s" % (i, base or "base.apk")
                    names.append(base)
                    rc, out, err = adb.root_sh("cp -f %s %s" % (sh_quote(p), sh_quote(d + "/" + base)),
                                               timeout=1800)
                    if rc != 0:
                        log("  CANH BAO: copy APK loi (%s): %s" % (p, (out + err)[:120]))
                        names.pop()
                adb.root_sh("chmod -R 755 %s" % d, timeout=120)
                if names:
                    apk_map[pkg] = names
                    sel.append(("%s/apks/%s" % (STAGE_REL, pkg), d))
                    log("  APK %-34s %d file" % (pkg, len(names)))

    # ---------------------------------------------------------- 3. manifest
    manifest = {
        "tool": "OTIS-PC",
        "format": 2,
        "created": time.strftime("%Y-%m-%d %H:%M:%S"),
        "what": what,
        "mode": mode,
        "note": (getattr(args, "note", "") or "").strip(),
        "device": {
            "serial": adb.serial or "",
            "model": adb.getprop("ro.product.model"),
            "device": adb.getprop("ro.product.device"),
            "sdk": adb.getprop("ro.build.version.sdk"),
        },
        "packages": [
            {"name": p, "uid": v.get("uid", 0), "paths": v.get("paths", []),
             "size_kb": v.get("size_kb", 0), "apk": apk_map.get(p, [])}
            for p, v in pkg_info.items()
        ],
        "profile": [t for t, _ in sel if t.startswith("system") or t.startswith("vendor")],
        "has_apk": bool(apk_map),
        "with_external": with_ext,
    }

    tmp_manifest = os.path.join(util.out_dir("tmp"), "manifest-%s.json"
                                % time.strftime("%Y%m%d-%H%M%S"))
    _write_manifest_local(manifest, tmp_manifest)
    try:
        adb.root_sh("mkdir -p %s && chmod 777 %s" % (STAGE, STAGE), timeout=120)
        adb.push(tmp_manifest, "%s/%s" % (STAGE, MANIFEST_NAME), timeout=120)
        adb.root_sh("chmod 644 %s/%s" % (STAGE, MANIFEST_NAME), timeout=60)
    except AdbError as e:
        log("  CANH BAO: khong push duoc manifest (%s) - archive se khong co manifest" % e)

    sel.append(("%s/%s" % (STAGE_REL, MANIFEST_NAME), "%s/%s" % (STAGE, MANIFEST_NAME)))

    # ---------------------------------------------------------- 4. nen
    names = []
    seen = set()
    for tar_name, _dev in sel:
        if tar_name in seen:
            continue
        seen.add(tar_name)
        names.append(tar_name)
    log("dang nen %d muc tren may..." % len(names))
    t0 = time.time()
    rc, out, err = adb.root_sh(
        "rm -f %s && cd / && tar czf %s %s" % (TAR_REMOTE, TAR_REMOTE,
                                               " ".join(sh_quote(n) for n in names)),
        timeout=timeout)
    if rc != 0:
        raise util.Abort("tar that bai (rc=%s): %s" % (rc, (out + err).strip()[:500]))
    tar_kb = _size_kb(adb, TAR_REMOTE)
    log("nen xong sau %ds, %s tren may" % (int(time.time() - t0),
                                           util.human_size(tar_kb * 1024)))

    # ---------------------------------------------------- 5. kiem tra tren may
    bad: List[str] = []
    rc, out, _ = adb.root_sh("cd / && tar tzf %s | wc -l" % TAR_REMOTE, timeout=600)
    try:
        n_remote = int((out or "0").strip().splitlines()[-1])
    except (ValueError, IndexError):
        n_remote = 0
    log("kiem tra archive tren may: %d muc" % n_remote)
    if n_remote <= 1:
        raise util.Abort("Archive tao ra rong (chi co %d muc) - dung lai, khong xoa gi "
                         "tren may. Kiem tra quyen doc /data." % n_remote)
    for pkg, info in pkg_info.items():
        if not info.get("paths"):
            bad.append(pkg)
            continue
        rc, out, _ = adb.root_sh(
            "cd / && tar tzf %s | grep -c %s" % (TAR_REMOTE, sh_quote(pkg)),
            timeout=600)
        try:
            n_pkg = int((out or "0").strip().splitlines()[-1])
        except (ValueError, IndexError):
            n_pkg = 0
        if n_pkg <= 0:
            bad.append(pkg)
            log("  LOI: %s khong co file nao trong archive" % pkg)
        else:
            log("  %-40s %d file trong archive" % (pkg, n_pkg))

    # ------------------------------------------------------------- 6. pull
    note = (getattr(args, "note", "") or "").strip()
    slug = re.sub(r"[^A-Za-z0-9_.-]+", "-", note)[:32].strip("-")
    name = "backup-%s-%s-%dpkg%s.tar.gz" % (
        time.strftime("%Y%m%d-%H%M%S"), what,
        len([p for p in pkg_info if pkg_info[p].get("paths")]),
        ("-" + slug) if slug else "")
    local = os.path.join(util.out_dir("backups"), name)
    log("dang keo ve PC...")
    if not adb.pull(TAR_REMOTE, local, timeout=timeout):
        raise util.Abort("pull that bai - file van con tren may: %s" % TAR_REMOTE)

    # ------------------------------------------------- 7. kiem tra tren PC
    try:
        lnames, ltotal = list_archive(local)
    except (tarfile.TarError, OSError) as e:
        raise util.Abort("Archive tren PC hong: %s" % e)
    log("kiem tra tren PC: %d muc, %s sau khi giai nen"
        % (len(lnames), util.human_size(ltotal)))
    crit = [n for n in lnames if n.endswith(MANIFEST_NAME)]
    if not crit:
        log("  CANH BAO: archive khong co manifest - restore se dung che do cu")

    # ------------------------------------------------------------ 8. report
    size = os.path.getsize(local)
    rep = local[:-7] + "-report.txt"
    with open(rep, "w", encoding="utf-8") as f:
        f.write("OTIS-PC backup - %s\n" % manifest["created"])
        f.write("file      : %s (%s)\n" % (local, util.human_size(size)))
        f.write("che do    : %s\n" % mode)
        f.write("pham vi   : %s\n" % what)
        if note:
            f.write("ghi chu   : %s\n" % note)
        f.write("thiet bi  : %s / %s (API %s)\n" % (
            manifest["device"]["model"], manifest["device"]["device"],
            manifest["device"]["sdk"]))
        if pkg_info:
            f.write("\n%-42s %10s %8s %6s %s\n" % ("package", "dung luong", "uid", "file", "apk"))
            for pkg, info in pkg_info.items():
                n = sum(1 for x in lnames if x.startswith("data/data/%s/" % pkg))
                f.write("%-42s %10s %8s %6d %s\n" % (
                    pkg, util.human_size(info.get("size_kb", 0) * 1024),
                    info.get("uid", 0), n,
                    ("%d file" % len(apk_map[pkg])) if pkg in apk_map else "-"))
        if bad:
            f.write("\nTHIEU DU LIEU: %s\n" % ", ".join(bad))
            f.write("Nguyen nhan thuong gap: app chua cai, sai ten package, "
                    "hoac /data dang ma hoa (chua root).\n")

    adb.root_sh("rm -f %s" % TAR_REMOTE, timeout=120)
    adb.root_sh("rm -rf %s" % STAGE, timeout=120)

    log("")
    log("XONG: %s (%s)" % (local, util.human_size(size)))
    log("bao cao: %s" % rep)
    if pkg_info:
        log("da backup: %s" % ", ".join(p for p in pkg_info if pkg_info[p].get("paths")))
    if bad:
        log("THIEU: %s  - xem report de biet ly do" % ", ".join(bad))
        return 1
    return 0


# ------------------------------------------------------------------ restore
def _clean_paths(adb: Adb, pkg: str, log) -> None:
    for rel in app_paths(pkg):
        if _exists(adb, "/" + rel):
            adb.root_sh("rm -rf %s" % sh_quote("/" + rel), timeout=600)
    log("  da xoa du lieu cu cua %s truoc khi ghi de" % pkg)


def _chown_restore(adb: Adb, pkg: str, uid: int, log) -> None:
    if not uid:
        return
    cmd = ("chown -R {u}:{u} /data/data/{p} /data/user_de/0/{p} 2>/dev/null; "
           "chmod 771 /data/data/{p} 2>/dev/null; "
           "chmod 700 /data/user_de/0/{p} 2>/dev/null; "
           "restorecon -R /data/data/{p} /data/user_de/0/{p} 2>/dev/null; true"
           ).format(u=uid, p=pkg)
    try:
        adb.root_sh(cmd, timeout=900)
    except AdbError as e:
        log("  CANH BAO: chown/restorecon loi: %s" % e)


def _install_from_stage(adb: Adb, pkg: str, log) -> bool:
    """Cai lai APK da nam trong stage sau khi giai nen archive."""
    try:
        rc, out, _ = adb.root_sh("ls -1 %s/apks/%s/*.apk 2>/dev/null" % (STAGE, pkg),
                                 timeout=60)
    except AdbError:
        return False
    files = [l.strip() for l in (out or "").splitlines() if l.strip().endswith(".apk")]
    if not files:
        return False
    cmd = ["install-multiple"] if len(files) > 1 else ["install"]
    cmd += ["-r", "-d", "-g"] + files
    try:
        _rc, out, err = adb.raw(cmd, timeout=1800)
    except AdbError as e:
        log("  cai lai APK loi: %s" % e)
        return False
    ok = "Success" in ((out or "") + (err or ""))
    log("  cai lai APK %-38s %s" % (pkg, "OK" if ok else ((out + err).strip()[:80])))
    return ok


def do_restore(args, log) -> int:
    adb = Adb(args.adb_path, serial=args.serial, log=log)
    adb.pick_one()
    src = args.file
    if not os.path.isfile(src):
        raise util.Abort("Khong thay file backup: %s" % src)
    manifest = read_manifest(src)
    names, total = list_archive(src)
    log("file: %s (%s)" % (os.path.basename(src), util.human_size(os.path.getsize(src))))

    only = _pkgs(args)
    if manifest:
        log("tao luc: %s | che do: %s | pham vi: %s"
            % (manifest.get("created"), manifest.get("mode"), manifest.get("what")))
        for p in manifest.get("packages") or []:
            log("  %-42s uid=%-6s %s%s" % (p["name"], p.get("uid", 0),
                                           util.human_size((p.get("size_kb") or 0) * 1024),
                                           "  +APK" if p.get("apk") else ""))
    else:
        log("archive khong co manifest (ban backup cu) - se giai nen toan bo vao /")

    if getattr(args, "list_only", False):
        for n in names[:200]:
            log("  " + n)
        log("... tong %d muc" % len(names))
        return 0

    has_system = any(n.startswith("system") or n.startswith(SYSROOT) or n.startswith("vendor")
                     for n in names)
    has_data = any(n.startswith("data/") and not n.startswith(STAGE_REL) for n in names)

    pkgs = [p["name"] for p in (manifest or {}).get("packages") or []]
    if only and pkgs:
        pkgs = [p for p in pkgs if p in only]
        if not pkgs:
            raise util.Abort("Khong co package nao trong archive khop --only %s"
                             % ",".join(only))

    # Restore = tra lai TAT CA nhung gi da backup: cau hinh may (build.prop, Utils)
    # + du lieu cac app da chon + APK. Mot file, mot lan chay.
    with_config = bool(getattr(args, "with_config", True))
    prefixes: List[str] = []
    if manifest:
        for p in manifest.get("packages") or []:
            if p["name"] in pkgs:
                prefixes += list(p.get("paths") or [])
        if with_config:
            prefixes += list(manifest.get("profile") or [])
        else:
            log("chay o che do CHI DU LIEU APP (--apps-only): bo qua build.prop + /system/Utils")
        if any(n.startswith(STAGE_REL) for n in names):
            prefixes.append(STAGE_REL)

    if with_config and has_system:
        _ensure_twrp(adb, getattr(args, "recovery_timeout", 300), log)
        adb.root_sh("mount -o rw /system 2>/dev/null; mount -o rw /vendor 2>/dev/null; true",
                    timeout=120)
        has_system = True
    else:
        has_system = False
        if has_data or prefixes:
            _data_access(adb, getattr(args, "recovery_timeout", 300), log)

    if not util.confirm("Ghi de du lieu hien tai tren may bang ban backup nay?",
                        token="RESTORE", assume_yes=getattr(args, "yes", False)):
        raise util.Abort("Da huy.")

    # Dang Android: phai dung app truoc khi ghi de data cua no.
    # (O TWRP khong can force-stop, nhung van phai xoa ban cu truoc khi giai nen.)
    if not adb.is_twrp():
        for pkg in pkgs:
            try:
                adb.shell("am force-stop %s" % pkg, timeout=60)
            except AdbError:
                pass
    if getattr(args, "clean", True) and pkgs:
        for pkg in pkgs:
            _clean_paths(adb, pkg, log)

    remote = "/data/local/tmp/otispc-restore.tar.gz"
    adb.push(src, remote, timeout=getattr(args, "timeout", 1800))
    log("dang giai nen tren may...")
    if prefixes:
        cmd = "cd / && tar xzf %s %s" % (remote,
                                         " ".join(sh_quote(p) for p in prefixes))
    else:
        cmd = "cd / && tar xzf %s" % remote
    rc, out, err = adb.root_sh(cmd, timeout=getattr(args, "timeout", 1800))
    if rc != 0:
        raise util.Abort("restore that bai (rc=%s): %s" % (rc, (out + err).strip()[:500]))

    # Tra lai chu so huu / nhan SELinux
    if pkgs:
        by_name = {p["name"]: p for p in (manifest or {}).get("packages") or []}
        for pkg in pkgs:
            _chown_restore(adb, pkg, int(by_name.get(pkg, {}).get("uid") or 0), log)
        log("da tra chu so huu + restorecon cho: %s" % ", ".join(pkgs))

    if has_system:
        try:
            adb.root_sh("chcon -R u:object_r:system_file:s0 /system/Utils 2>/dev/null; true",
                        timeout=300)
        except AdbError:
            pass

    # Cai lai APK neu co trong archive
    reinstalled = 0
    if pkgs and getattr(args, "reinstall", True) and manifest and manifest.get("has_apk"):
        if adb.is_twrp():
            log("can Android de cai APK -: reboot")
            adb.root_sh("reboot system", timeout=60)
            if apps_mod.wait_android(adb, getattr(args, "boot_timeout", 600), log):
                for pkg in pkgs:
                    if pkg in {p["name"] for p in manifest["packages"] if p.get("apk")}:
                        if _install_from_stage(adb, pkg, log):
                            reinstalled += 1
            else:
                log("  CANH BAO: khong boot duoc Android -: chua cai lai APK")
        else:
            for pkg in pkgs:
                if pkg in {p["name"] for p in manifest["packages"] if p.get("apk")}:
                    if _install_from_stage(adb, pkg, log):
                        reinstalled += 1

    adb.root_sh("rm -f %s ; rm -rf %s" % (remote, STAGE), timeout=120)
    parts = []
    if has_system:
        parts.append("cau hinh may")
    if pkgs:
        parts.append("%d app" % len(pkgs))
    if reinstalled:
        parts.append("cai lai %d APK" % reinstalled)
    log("restore xong: %s" % (", ".join(parts) if parts else "khong co gi"))
    if not getattr(args, "no_reboot", False):
        if has_system:
            log("reboot lai may de he thong doc lai build.prop")
            if adb.is_twrp():
                adb.root_sh("reboot system", timeout=60)
            else:
                adb.reboot("system")
    return 0


def do_wipe_app(args, log) -> int:
    adb = Adb(args.adb_path, serial=args.serial, log=log)
    adb.pick_one()
    pkgs = _pkgs(args)
    if not pkgs or any("." not in p for p in pkgs):
        raise util.Abort("Can --package, vi du: --package com.example.app (nhieu app thi cach nhau dau phay)")

    _data_access(adb, getattr(args, "recovery_timeout", 300), log)
    log("se xoa toan bo du lieu cua: %s (ke ca cookie/session)" % ", ".join(pkgs))
    if not util.confirm("Xoa du lieu %d app?" % len(pkgs), token="WIPE",
                        assume_yes=getattr(args, "yes", False)):
        raise util.Abort("Da huy.")

    for pkg in pkgs:
        cmd = ("rm -rf /sdcard/Android/data/{p} /data/data/{p} /data/user_de/0/{p} "
               "/data/user/0/{p} /data/misc/profiles/ref/{p} /data/misc/profiles/cur/0/{p} "
               "/data_mirror/ref_profiles/{p} /data_mirror/data_de/null/0/{p} "
               "/data_mirror/data_ce/null/0/{p} /data_mirror/cur_profiles/0/{p} "
               "/data/media/0/Android/data/{p} /data/media/0/Android/obb/{p}").format(p=pkg)
        rc, out, err = adb.root_sh(cmd, timeout=300)
        if rc != 0:
            raise util.Abort("Xoa %s that bai: %s" % (pkg, (out + err).strip()[:300]))
        adb.shell("pm clear %s" % pkg, timeout=180)
        rc, _, _ = adb.root_sh("test ! -e /data/data/%s" % pkg, timeout=30)
        log("  %-42s %s" % (pkg, "sach" if rc == 0 else "VAN CON -: xem lai"))
    return 0
