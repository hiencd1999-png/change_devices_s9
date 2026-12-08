#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Gop tang neo thoi gian (time anchor) vao file ZIP ROM.

Muc tieu: flash MOT lan la co ca ROM lan tang neo, khong phai flash goi phu.

Cach lam: khong dung lai image. Chi chen mot doan lenh edify vao CUOI
META-INF/com/google/android/updater-script (sau khi ROM ghi xong /system,
khong buoc nao cua ROM chay sau do de ghi de), roi them payload vao zip:

    otis/install.sh           script chay trong recovery
    otis/libtime_anchor.so    thu vien hook arm64

Doan chen:
    package_extract_file("otis/install.sh", "/tmp/otis_install.sh")
    package_extract_file("otis/libtime_anchor.so", "/tmp/otis_lib.so")
    set_perm(0, 0, 0755, "/tmp/otis_install.sh")
    run_program("/sbin/sh", "/tmp/otis_install.sh", "<so_ngay>")

Payload tu mount /system, ghi lib + conf + script doi moc, chen LD_PRELOAD vao
init.zygote*.rc. Loi bat ky buoc nao -> rollback, ROM giu nguyen ban goc va
van boot binh thuong.

Khong ho tro: ROM dang payload.bin (A/B OTA), ROM co updater-script kieu shell.
"""
from __future__ import annotations

import hashlib
import os
import re
import shutil
import time
import zipfile
from typing import Dict, List, Optional, Tuple

from . import util

PAYLOAD_DIR = "otis"
LIB_NAME = "libtime_anchor.so"
SH_NAME = "install.sh"
INFO_NAME = "merge-info.txt"

BEGIN_MARK = "# --- OTIS MERGE BEGIN ---"
END_MARK = "# --- OTIS MERGE END ---"
SHELL_BEGIN = "# --- OTIS ANCHOR BEGIN ---"
SHELL_END = "# --- OTIS ANCHOR END ---"
ANCHOR_SH = "install-anchor.sh"
SET_SH = "set_anchor.sh"
ANCHOR_TXT = "ANCHOR.txt"
UB_NAME = "META-INF/com/google/android/update-binary"
SIG_FILES = ("META-INF/CERT.RSA", "META-INF/CERT.SF", "META-INF/MANIFEST.MF")

# ten file/partition duoc coi la "system" (khong tinh system_ext)
_SYSTEM_TOKENS = {
    "system", "system_a", "system_b",
    "system.img", "system.new.dat", "system.new.dat.br",
    "system.transfer.list", "system.patch.dat",
}


class MergeError(util.Abort):
    pass


# ------------------------------------------------------------------ payload
def payload_anchor_script() -> str:
    p = util.res_path("rom", "payload", ANCHOR_SH)
    with open(p, "r", encoding="utf-8") as f:
        return f.read()


def payload_set_script() -> str:
    p = util.res_path("rom", "files", SET_SH)
    with open(p, "r", encoding="utf-8") as f:
        return f.read()


def payload_script() -> str:
    p = util.res_path("rom", "payload", "install.sh")
    if not os.path.isfile(p):
        raise MergeError("Thieu payload: %s" % p)
    with open(p, "r", encoding="utf-8", newline="\n") as f:
        return f.read()


def payload_lib() -> bytes:
    for rel in (os.path.join("native", LIB_NAME),
                os.path.join("rom", "files", LIB_NAME),
                os.path.join(PAYLOAD_DIR, "payload", LIB_NAME)):
        p = util.res_path(rel)
        if os.path.isfile(p):
            with open(p, "rb") as f:
                return f.read()
    raise MergeError("Thieu %s trong goi tool (native/%s)" % (LIB_NAME, LIB_NAME))


# ----------------------------------------------------------- edify scanning
def _quoted(text: str) -> List[str]:
    return re.findall(r'"((?:[^"\\]|\\.)*)"', text)


def _is_system_write(fn: str, args: str) -> bool:
    if fn == "block_image_update":
        names = [os.path.basename(t.rstrip("/")) for t in _quoted(args)]
        return any(n in _SYSTEM_TOKENS for n in names)
    if fn == "package_extract_dir":
        names = _quoted(args)
        if not names:
            return False
        src = names[0].strip("./")
        dst = names[1] if len(names) > 1 else ""
        return src == "system" or dst.rstrip("/") == "/system"
    if fn == "package_extract_file":
        names = _quoted(args)
        return bool(names) and os.path.basename(names[0]) in ("system.img",)
    return False


_CALL_RE = re.compile(
    r'\b(block_image_update|package_extract_dir|package_extract_file|write_raw_image)\s*\(')


def _call_spans(script: str) -> List[Tuple[str, int, int, str]]:
    """Tra ve (ten ham, bat dau, ket thuc, args) cho moi loi goi."""
    out: List[Tuple[str, int, int, str]] = []
    for m in _CALL_RE.finditer(script):
        fn = m.group(1)
        i = m.end() - 1          # vi tri '('
        depth = 0
        in_str = False
        esc = False
        end = None
        j = i
        while j < len(script):
            ch = script[j]
            if in_str:
                if esc:
                    esc = False
                elif ch == "\\":
                    esc = True
                elif ch == '"':
                    in_str = False
            else:
                if ch == '"':
                    in_str = True
                elif ch == "(":
                    depth += 1
                elif ch == ")":
                    depth -= 1
                    if depth == 0:
                        end = j
                        break
            j += 1
        if end is None:
            continue
        k = end + 1
        while k < len(script):
            ch = script[k]
            if ch == "(":
                depth += 1
            elif ch == ")":
                depth -= 1
            elif ch == ";" and depth <= 0:
                break
            k += 1
        stop = min(k + 1, len(script)) if k < len(script) else len(script)
        args = script[i + 1:end]
        out.append((fn, m.start(), stop, args))
    return out


def system_write_spans(script: str) -> List[Tuple[int, int]]:
    return sorted((s, e) for fn, s, e, args in _call_spans(script)
                  if _is_system_write(fn, args))


# ------------------------------------------------------------------ inspect
def _inspect_base(rom: str) -> Dict[str, object]:
    """Doc ROM va tra ve thong tin: loai ROM, diem chen, dau hieu rui ro."""
    if not os.path.isfile(rom):
        raise MergeError("Khong thay file ROM: %s" % rom)
    try:
        zf = zipfile.ZipFile(rom)
    except zipfile.BadZipFile:
        raise MergeError("File khong phai ZIP hop le: %s" % rom)

    with zf:
        names = zf.namelist()
        low = {n.lower(): n for n in names}
        info: Dict[str, object] = {
            "file": rom,
            "size": os.path.getsize(rom),
            "entries": len(names),
            "merged": (PAYLOAD_DIR + "/" + SH_NAME) in low or
                      (PAYLOAD_DIR + "/" + ANCHOR_SH) in low,
            "has_payload_bin": "payload.bin" in low or "payload_properties.txt" in low,
            "signature": [n for n in ("META-INF/CERT.RSA", "META-INF/CERT.SF",
                                      "META-INF/MANIFEST.MF") if n in low],
            "kind": "unknown",
            "writes": 0,
            "inject_offset": None,
            "days_current": None,
            "has_boot_img": "boot.img" in low or "boot.img.br" in low,
        }

        script_name = "META-INF/com/google/android/updater-script"
        if script_name not in names:
            info["kind"] = "no-updater-script"
            return info
        script = zf.read(script_name).decode("utf-8", "replace")
        info["script_bytes"] = len(script)

        if BEGIN_MARK in script:
            m = re.search(r'run_program\(\s*"/sbin/sh"\s*,\s*"/tmp/otis_install\.sh"\s*,\s*"(\d+)"',
                          script)
            info["days_current"] = int(m.group(1)) if m else None

        spans = system_write_spans(script)
        info["writes"] = len(spans)
        if spans:
            info["inject_offset"] = len(script)
        # phan loai
        has_block = any(n.endswith("system.new.dat.br") or n.endswith("system.new.dat")
                        for n in names)
        has_tree = any(n.startswith("system/") for n in names)
        if has_block:
            info["kind"] = "block"
        elif has_tree:
            info["kind"] = "file"
        elif "system.img" in low:
            info["kind"] = "raw-image"
        else:
            info["kind"] = "unknown"
        if any("updater-script-shell" == n for n in ()):
            info["kind"] = "shell"

        if UB_NAME in names:
            raw_ub = zf.read(UB_NAME)
            head = raw_ub[:512].decode("utf-8", "replace")
            if head.startswith("#!/") and "update-binary" not in head and "edify" not in head:
                # ROM dung update-binary kieu shell (tu giai nen ZIP roi tu mount)
                info["kind"] = "shell"
                ub_txt = raw_ub.decode("utf-8", "replace")
                if SHELL_BEGIN in ub_txt:
                    m = re.search(r'install-anchor\.sh"\s+"\$OTIS_SYS"\s+"(\d+)"', ub_txt)
                    info["days_current"] = int(m.group(1)) if m else None
                    info["shell_inject"] = len(ub_txt)
                else:
                    off = _shell_inject_offset(ub_txt)
                    info["shell_inject"] = off
                    info["writes"] = 1 if off is not None else 0
        return info


def inspect_zip(rom: str) -> Dict[str, object]:
    """Nhu _inspect_base + thong tin boot.img (kernel da va chua, may ngay)."""
    from . import kpatcher as kp

    info = _inspect_base(rom)
    info.setdefault("kernel_entry", None)
    info.setdefault("kernel_state", None)
    info.setdefault("kernel_days", None)
    info.setdefault("kernel_boot_id", None)
    info.setdefault("kernel_flashes", False)
    if not os.path.isfile(rom):
        return info
    try:
        with zipfile.ZipFile(rom) as zf:
            names = zf.namelist()
            entry = _kernel_entry(names)
            if entry is None:
                return info
            info["kernel_entry"] = entry
            info["kernel_flashes"] = _rom_writes_boot(zf, names)
            boot = zf.read(entry)
    except Exception:
        return info
    try:
        cur = kp.read_params(boot)
    except Exception:
        return info
    info["kernel_state"] = cur["state"]
    info["kernel_days"] = cur["days"]
    info["kernel_boot_id"] = cur["boot_id"]
    return info


def _check_supported(info: Dict[str, object]) -> None:
    if info["merged"]:
        raise MergeError("ROM nay da duoc gop tu truoc. Chon file ROM goc, khong gop chong.")
    if info["has_payload_bin"]:
        raise MergeError(
            "ROM kieu A/B (co payload.bin) - khong chen duoc vao updater-script.\n"
            "ROM cho S9 phai la kieu TWRP/edify (co system.new.dat.br hoac thu muc system/).")
    if info["kind"] == "no-updater-script":
        raise MergeError(
            "ZIP nay khong co META-INF/com/google/android/updater-script - khong phai ROM flash duoc.")
    if info["kind"] == "shell":
        if not info.get("shell_inject"):
            raise MergeError(
                "ROM nay cai bang shell trong update-binary, nhung khong tim thay diem chen\n"
                "(khong thay buoc 'sync' truoc khi umount /system). Gui tao file nay de xem tay.")
        return
    if int(info["writes"] or 0) == 0:
        raise MergeError(
            "Khong tim thay cau lenh ghi /system trong updater-script.\n"
            "Khong doan bua duoc - gui tao file nay de xem tay.")


# -------------------------------------------------------------------- merge
def _inject_block(days: int, nl: str = "\n") -> str:
    lines = [
        BEGIN_MARK,
        'ui_print("-----------------------------------------");',
        'ui_print("OTIS: cai tang neo thoi gian (time anchor)...");',
        'package_extract_file("otis/install.sh", "/tmp/otis_install.sh");',
        'package_extract_file("otis/libtime_anchor.so", "/tmp/otis_lib.so");',
        'set_perm(0, 0, 0755, "/tmp/otis_install.sh");',
        'run_program("/sbin/sh", "/tmp/otis_install.sh", "%d");' % int(days),
        'ui_print("OTIS: xong - chi tiet trong recovery.log");',
        END_MARK,
    ]
    return nl.join(lines) + nl


def _insert(script: str, offset: int, block: str) -> str:
    nl = "\r\n" if "\r\n" in script else "\n"
    block = block.replace("\n", nl) if nl == "\r\n" else block
    head = script[:offset]
    tail = script[offset:]
    if head and not head.endswith(("\n", "\r")):
        head += nl
    return head + block + tail


def _shell_inject_offset(text: str) -> Optional[int]:
    """Tim vi tri chen trong update-binary kieu shell.

    Chen ngay SAU buoc 'sync' cuoi cung ma truoc do /system van con mount ro
    (tuc la truoc 'umount ...'). Neu khong thay 'sync' thi chen truoc 'exit 0'.
    """
    lines = text.splitlines(keepends=True)
    stop = len(lines)
    for i, l in enumerate(lines):
        st = l.strip()
        if st.startswith("umount") and ("SMNT" in st or "SYSTEM" in st):
            stop = i
            break
    pos = 0
    offsets = []
    for l in lines:
        offsets.append(pos)
        pos += len(l)
    for i in range(stop - 1, -1, -1):
        if lines[i].strip() == "sync":
            return offsets[i] + len(lines[i])
    for i in range(len(lines) - 1, -1, -1):
        if lines[i].strip() in ("exit 0", "exit"):
            return offsets[i]
    return None


def _shell_block(days: int, nl: str = "\n") -> str:
    lines = [
        SHELL_BEGIN,
        'ui "OTIS: tang neo thoi gian (time anchor)"',
        "unzip -o \"$ZIP\" 'otis/*' -d \"$WORK\" >/dev/null 2>&1 || true",
        'OTIS_SYS="$SMNT/system"',
        '[ -f "$OTIS_SYS/build.prop" ] || OTIS_SYS="$SMNT"',
        'if [ -f "$WORK/otis/%s" ] && [ -f "$OTIS_SYS/build.prop" ]; then' % ANCHOR_SH,
        '    sh "$WORK/otis/%s" "$OTIS_SYS" "%d" || ui "OTIS: anchor loi - ROM van binh thuong"'
        % (ANCHOR_SH, int(days)),
        "else",
        '    ui "OTIS: bo qua anchor (thieu file hoac /system chua mount)"',
        "fi",
        SHELL_END,
    ]
    return nl.join(lines) + nl


def merge(rom: str, out: str, days: int = 3, log=lambda m: None,
          verify: bool = True, drop_signature: bool = True,
          overwrite: bool = False) -> Dict[str, object]:
    info = inspect_zip(rom)
    _check_supported(info)
    if days < 0 or days > 400:
        raise MergeError("So ngay phai trong 0..400.")
    if os.path.abspath(rom) == os.path.abspath(out):
        raise MergeError("File ra trung file vao - dat ten khac.")
    if os.path.exists(out) and not overwrite:
        raise MergeError("File ra da ton tai: %s (dung --overwrite de ghi de)" % out)

    is_shell = (info["kind"] == "shell")
    log("ROM vao : %s (%s, %d muc)" % (os.path.basename(rom),
                                       util.human_size(int(info["size"])), info["entries"]))
    log("kieu ROM: %s%s" % (info["kind"],
                            " (update-binary kieu shell)" if is_shell else ""))

    payload_so = payload_lib()
    log("dang tinh sha256 ROM goc...")
    src_sha = util.sha256_file(rom)

    if is_shell:
        anchor_sh = payload_anchor_script().encode("utf-8")
        set_sh = payload_set_script().encode("utf-8")
        info_txt = (
            "OTIS merged ROM (shell installer)\n"
            "source  : %s\n"
            "source_sha256: %s\n"
            "created : %s\n"
            "days    : %d\n"
            "payload : otis/%s (%d byte), otis/%s, otis/%s (%d byte)\n"
        ) % (os.path.basename(rom), src_sha, time.strftime("%Y-%m-%d %H:%M:%S"),
             days, ANCHOR_SH, len(anchor_sh), SET_SH, LIB_NAME, len(payload_so))
    else:
        payload_sh = payload_script().encode("utf-8")
        info_txt = (
            "OTIS merged ROM\n"
            "source  : %s\n"
            "source_sha256: %s\n"
            "created : %s\n"
            "days    : %d\n"
            "payload : otis/install.sh (%d byte), otis/libtime_anchor.so (%d byte)\n"
        ) % (os.path.basename(rom), src_sha, time.strftime("%Y-%m-%d %H:%M:%S"),
             days, len(payload_sh), len(payload_so))

    with zipfile.ZipFile(rom) as zf:
        if is_shell:
            script_name = UB_NAME
            script_txt = zf.read(script_name).decode("utf-8", "replace")
            offset = int(info["shell_inject"])
            new_script = _insert(script_txt, offset, _shell_block(days)).encode("utf-8")
            log("chen vao update-binary: ngay sau buoc 'sync', truoc khi umount /system")
            extra: List[Tuple[str, bytes, int]] = [
                (PAYLOAD_DIR + "/", b"", 0o40755),
                (PAYLOAD_DIR + "/" + ANCHOR_SH, anchor_sh, 0o100755),
                (PAYLOAD_DIR + "/" + SET_SH, set_sh, 0o100755),
                (PAYLOAD_DIR + "/" + LIB_NAME, payload_so, 0o100644),
                (PAYLOAD_DIR + "/" + ANCHOR_TXT, info_txt.encode("utf-8"), 0o100644),
            ]
        else:
            script_name = "META-INF/com/google/android/updater-script"
            script_txt = zf.read(script_name).decode("utf-8", "replace")
            spans = system_write_spans(script_txt)
            # chen o CUOI script: khong buoc nao cua ROM chay sau do ghi de len
            offset = len(script_txt)
            new_script = _insert(script_txt, offset,
                                 _inject_block(days)).encode("utf-8")
            log("chen o cuoi updater-script (sau toan bo %d buoc cua ROM)" % len(spans))
            extra = [
                (PAYLOAD_DIR + "/", b"", 0o40755),
                (PAYLOAD_DIR + "/" + SH_NAME, payload_sh, 0o100755),
                (PAYLOAD_DIR + "/" + LIB_NAME, payload_so, 0o100644),
                (PAYLOAD_DIR + "/" + INFO_NAME, info_txt.encode("utf-8"), 0o100644),
            ]

        dropped = set()
        if drop_signature and info["signature"]:
            dropped = set(info["signature"])
            log("bo chu ky cu (%s) - chu ky cu khong con dung sau khi sua"
                % ", ".join(sorted(dropped)))

        tmp = out + ".part"
        os.makedirs(os.path.dirname(os.path.abspath(out)) or ".", exist_ok=True)
        t0 = time.time()
        total = 0
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED, allowZip64=True) as zo:
            pending = list(extra)
            wrote_extra = False
            for zi in zf.infolist():
                name = zi.filename
                if name in dropped:
                    continue
                if not wrote_extra and not name.startswith("META-INF/"):
                    _write_extra(zo, pending)
                    wrote_extra = True
                if name == script_name:
                    _write_bytes(zo, zi, new_script)
                else:
                    _copy_entry(zf, zi, zo, log, lambda done: None)
                total += zi.file_size
            if not wrote_extra:
                _write_extra(zo, pending)
        os.replace(tmp, out)

    size = os.path.getsize(out)
    saved = max(0, 100 - int(size * 100 / max(total, 1)))
    log("xong trong %.0fs: %s (%s, giam %d%% so voi du lieu goc)"
        % (time.time() - t0, os.path.basename(out), util.human_size(size), saved))

    res = {
        "out": out, "size": size, "days": days,
        "sha256": util.sha256_file(out),
        "kind": info["kind"], "inject_offset": offset,
        "dropped_signature": sorted(dropped),
    }
    if verify:
        if is_shell:
            _verify_shell(rom, out, new_script, dropped, payload_so,
                          anchor_sh, set_sh, log)
        else:
            _verify(rom, out, new_script, dropped, log)
    return res


def _write_bytes(zo: zipfile.ZipFile, zi: zipfile.ZipInfo, data: bytes) -> None:
    ni = zipfile.ZipInfo(zi.filename, zi.date_time)
    ni.compress_type = zi.compress_type
    ni.external_attr = zi.external_attr
    ni.create_system = zi.create_system
    ni.internal_attr = zi.internal_attr
    zo.writestr(ni, data)


def _write_extra(zo: zipfile.ZipFile, items) -> None:
    for name, data, mode in items:
        ni = zipfile.ZipInfo(name, time.localtime()[:6])
        ni.compress_type = zipfile.ZIP_DEFLATED
        ni.external_attr = ((0o40755 if name.endswith("/") else mode) << 16)
        ni.create_system = 3
        zo.writestr(ni, data)


def _copy_entry(zf: zipfile.ZipFile, zi: zipfile.ZipInfo, zo: zipfile.ZipFile,
                log, progress) -> None:
    ni = zipfile.ZipInfo(zi.filename, zi.date_time)
    ni.compress_type = zi.compress_type
    ni.external_attr = zi.external_attr
    ni.create_system = zi.create_system
    ni.internal_attr = zi.internal_attr
    ni.file_size = zi.file_size
    ni.compress_size = zi.compress_size
    ni.CRC = zi.CRC
    if zi.file_size == 0:
        zo.writestr(ni, b"")
        return
    with zf.open(zi) as fr, zo.open(ni, "w", force_zip64=zi.file_size >= 0x7FFFFFFF) as fw:
        shutil.copyfileobj(fr, fw, 1024 * 1024)


def _verify(src: str, out: str, new_script: bytes, dropped: set, log) -> None:
    log("kiem tra lai file ra...")
    with zipfile.ZipFile(src) as a, zipfile.ZipFile(out) as b:
        an = {i.filename: i for i in a.infolist()}
        bn = {i.filename: i for i in b.infolist()}
        missing = [n for n in an if n not in bn and n not in dropped]
        if missing:
            raise MergeError("Thieu muc sau khi gop: %s" % ", ".join(missing[:5]))
        bad = []
        script_name = "META-INF/com/google/android/updater-script"
        for n, ia in an.items():
            if n in dropped or n == script_name:
                continue
            ib = bn.get(n)
            if ib is None:
                continue
            if ib.CRC != ia.CRC or ib.file_size != ia.file_size:
                bad.append(n)
        if bad:
            raise MergeError("Noi dung bi lech sau khi gop: %s" % ", ".join(bad[:5]))

        got = b.read("META-INF/com/google/android/updater-script")
        if got != new_script:
            raise MergeError("updater-script trong file ra khong giong ban da ghi.")
        if got.count(BEGIN_MARK.encode()) != 1:
            raise MergeError("Doan chen xuat hien %d lan (phai la 1)."
                             % got.count(BEGIN_MARK.encode()))
        for need in (PAYLOAD_DIR + "/" + SH_NAME, PAYLOAD_DIR + "/" + LIB_NAME):
            if need not in bn:
                raise MergeError("Thieu %s trong file ra." % need)
        if b.read(PAYLOAD_DIR + "/" + LIB_NAME) != payload_lib():
            raise MergeError("libtime_anchor.so trong file ra bi lech.")
        zt = b.testzip()
        if zt:
            raise MergeError("Muc hong trong file ra: %s" % zt)
    log("kiem tra OK: giu nguyen %d muc goc, them %d muc payload"
        % (len(an) - len(dropped), 4))


def _verify_shell(src: str, out: str, new_ub: bytes, dropped: set,
                  payload_so: bytes, anchor_sh: bytes, set_sh: bytes, log) -> None:
    log("kiem tra lai file ra...")
    import subprocess
    import tempfile
    with zipfile.ZipFile(src) as a, zipfile.ZipFile(out) as b:
        an = {i.filename: i for i in a.infolist()}
        bn = {i.filename: i for i in b.infolist()}
        missing = [n for n in an if n not in bn and n not in dropped]
        if missing:
            raise MergeError("Thieu muc sau khi gop: %s" % ", ".join(missing[:5]))
        bad = []
        for n, ia in an.items():
            if n in dropped or n == UB_NAME:
                continue
            ib = bn.get(n)
            if ib is None:
                continue
            if ib.CRC != ia.CRC or ib.file_size != ia.file_size:
                bad.append(n)
        if bad:
            raise MergeError("Noi dung bi lech sau khi gop: %s" % ", ".join(bad[:5]))

        got = b.read(UB_NAME)
        if got != new_ub:
            raise MergeError("update-binary trong file ra khong giong ban da ghi.")
        if got.count(SHELL_BEGIN.encode()) != 1:
            raise MergeError("Doan chen xuat hien %d lan (phai la 1)."
                             % got.count(SHELL_BEGIN.encode()))
        for need, want in ((PAYLOAD_DIR + "/" + LIB_NAME, payload_so),
                           (PAYLOAD_DIR + "/" + ANCHOR_SH, anchor_sh),
                           (PAYLOAD_DIR + "/" + SET_SH, set_sh)):
            if need not in bn:
                raise MergeError("Thieu %s trong file ra." % need)
            if b.read(need) != want:
                raise MergeError("%s trong file ra bi lech." % need)
        zt = b.testzip()
        if zt:
            raise MergeError("Muc hong trong file ra: %s" % zt)

        # cu phap shell: khong the thay TWRP, nhung bash/dash -n bat duoc loi cu phap
        txt = got.decode("utf-8", "replace")
        with tempfile.NamedTemporaryFile("w", suffix=".sh", delete=False,
                                         encoding="utf-8") as f:
            f.write(txt)
            tmpname = f.name
        try:
            try:
                r = subprocess.run(["sh", "-n", tmpname], capture_output=True)
            except (FileNotFoundError, OSError):
                # Windows khong co sh -> kiem tra cau truc thay the
                log("may khong co 'sh' -> bo qua sh -n, kiem tra cau truc thay the")
                globals()["_SH_CHECKED"] = False
                open_n = txt.count("if ")
                close_n = txt.count("\nfi")
                if open_n and close_n < 1:
                    raise MergeError("Doan chen co 'if' nhung khong co 'fi' - hong cau truc.")
            else:
                globals()["_SH_CHECKED"] = True
                if r.returncode != 0:
                    raise MergeError("update-binary sau khi gop bi loi cu phap shell:\n"
                                     + r.stderr.decode("utf-8", "replace")[:400])
        finally:
            os.unlink(tmpname)
    log("kiem tra OK: giu nguyen %d muc goc, them %d muc payload%s"
        % (len(an) - len(dropped), 4,
           ", shell -n hop le" if globals().get("_SH_CHECKED") else
           " (chua kiem cu phap: may khong co sh)"))


# -------------------------------------------------------------- kernel mode
KINFO_NAME = "OTIS-KERNEL-INFO.txt"


def _kernel_entry(names: List[str]) -> Optional[str]:
    """Tim muc boot.img trong ROM (o goc zip hoac trong thu muc con)."""
    low = {n.lower(): n for n in names}
    if "boot.img" in low:
        return low["boot.img"]
    for n in names:
        if n.lower().endswith("/boot.img"):
            return n
    return None


def _rom_writes_boot(zf: zipfile.ZipFile, names: List[str]) -> bool:
    """ROM co thuc su ghi boot.img tu goi khong? Khong ghi thi va cung vo ich."""
    for n in (UB_NAME, "META-INF/com/google/android/updater-script"):
        if n not in names:
            continue
        try:
            txt = zf.read(n).decode("utf-8", "replace").lower()
        except Exception:
            continue
        if "boot.img" in txt:
            return True
    return False


def kernel_plan(rom: str) -> Dict[str, object]:
    """Xem ROM nay co va kernel duoc khong, va boot.img ben trong dang the nao."""
    from . import kpatcher as kp

    plan: Dict[str, object] = {
        "rom": rom, "ok": False, "reason": "", "entry": None,
        "boot_state": None, "boot_days": None, "boot_id": None,
        "boot_bytes": 0, "flashes_boot": False,
    }
    if not os.path.isfile(rom):
        plan["reason"] = "khong thay file ROM"
        return plan
    try:
        zf = zipfile.ZipFile(rom)
    except zipfile.BadZipFile:
        plan["reason"] = "file khong phai ZIP hop le"
        return plan
    with zf:
        names = zf.namelist()
        low = {n.lower(): n for n in names}
        if "payload.bin" in low or "payload_properties.txt" in low:
            plan["reason"] = "ROM kieu A/B (payload.bin) - khong va kernel bang cach thay boot.img duoc"
            return plan
        entry = _kernel_entry(names)
        if entry is None:
            plan["reason"] = ("ROM khong co boot.img o goc zip -> kernel khong di cung duoc. "
                              "Dung file boot.img rieng (tab Kernel).")
            return plan
        plan["entry"] = entry
        plan["flashes_boot"] = _rom_writes_boot(zf, names)
        boot = zf.read(entry)
        if (PAYLOAD_DIR + "/" + SH_NAME) in low or (PAYLOAD_DIR + "/" + ANCHOR_SH) in low:
            plan["reason"] = ("ROM nay da gop lop lib (thu muc otis/) roi - tron 2 tang se "
                              "cong 2 lan. Chon ROM goc.")
            return plan

    plan["boot_bytes"] = len(boot)
    try:
        cur = kp.read_params(boot)
    except Exception as e:
        plan["reason"] = "khong doc duoc boot.img: %s" % e
        return plan
    plan["boot_state"] = cur["state"]
    plan["boot_days"] = cur["days"]
    plan["boot_id"] = cur["boot_id"]

    if cur["state"] == "unknown":
        try:
            ks, rs, page = kp.parse_header(boot)
            bad = kp.check_sites(boot[page:page + ks])
        except Exception as e:
            bad = [str(e)]
        plan["reason"] = ("kernel trong ROM khong khop dia chi da biet (khac ban 4.9.325 nay): "
                          + "; ".join(bad[:3]))
        return plan
    if not plan["flashes_boot"]:
        plan["reason"] = ("ROM nay khong ghi boot.img tu goi (khong thay lenh nao nhac boot.img) "
                          "-> va cung vo ich. Dung goi kernel rieng.")
        return plan
    plan["ok"] = True
    return plan


def merge_kernel(rom: str, out: str, days: int = 3, boot_id: str = "",
                 log=lambda m: None, verify: bool = True,
                 drop_signature: bool = True, overwrite: bool = False,
                 add_info: bool = True) -> Dict[str, object]:
    """ROM + tang neo kernel trong MOT zip: thay boot.img trong ROM bang anh da va.

    Khong dung lai system image, khong chen script: chi doi dung mot muc boot.img,
    giu nguyen tung byte cac muc con lai. Flash ROM la kernel neo di theo.
    """
    from . import kpatcher as kp

    if days < 0 or days > 400:
        raise MergeError("So ngay phai trong 0..400.")
    if os.path.abspath(rom) == os.path.abspath(out):
        raise MergeError("File ra trung file vao - dat ten khac.")
    if os.path.exists(out) and not overwrite:
        raise MergeError("File ra da ton tai: %s" % out)

    plan = kernel_plan(rom)
    if not plan["ok"]:
        raise MergeError("Khong va duoc: %s" % plan["reason"])
    entry = str(plan["entry"])

    log("ROM vao : %s (%s)" % (os.path.basename(rom), util.human_size(os.path.getsize(rom))))
    log("boot.img: %s, muc '%s'" % (util.human_size(int(plan["boot_bytes"])), entry))
    log("ROM co ghi boot.img tu goi -> kernel neo se di theo khi flash")

    src_sha = util.sha256_file(rom)

    with zipfile.ZipFile(rom) as zf:
        names = zf.namelist()
        boot = zf.read(entry)
        cur = kp.read_params(boot)

        if boot_id:
            uuid = kp.parse_uuid(boot_id)
        elif cur.get("boot_id"):
            uuid = kp.parse_uuid(str(cur["boot_id"]))
        else:
            uuid = os.urandom(16)

        if cur["state"] == "patched":
            log("boot.img DA VA truoc do (moc %s ngay) -> doi lai moc, khong va chong"
                % cur["days"])
        new_boot = kp.patch(boot, days, uuid)
        diff = kp.verify(new_boot, boot, days, uuid)
        log("va %d diem trong kernel, %d byte doi, boot.img giu nguyen kich thuoc"
            % (len(kp.SITES), diff))
        log("boot_id co dinh: %s" % kp.format_uuid(uuid))

        info_txt = (
            "OTIS ROM + kernel anchor (mot zip)\n"
            "source      : %s\n"
            "source_sha256: %s\n"
            "created     : %s\n"
            "days        : %d\n"
            "boot_id     : %s\n"
            "kernel      : %s (%d byte, va %d byte)\n"
            "layers      : chi kernel (khong co LD_PRELOAD, khong cong 2 lan)\n"
        ) % (os.path.basename(rom), src_sha, time.strftime("%Y-%m-%d %H:%M:%S"),
             days, kp.format_uuid(uuid), entry, len(new_boot), diff)

        dropped = set()
        sig = [n for n in ("META-INF/CERT.RSA", "META-INF/CERT.SF",
                           "META-INF/MANIFEST.MF") if n in names]
        if drop_signature and sig:
            dropped = set(sig)
            log("bo chu ky cu (%s) - sua zip la chu ky cu sai" % ", ".join(sorted(dropped)))

        tmp = out + ".part"
        os.makedirs(os.path.dirname(os.path.abspath(out)) or ".", exist_ok=True)
        t0 = time.time()
        total = sum(i.file_size for i in zf.infolist())
        done = 0
        mark = 256 * 1024 * 1024
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED, allowZip64=True) as zo:
            for zi in zf.infolist():
                name = zi.filename
                if name in dropped:
                    continue
                if add_info and name == KINFO_NAME:
                    continue
                if name == entry:
                    _write_bytes(zo, zi, new_boot)
                else:
                    _copy_entry(zf, zi, zo, log, None)
                done += zi.file_size
                if done >= mark:
                    log("  ... %d%% (%s / %s)" % (100 * done // max(total, 1),
                                                 util.human_size(done), util.human_size(total)))
                    mark += 256 * 1024 * 1024
            if add_info:
                _write_extra(zo, [(KINFO_NAME, info_txt.encode("utf-8"), 0o100644)])
        os.replace(tmp, out)

    size = os.path.getsize(out)
    log("xong trong %.0fs: %s (%s)" % (time.time() - t0, os.path.basename(out),
                                       util.human_size(size)))

    res = {
        "out": out, "size": size, "days": days, "mode": "kernel",
        "boot_entry": entry, "boot_id": kp.format_uuid(uuid), "diff": diff,
        "sha256": util.sha256_file(out), "dropped_signature": sorted(dropped),
    }
    if verify:
        _verify_kernel(rom, out, entry, days, uuid, dropped, log, add_info)
    return res


def _verify_kernel(src: str, out: str, entry: str, days: int, uuid: bytes,
                   dropped: set, log, add_info: bool = True) -> None:
    from . import kpatcher as kp

    log("kiem tra lai file ra...")
    with zipfile.ZipFile(src) as a, zipfile.ZipFile(out) as b:
        an = {i.filename: i for i in a.infolist()}
        bn = {i.filename: i for i in b.infolist()}
        missing = [n for n in an if n not in bn and n not in dropped]
        if missing:
            raise MergeError("Thieu muc sau khi gop: %s" % ", ".join(missing[:5]))
        bad = []
        for n, ia in an.items():
            if n in dropped or n == entry:
                continue
            if add_info and n == KINFO_NAME:
                continue
            ib = bn.get(n)
            if ib is None:
                continue
            if ib.CRC != ia.CRC or ib.file_size != ia.file_size:
                bad.append(n)
        if bad:
            raise MergeError("Noi dung bi lech sau khi gop: %s" % ", ".join(bad[:5]))

        got = b.read(entry)
        if len(got) != an[entry].file_size:
            raise MergeError("boot.img trong file ra doi kich thuoc (%d -> %d byte)"
                             % (an[entry].file_size, len(got)))
        cur = kp.read_params(got)
        if cur["state"] != "patched":
            raise MergeError("boot.img trong file ra chua duoc va (trang thai: %s)" % cur["state"])
        if cur["days"] != days:
            raise MergeError("moc trong file ra la %s ngay, khong phai %d" % (cur["days"], days))
        if cur["boot_id"] != kp.format_uuid(uuid):
            raise MergeError("boot_id trong file ra lech: %s" % cur["boot_id"])
    log("kiem tra OK: %d muc khac giu nguyen tung byte, boot.img da va (%d ngay)"
        % (len(an) - len(dropped) - 1, days))


# -------------------------------------------------------------------- write
def write_sha_sidecar(path: str) -> str:
    """Ghi file .sha256 di kem de tool 1 doi chieu truoc khi flash."""
    h = util.sha256_file(path)
    side = path + ".sha256"
    with open(side, "w", encoding="utf-8") as f:
        f.write("%s  %s\n" % (h, os.path.basename(path)))
    return side
