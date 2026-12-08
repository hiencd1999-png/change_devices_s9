#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Chay cung mot quy trinh tren NHIEU may cung luc (tuan tu tung may).

Cac to hop:
  change_all                  : doi profile
  backup_all                  : backup
  wipe_all                    : xoa du lieu app
  factory_all                 : factory reset
  restore_all                 : khoi phuc (xoay vong file backup neu co nhieu)
  backup_change_all           : backup -> doi profile
  change_factory_all          : doi profile -> factory
  backup_change_factory_all   : backup -> doi profile -> factory -> cai APK
"""
from __future__ import annotations

import copy
import os
from typing import List, Tuple

from . import apps as apps_mod
from . import backup as backup_mod
from . import changer, rom, util
from .adb import Adb, AdbError

Rows = List[Tuple[str, int]]


def pick_devices(args, log) -> List[str]:
    serials = getattr(args, "serials", None)
    if isinstance(serials, str):
        serials = [s.strip() for s in serials.split(",") if s.strip()]
    if serials:
        return list(serials)
    adb = Adb(args.adb_path, serial=None, log=log)
    return adb.ready_serials()


def _for(args, serial: str):
    ns = copy.copy(args)
    ns.serial = serial
    return ns


def _each(args, log, fn, name: str) -> int:
    serials = pick_devices(args, log)
    if not serials:
        raise util.Abort("Khong thay may nao san sang (bat USB debugging roi cam cap).")
    log("%s tren %d may: %s" % (name, len(serials), ", ".join(serials)))
    rows: Rows = []
    for i, s in enumerate(serials, 1):
        log("")
        log("=== [%d/%d] may %s ===" % (i, len(serials), s))
        try:
            rc = fn(_for(args, s), log) or 0
        except (util.Abort, AdbError) as e:
            log("LOI tren %s: %s" % (s, e))
            rc = 1
        except Exception as e:  # khong de 1 may hong lam dung ca loat
            log("LOI khong mong doi tren %s: %s" % (s, e))
            rc = 1
        rows.append((s, rc))
    ok = [r for r in rows if r[1] == 0]
    log("")
    log("=== KET QUA %s: %d/%d may OK ===" % (name, len(ok), len(rows)))
    for s, rc in rows:
        if rc:
            log("  LOI o may %s" % s)
    return 0 if len(ok) == len(rows) else 1


# -------------------------------------------------------------------- flows
def change_all(args, log) -> int:
    return _each(args, log, changer.run, "DOI PROFILE")


def backup_all(args, log) -> int:
    return _each(args, log, backup_mod.do_backup, "BACKUP")


def wipe_all(args, log) -> int:
    return _each(args, log, backup_mod.do_wipe_app, "WIPE APP")


def factory_all(args, log) -> int:
    return _each(args, log, rom.do_factory, "FACTORY RESET")


def restore_all(args, log) -> int:
    files = getattr(args, "files", None)
    if isinstance(files, str):
        files = [f.strip() for f in files.split(",") if f.strip()]
    files = files or [getattr(args, "file", "")]
    files = [f for f in files if f]
    if not files:
        raise util.Abort("Chua chon file backup (--file hoac --files a,b,c).")
    for f in files:
        if not os.path.isfile(f):
            raise util.Abort("Khong thay file backup: %s" % f)
    rotate = bool(getattr(args, "rotate", False))

    serials = pick_devices(args, log)
    if not serials:
        raise util.Abort("Khong thay may nao san sang.")
    log("restore tren %d may, %d file backup%s"
        % (len(serials), len(files), " (xoay vong)" if rotate and len(files) > 1 else ""))

    rows: Rows = []
    for i, s in enumerate(serials):
        f = files[i % len(files)] if rotate else files[0]
        log("")
        log("=== [%d/%d] may %s <- %s ===" % (i + 1, len(serials), s, os.path.basename(f)))
        ns = _for(args, s)
        ns.file = f
        try:
            rc = backup_mod.do_restore(ns, log) or 0
        except (util.Abort, AdbError) as e:
            log("LOI tren %s: %s" % (s, e))
            rc = 1
        rows.append((s, rc))
    ok = [r for r in rows if r[1] == 0]
    log("")
    log("=== KET QUA RESTORE: %d/%d may OK ===" % (len(ok), len(rows)))
    return 0 if len(ok) == len(rows) else 1


def backup_change_all(args, log) -> int:
    def flow(ns, _log):
        rc1 = backup_mod.do_backup(ns, _log) or 0
        if rc1 != 0:
            _log("backup loi -: bo qua doi profile tren may nay")
            return rc1
        return changer.run(ns, _log) or 0
    return _each(args, log, flow, "BACKUP + DOI PROFILE")


def change_factory_all(args, log) -> int:
    def flow(ns, _log):
        rc1 = changer.run(ns, _log) or 0
        if rc1 != 0:
            _log("doi profile loi -: bo qua factory tren may nay")
            return rc1
        return rom.do_factory(ns, _log) or 0
    return _each(args, log, flow, "DOI PROFILE + FACTORY")


def backup_change_factory_all(args, log) -> int:
    def flow(ns, _log):
        rc1 = backup_mod.do_backup(ns, _log) or 0
        if rc1 != 0:
            _log("backup loi -: dung tren may nay")
            return rc1
        rc2 = changer.run(ns, _log) or 0
        if rc2 != 0:
            _log("doi profile loi -: dung tren may nay")
            return rc2
        return rom.do_factory(ns, _log) or 0
    return _each(args, log, flow, "BACKUP + DOI PROFILE + FACTORY")


def proxy_all(args, log) -> int:
    return _each(args, log, apps_mod.do_proxy, "DAT PROXY")


def uninstall_all(args, log) -> int:
    return _each(args, log, apps_mod.do_uninstall, "GO APP")
