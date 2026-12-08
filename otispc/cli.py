#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""OTIS-PC - bo 2 tool chay tren PC cho Galaxy S9 (ROM + ROM).

    python -m otispc.cli doctor
    python -m otispc.cli flash  --rom data/rom/Pchanger.zip
    python -m otispc.cli change --model ss_a52 --country vn --carrier Viettel
    python -m otispc.cli verify
    python -m otispc.cli backup --what all --package com.example.app
    python -m otispc.cli restore --file out/backups/xxx.tar.gz
    python -m otispc.cli wipe-app --package com.example.app
"""
from __future__ import annotations

import argparse
import os
import sys

if __package__ in (None, ""):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from otispc import apps as apps_mod
    from otispc import batch
    from otispc import backup as backup_mod
    from otispc import changer, rom, util
    from otispc import rommerge as rommerge_mod
    from otispc.adb import Adb, AdbError, find_adb
    from otispc.profile import Catalog
else:
    from . import apps as apps_mod
    from . import batch
    from . import backup as backup_mod
    from . import changer, rom, util
    from . import rommerge as rommerge_mod
    from .adb import Adb, AdbError, find_adb
    from .profile import Catalog


def cmd_doctor(args, log) -> int:
    log("OTIS-PC doctor")
    log("thu muc tool : %s" % util.ROOT)
    try:
        adb_path = args.adb_path or find_adb(util.ROOT)
        log("adb          : %s" % adb_path)
    except AdbError as e:
        log("adb          : KHONG THAY - %s" % e)
        return 1
    adb = Adb(adb_path, serial=None, log=lambda m: None)
    rc, out, err = adb.raw(["version"], timeout=20)
    log("adb version  : %s" % out.strip().splitlines()[0] if out.strip() else "?")
    devs = adb.devices()
    log("thiet bi     : %s" % (devs if devs else "khong co"))
    if devs:
        adb.serial = (devs[0][0])
        try:
            if adb.is_twrp():
                log("dang o       : TWRP %s" % adb.getprop("ro.twrp.version"))
            else:
                log("dang o       : Android %s %s (API %s)" % (
                    adb.getprop("ro.product.brand"),
                    adb.getprop("ro.product.model"),
                    adb.getprop("ro.build.version.sdk")))
        except AdbError as e:
            log("khong doc duoc trang thai: %s" % e)

    roms = []
    rd = util.data_dir("rom")
    if os.path.isdir(rd):
        roms = [f for f in os.listdir(rd) if f.lower().endswith(".zip")]
    log("ROM trong data\\rom: %s" % (roms if roms else "chua co (dat file ZIP vao day)"))

    cat = Catalog(util.data_dir())
    log("catalog      : %d model, %d quoc gia" % (len(cat.models), len(cat.countries)))
    log("quoc gia     : %s" % ", ".join(sorted(cat.countries)))
    log("")
    lock = getattr(changer, "SOC_LOCK_DEFAULT", "exynos9810")
    log("khoa SoC     : %s  (model khac SoC se bi tu choi, co the --soc-lock none)" % lock)
    log("")
    strat = cat.strategy or {}
    log("chien luoc   : %s" % strat.get("mode", "?"))
    log("")
    log("model DUNG DUOC tren may nay (soc=%s):" % lock)
    names = cat.allowed_ids()
    for m in cat.models:
        if m["id"] not in names:
            continue
        nb = len(m.get("build_variants") or [])
        log("  %-14s %-10s %-14s %s  (%d build variant)"
            % (m["id"], m["brand"], m["model"], m["soc"], nb))
    others = [m["id"] for m in cat.models if m["id"] not in names]
    if others:
        log("model bi khoa  : %s" % ", ".join(others))
    total_var = sum(len(m.get("build_variants") or []) for m in cat.models
                    if m["id"] in names)
    log("")
    log("fingerprint bao ve duoc: %d build variant (ban that cua dong ROM custom)" % total_var)
    log("profile (serial/IMEI/MAC/SSAID/GPS/thoi gian cai): random vo han")
    return 0


def cmd_rom_merge(args, log) -> int:
    """Gop tang neo vao ROM (khong can may, khong can adb)."""
    rm = rommerge_mod
    mode = getattr(args, "mode", "kernel") or "kernel"

    if getattr(args, "inspect", False):
        info = rm.inspect_zip(args.rom)
        for k in ("file", "size", "entries", "kind", "writes", "inject_offset",
                  "merged", "days_current", "signature", "has_payload_bin",
                  "kernel_entry", "kernel_state", "kernel_days", "kernel_boot_id",
                  "kernel_flashes"):
            log("%-15s: %s" % (k, info.get(k)))
        kp = rm.kernel_plan(args.rom)
        log("kernel plan   : %s" % ("va duoc - 1 zip gom ROM + kernel" if kp["ok"]
                                    else "KHONG va duoc - %s" % kp["reason"]))
        if mode == "kernel":
            log("ket luan      : %s" % ("gop duoc (kernel)" if kp["ok"] else "KHONG gop duoc"))
            return 0 if kp["ok"] else 1
        try:
            rm._check_supported(info)
            log("ket luan      : gop duoc (lop lib)")
            return 0
        except util.Abort as e:
            log("ket luan      : KHONG gop duoc - %s" % e)
            return 1

    days = int(getattr(args, "days", 3))
    out = args.out
    if not out:
        base = os.path.splitext(os.path.basename(args.rom))[0]
        suffix = "-FULL.zip" if mode == "kernel" else "-MERGED.zip"
        out = os.path.join(os.path.dirname(os.path.abspath(args.rom)), base + suffix)
        log("khong co --out - ghi canh ROM goc: %s" % os.path.basename(out))
    log("che do: %s" % ("kernel (mot zip: ROM + neo kernel)" if mode == "kernel"
                       else "lop lib (LD_PRELOAD trong /system)"))
    log("so ngay may 'da chay': %d" % days)
    if mode == "kernel":
        res = rm.merge_kernel(args.rom, out, days=days,
                              boot_id=getattr(args, "boot_id", "") or "",
                              log=log,
                              verify=not getattr(args, "no_verify", False),
                              drop_signature=not getattr(args, "keep_signature", False),
                              overwrite=getattr(args, "overwrite", False))
    else:
        res = rm.merge(args.rom, out, days=days,
                       log=log,
                       verify=not getattr(args, "no_verify", False),
                       drop_signature=not getattr(args, "keep_signature", False),
                       overwrite=getattr(args, "overwrite", False))
    side = rm.write_sha_sidecar(res["out"])
    log("")
    log("ROM gop: %s (%s)" % (res["out"], util.human_size(res["size"])))
    log("sha256 : %s" % res["sha256"])
    log("file sha256 di kem: %s" % os.path.basename(side))
    log("")
    if res.get("mode") == "kernel":
        log("File nay = ROM + neo kernel trong 1 zip: flash TWRP (Install > chon zip),")
        log("xong reboot la co. Cac muc khac cua ROM giu nguyen tung byte.")
        log("boot_id co dinh: %s" % res.get("boot_id"))
        if res["dropped_signature"]:
            log("Luu y: da bo chu ky cu -> trong TWRP TAT 'Zip signature verification'.")
        return 0
    if res.get("kind") == "shell":
        log("Buoc tiep: file gop nay flash truc tiep trong TWRP (Install > chon zip),")
        log("hoac dua vao data\\rom roi chay 1-CAI-ROM (tab Cai ROM).")
        log("Neu goi ROM cua ban co script flash rieng khoa SHA256 cua ROM goc")
        log("(vi du goi HChanger co FLASH.cmd), no se bao 'SHA256 mismatch' -> flash TWRP.")
    else:
        log("Buoc tiep: dua file nay vao data\\rom roi chay 1-CAI-ROM (hoac tab Cai ROM).")
    log("Flash xong, reboot: moi tien trinh thay may da chay %d ngay." % days)
    if res["dropped_signature"]:
        log("Luu y: da bo chu ky cu -> trong TWRP TAT 'Zip signature verification'.")
    return 0


def _add(p, *args, **kw):
    """Them arg, bo qua neu da co (dung cho parser gop nhieu flow)."""
    name = args[0]
    if name in getattr(p, "_option_string_actions", {}):
        return
    p.add_argument(*args, **kw)


def _add_common(p):
    _add(p, "--yes", action="store_true")
    _add(p, "--recovery-timeout", type=int, default=300)
    _add(p, "--boot-timeout", type=int, default=900)
    _add(p, "--no-reboot", action="store_true")


def _add_change_args(p, with_verify=False):
    _add(p, "--model", default=None,
         help="id model: s9_g960f / s9_g960f_ds / s9_g960n (mac dinh: chon ngau nhien)")
    _add(p, "--country", default="vn", help="ma quoc gia (vn, th, id, ...)")
    _add(p, "--carrier", default=None, help="ten nha mang (Viettel, Mobifone, ...)")
    _add(p, "--seed", type=int, default=None, help="seed co dinh de sinh lai y het")
    _add(p, "--kernel", choices=("real", "profile"), default="real",
         help="real=giu kernel 4.9 cua S9 (an toan), profile=lay kernel theo model")
    _add(p, "--extra-hardware", action="store_true",
         help="ghi de them display/cpu/memory trong profile (khong khuyen nghi)")
    _add(p, "--soc-lock", choices=("exynos9810", "none"), default="exynos9810",
         help="chi cho model cung SoC voi may that (mac dinh exynos9810)")
    _add(p, "--force-model", action="store_true",
         help="bo qua khoa SoC (KHONG khuyen dung: 2 tang se noi lech nhau)")
    _add(p, "--no-reset-ssaid", action="store_true",
         help="khong xoa settings_ssaid.xml (giu nguyen Android ID)")
    _add(p, "--no-reset-perms", action="store_true",
         help="khong xoa runtime-permissions.xml")
    _add(p, "--no-reset-google", action="store_true",
         help="khong pm clear GMS (giu GAID / GSF ID)")
    _add(p, "--wipe-package", default=None,
         help="xoa data 1 hay nhieu app sau khi doi (vd com.a,com.b)")
    _add(p, "--install-dir", default=None,
         help="thu muc chua APK: cai lai toan bo app sau khi doi may xong")
    _add(p, "--uptime-s", type=int, default=0,
         help="base uptime giay (mac dinh 0 = khop /proc/uptime)")
    _add(p, "--anchor-days", type=int, default=0,
         help="khai may da chay N ngay (neo dong ho he thong ve moc nay)")
    _add(p, "--anchor-hours", type=int, default=0,
         help="cong them N gio vao moc neo (dung kem --anchor-days)")
    _add(p, "--anchor-boot", action="store_true",
         help="cai lop /proc tu chay lai moi lan boot (can root)")
    _add(p, "--brand", default="",
         help="chi chon model cua brand nay (vd samsung)")
    _add(p, "--model-like", default="",
         help="chi chon model co chuoi nay (vd SM-G960F)")
    _add(p, "--android", dest="os_major", type=int, default=0,
         help="chi chon build variant Android major nay (vd 12)")
    _add(p, "--phone-prefix", default="",
         help="co dinh dau so dien thoai, vd +84096[7] = 096 + 7 so ngau nhien")
    _add(p, "--dry-run", action="store_true", help="chi sinh profile, khong cham may")
    _add(p, "--apply-timeout", type=int, default=900)
    if with_verify:
        _add(p, "--verify-only", action="store_true", default=False,
             help="chi doc lai, khong ghi")
    else:
        _add(p, "--verify-only", action="store_true", default=False,
             help="chi doc lai, khong ghi")


def _add_backup_args(p):
    _add(p, "--what", choices=("all", "profile", "app", "data"), default="all")
    _add(p, "--package", default="", help="1 hoac nhieu package, cach nhau dau phay")
    _add(p, "--packages", default=None,
         help="danh sach package (cach nhau dau phay) - uu tien hon --package")
    _add(p, "--all-apps", action="store_true",
         help="backup tat ca app cua nguoi dung (pm list packages -3)")
    _add(p, "--no-apk", action="store_true",
         help="khong kem APK (nhanh hon, nhung restore khong cai lai duoc)")
    _add(p, "--with-external", action="store_true",
         help="kem ca /sdcard/Android/data + obb (thuong rat nang)")
    _add(p, "--note", default="", help="ghi chu cho ban backup (luu trong manifest)")
    _add(p, "--timeout", type=int, default=1800)


def _add_restore_args(p):
    _add(p, "--file", default="", help="file backup .tar.gz")
    _add(p, "--only", default=None, help="chi khoi phuc cac package nay")
    _add(p, "--packages", default=None, help="giong --only")
    _add(p, "--list", dest="list_only", action="store_true",
         help="chi liet ke noi dung archive, khong ghi gi")
    _add(p, "--no-clean", dest="clean", action="store_false",
         help="khong xoa du lieu cu truoc khi ghi de")
    _add(p, "--no-reinstall", dest="reinstall", action="store_false",
         help="khong cai lai APK co trong archive")
    _add(p, "--apps-only", dest="with_config", action="store_false",
         help="chi khoi phuc du lieu app + APK (bo qua cau hinh may)")
    _add(p, "--with-profile", dest="with_config", action="store_true",
         help="(mac dinh) khoi phuc TAT CA: cau hinh may + du lieu app - can TWRP")
    _add(p, "--timeout", type=int, default=1800)
    p.set_defaults(clean=True, reinstall=True, list_only=False, with_config=True)


def _add_factory_args(p):
    _add(p, "--install-dir", default=None,
         help="folder APK: cai lai app ngay sau khi factory xong")


def _add_proxy_args(p):
    _add(p, "--proxy", default="", help="host:port (khong user/pass)")
    _add(p, "--clear", action="store_true", help="xoa proxy dang dat")


def _add_pkg_list(p):
    _add(p, "--package", default="")
    _add(p, "--packages", default=None, help="nhieu package, cach nhau dau phay")


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="OTIS-PC",
        description="Cai ROM, doi profile may, backup/restore, cai APK - tat ca qua ADB.")
    p.add_argument("--serial", default=None, help="serial may (mac dinh: tu chon neu chi co 1)")
    p.add_argument("--serials", default=None,
                   help="danh sach serial cho che do nhieu may (cach nhau dau phay)")
    p.add_argument("--adb", dest="adb_path", default=None, help="duong dan adb.exe")

    sub = p.add_subparsers(dest="cmd")

    d = sub.add_parser("doctor", help="kiem tra moi truong")
    d.set_defaults(func=cmd_doctor)

    f = sub.add_parser("flash", help="TOOL 1 - cai ROM")
    f.add_argument("--rom", default=None, help="file zip ROM (mac dinh: data/rom/*.zip)")
    f.add_argument("--sha", default=None, help="sha256 mong doi (mac dinh: doc file .sha256)")
    f.add_argument("--format", action="store_true", help="format data truoc khi cai (xoa het)")
    _add_common(f)
    f.add_argument("--install-timeout", type=int, default=1800)
    f.set_defaults(func=rom.run)

    mm = sub.add_parser("rom-merge", help="gop tang neo (anchor) vao file ROM -> 1 zip")
    mm.add_argument("--rom", required=True, help="file zip ROM goc")
    mm.add_argument("--out", default=None, help="file zip ROM ra (mac dinh: <ten>-MERGED.zip)")
    mm.add_argument("--days", type=int, default=3,
                    help="so ngay 'may da chay' mac dinh (0..400, mac dinh 3)")
    mm.add_argument("--overwrite", action="store_true", help="ghi de file ra neu da co")
    mm.add_argument("--keep-signature", action="store_true",
                    help="giu META-INF chu ky cu (mac dinh: bo, vi sua zip la chu ky sai)")
    mm.add_argument("--no-verify", action="store_true", help="khong doi chieu lai sau khi gop")
    mm.add_argument("--inspect", action="store_true", help="chi xem ROM co gop duoc khong")
    mm.add_argument("--mode", choices=("kernel", "lib"), default="kernel",
                    help="kernel = thay boot.img da va (1 zip, mac dinh); "
                         "lib = chen lop LD_PRELOAD vao /system")
    mm.add_argument("--boot-id", default="", help="UUID boot_id co dinh (mac dinh: tu sinh/giu cu)")
    mm.set_defaults(func=cmd_rom_merge)

    c = sub.add_parser("change", help="TOOL 2 - doi profile")
    _add_change_args(c, with_verify=True)
    _add_common(c)
    c.set_defaults(func=changer.run)

    v = sub.add_parser("verify", help="doc lai profile dang ap tren may")
    _add_change_args(v, with_verify=True)
    _add_common(v)
    v.set_defaults(func=changer.run, verify_only=True)

    b = sub.add_parser("backup", help="backup cau hinh may + du lieu app (1 file)")
    _add_backup_args(b)
    _add_common(b)
    b.set_defaults(func=backup_mod.do_backup)

    r = sub.add_parser("restore", help="khoi phuc TAT CA tu file backup")
    _add_restore_args(r)
    _add_common(r)
    r.set_defaults(func=backup_mod.do_restore)

    w = sub.add_parser("wipe-app", help="xoa sach du lieu 1/nhieu app (giu app)")
    _add_pkg_list(w)
    _add_common(w)
    w.set_defaults(func=backup_mod.do_wipe_app)

    u = sub.add_parser("uninstall", help="go app ra khoi may (xoa ca app + du lieu)")
    _add_pkg_list(u)
    _add_common(u)
    u.set_defaults(func=apps_mod.do_uninstall)

    i = sub.add_parser("install", help="cai APK tu thu muc tren PC")
    i.add_argument("path", help="thu muc chua APK (hoac 1 file .apk/.xapk/.apks)")
    i.add_argument("--no-downgrade", action="store_true", help="khong cho cai ban thap hon")
    i.add_argument("--no-grant", action="store_true", help="khong tu cap quyen runtime")
    i.add_argument("--uninstall-first", action="store_true",
                   help="neu loi chu ky thi go ban cu roi cai lai")
    i.add_argument("--dry-run", action="store_true", help="chi liet ke, khong cai")
    _add_common(i)
    i.set_defaults(func=apps_mod.do_install)

    fa = sub.add_parser("apps", help="liet ke package dang cai tren may")
    fa.add_argument("--all-packages", action="store_true", help="ca app he thong")
    _add_common(fa)
    fa.set_defaults(func=apps_mod.do_list)

    fac = sub.add_parser("factory", help="factory reset (xoa sach /data trong TWRP)")
    _add_factory_args(fac)
    _add_common(fac)
    fac.set_defaults(func=rom.do_factory)

    px = sub.add_parser("proxy", help="dat / xoa proxy he thong")
    _add_proxy_args(px)
    _add_common(px)
    px.set_defaults(func=apps_mod.do_proxy)

    # ---------------------------------------------------------- nhieu may
    ca = sub.add_parser("change-all", help="NHIEU MAY: doi profile tat ca")
    _add_change_args(ca)
    _add_common(ca)
    ca.set_defaults(func=batch.change_all)

    ba = sub.add_parser("backup-all", help="NHIEU MAY: backup tat ca")
    _add_backup_args(ba)
    _add_common(ba)
    ba.set_defaults(func=batch.backup_all)

    wa = sub.add_parser("wipe-all", help="NHIEU MAY: wipe app")
    _add_pkg_list(wa)
    _add_common(wa)
    wa.set_defaults(func=batch.wipe_all)

    faa = sub.add_parser("factory-all", help="NHIEU MAY: factory reset")
    _add_factory_args(faa)
    _add_common(faa)
    faa.set_defaults(func=batch.factory_all)

    ra = sub.add_parser("restore-all", help="NHIEU MAY: restore (xoay vong file neu co)")
    _add_restore_args(ra)
    ra.add_argument("--files", default=None, help="nhieu file backup, cach nhau dau phay")
    ra.add_argument("--rotate", action="store_true",
                    help="xoay vong file: may 1 <- file 1, may 2 <- file 2 ...")
    _add_common(ra)
    ra.set_defaults(func=batch.restore_all)

    bca = sub.add_parser("backup-change-all", help="NHIEU MAY: backup roi doi profile")
    _add_change_args(bca)
    _add_backup_args(bca)
    _add_common(bca)
    bca.set_defaults(func=batch.backup_change_all)

    cfa = sub.add_parser("change-factory-all", help="NHIEU MAY: doi profile roi factory")
    _add_change_args(cfa)
    _add_factory_args(cfa)
    _add_common(cfa)
    cfa.set_defaults(func=batch.change_factory_all)

    bcfa = sub.add_parser("backup-change-factory-all",
                          help="NHIEU MAY: backup -> doi profile -> factory")
    _add_change_args(bcfa)
    _add_backup_args(bcfa)
    _add_factory_args(bcfa)
    _add_common(bcfa)
    bcfa.set_defaults(func=batch.backup_change_factory_all)

    pxa = sub.add_parser("proxy-all", help="NHIEU MAY: dat / xoa proxy")
    _add_proxy_args(pxa)
    _add_common(pxa)
    pxa.set_defaults(func=batch.proxy_all)

    ua = sub.add_parser("uninstall-all", help="NHIEU MAY: go app")
    _add_pkg_list(ua)
    _add_common(ua)
    ua.set_defaults(func=batch.uninstall_all)

    return p


def main(argv=None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if not getattr(args, "cmd", None):
        parser.print_help()
        return 0

    log = util.Log(args.cmd)
    NEEDS_ADB = {"doctor", "flash", "change", "verify", "backup", "restore",
                 "wipe-app", "uninstall", "install", "apps", "factory", "proxy",
                 "change-all", "backup-all", "wipe-all", "factory-all",
                 "restore-all", "backup-change-all", "change-factory-all",
                 "backup-change-factory-all", "proxy-all", "uninstall-all"}
    try:
        args.adb_path = args.adb_path or find_adb(util.ROOT)
    except AdbError as e:
        # dry-run va cac lenh thuan PC (rom-merge) khong can adb
        if getattr(args, "dry_run", False) or args.cmd not in NEEDS_ADB:
            log("canh bao: %s" % e)
            args.adb_path = None
        else:
            log(str(e))
            return 1

    try:
        return args.func(args, log)
    except util.Abort as e:
        log("")
        log("DUNG: %s" % e)
        return 1
    except AdbError as e:
        log("")
        log("LOI ADB: %s" % e)
        return 1
    except KeyboardInterrupt:
        log("")
        log("Da dung theo yeu cau.")
        return 130
    finally:
        log.close()


if __name__ == "__main__":
    sys.exit(main())
