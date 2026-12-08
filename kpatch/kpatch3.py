#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
OTIS - tang neo thoi gian o MUC KERNEL (v3)

Vá thẳng vào kernel trong boot.img: không module, không root, không đụng /system,
không cần LD_PRELOAD.

Ba điểm vá:
  1. timekeeping_init() -> dich wall_to_monotonic them N ngay
       => dong ho MONOTONIC / BOOTTIME / MONOTONIC_COARSE  = that + N ngay
       => /proc/uptime                                    = that + N ngay
       => sysinfo().uptime                                = that + N ngay
       => btime trong /proc/stat                          = that - N ngay
       => btime + uptime == now  (khong tu mau thuan)
       => vDSO (bionic doc thang tu trang du lieu timekeeper) CUNG dich theo
          => SystemClock.uptimeMillis / elapsedRealtime dung
       => CLOCK_REALTIME                                  KHONG doi
  2. get_idle_time() trong fs/proc/stat.c -> +N ngay
       => jiffies (cpu / cpuN) khop tung giay voi uptime, tong cpuN == cpu
  3. proc_do_uuid() -> boot_id co dinh (khong doi sau reboot)

Dung:
    python kpatch3.py boot.img
    python kpatch3.py ROM.zip --days 7 --zip
    python kpatch3.py boot.img --boot-id 3f2a8c1e-9b04-4d77-8a11-2c6e5f0b9d34
    python kpatch3.py boot.img --check
    python kpatch3.py ANH-DA-VA.img --days 7        (doi moc tren anh da va)
"""
import sys, os, struct, hashlib, zipfile, random, re

# ---------------- ARM64 encoder ----------------
def movz(rd, imm16, shift=0): return 0xD2800000 | ((shift // 16) << 21) | (imm16 << 5) | rd
def movk(rd, imm16, shift=0): return 0xF2800000 | ((shift // 16) << 21) | (imm16 << 5) | rd

def imm64(rd, val):
    parts = [(val >> (16 * i)) & 0xFFFF for i in range(4)]
    n = 4
    while n > 1 and parts[n - 1] == 0:
        n -= 1
    out = [movz(rd, parts[0], 0)]
    for i in range(1, n):
        out.append(movk(rd, parts[i], 16 * i))
    return out

def bl(src, dst):
    imm = (dst - src) >> 2
    if not (-(1 << 25) <= imm < (1 << 25)):
        raise ValueError("bl out of range: %#x -> %#x" % (src, dst))
    return 0x94000000 | (imm & 0x3FFFFFF)

def enc(words): return b''.join(struct.pack('<I', w) for w in words)

STP16 = 0xA9BF7BFD      # stp x29, x30, [sp, #-16]!
LDP16 = 0xA8C17BFD      # ldp x29, x30, [sp], #16
MOVSP = 0x910003FD      # mov x29, sp
ADD_X1_X1_X9 = 0x8B090021   # add x1, x1, x9
ADD_X0_X0_X9 = 0x8B090000   # add x0, x0, x9
ADD_X8_X8_X9 = 0x8B090108   # add x8, x8, x9
ADD_X9_X9_X11 = 0x8B0B0129  # add x9, x9, x11
STR_X8_X0 = 0xF9000008      # str x8, [x0]
STR_X9_X0_8 = 0xF9000409    # str x9, [x0, #8]
STR_X8_X19 = 0xF9000268     # str x8, [x19]
STR_X9_X10_8 = 0xF9000549   # str x9, [x10, #8]
RET = 0xD65F03C0
NOP = 0xD503201F

# ---------------- dia chi kernel (kernel 4.9.325 cua ROM nay) ----------------
KBASE = 0xffffff8008080000
K_TK_SET_WALL_TO_MONO = 0xffffff800812b064   # tk_set_wall_to_mono(tk, timespec)
K_IDLE_HELPER         = 0xffffff8008286c24   # get_idle_time() trong fs/proc/stat.c (ns)

CAVE = 0xffffff8008e0a200     # vung dem cuoi .text (truoc _etext ~0x5e00 byte, executable)

# (key, ten, VA call site, word goc, stub)
SITES = [
    ("w2m",    "timekeeping_init/wall_to_monotonic", 0xffffff80094b0138, 0x97b1ebcb, "w2m"),
    ("jidle_a", "stat_idle_agg",                     0xffffff80082866e0, 0x94000151, "idle"),
    ("jidle_b", "stat_idle_percpu",                  0xffffff8008286978, 0x940000ab, "idle"),
    ("bootid", "proc_do_uuid(boot_id)",              0xffffff80085d7048, 0x97f93261, "uuid"),
    # v4: CLOCK_MONOTONIC_RAW doc thang bo dem phan cung, KHONG di qua
    # wall_to_monotonic nen v3 khong dich no -> 2 diem duoi day dich no theo.
    ("rawsys", "getrawmonotonic64 (clock_gettime MONOTONIC_RAW qua syscall)",
                                                   0xffffff800812b788, 0xf9000268, "rawsys"),
    ("rawvdso", "update_vsyscall (base giay cua dong ho RAW trong trang vDSO)",
                                                   0xffffff800808ea30, 0xf9000549, "rawvdso"),
]
# Giu nguyen offset 3 stub cu -> anh da va bang v3 chi can va them 2 diem moi.
STUB_OFF = {"w2m": 0x00, "idle": 0x40, "uuid": 0x80, "rawsys": 0xC0, "rawvdso": 0x100}
STUB_SLOT = 0x40


def build_stubs(days, cave, uuid_bytes):
    Dns = days * 86400 * 1000000000
    Dsec = days * 86400

    # 1) wall_to_monotonic:  w2m.tv_sec += Dsec  roi goi lai tk_set_wall_to_mono
    #    (monotonic = xtime + w2m  ->  monotonic tang them Dsec, REALTIME khong doi)
    a = [STP16, MOVSP]
    a += imm64(9, Dsec)
    a += [ADD_X1_X1_X9]
    a.append(bl(cave + STUB_OFF["w2m"] + len(a) * 4, K_TK_SET_WALL_TO_MONO))
    a += [LDP16, RET]

    # 2) idle: get_idle_time() + Dns  -> jiffies khop voi uptime
    b = [STP16, MOVSP]
    b.append(bl(cave + STUB_OFF["idle"] + len(b) * 4, K_IDLE_HELPER))
    b += imm64(9, Dns)
    b += [ADD_X0_X0_X9, LDP16, RET]

    # 3) boot_id: ghi 16 byte co dinh vao buffer (x0)
    lo = int.from_bytes(uuid_bytes[0:8], 'little')
    hi = int.from_bytes(uuid_bytes[8:16], 'little')
    c = imm64(8, lo) + imm64(9, hi) + [STR_X8_X0, STR_X9_X0_8, RET]

    # 4) MONOTONIC_RAW qua syscall (getrawmonotonic64):  ts->tv_sec += Dsec
    d = imm64(9, Dsec) + [ADD_X8_X8_X9, STR_X8_X19, RET]

    # 5) MONOTONIC_RAW qua vDSO (update_vsyscall): base giay cua dong ho RAW += Dsec
    e = imm64(11, Dsec) + [ADD_X9_X9_X11, STR_X9_X10_8, RET]

    bodies = {"w2m": a, "idle": b, "uuid": c, "rawsys": d, "rawvdso": e}
    out = bytearray()
    for key in ("w2m", "idle", "uuid", "rawsys", "rawvdso"):
        body = bodies[key]
        if len(body) * 4 > STUB_SLOT:
            raise SystemExit(f"  [x] stub {key} qua lon: {len(body)*4} byte")
        raw = enc(body) + enc([NOP] * (STUB_SLOT // 4 - len(body)))
        assert len(raw) == STUB_SLOT
        out += raw
    return bytes(out)


def sha(b): return hashlib.sha256(b).hexdigest()


def _decode_imm64(words, i, rd):
    """Doc lai chuoi movz/movk trong stub (de biet anh da va bang boot_id nao)."""
    if i >= len(words):
        return None, i
    w = words[i]
    if (w & 0xFF800000) != 0xD2800000 or (w & 0x1F) != rd:
        return None, i
    val = ((w >> 5) & 0xFFFF) << (((w >> 21) & 3) * 16)
    i += 1
    while i < len(words):
        w = words[i]
        if (w & 0xFF800000) == 0xF2800000 and (w & 0x1F) == rd:
            val |= ((w >> 5) & 0xFFFF) << (((w >> 21) & 3) * 16)
            i += 1
        else:
            break
    return val, i


def read_days(kbyte):
    """-> int | None : so ngay neo dang ghi trong stub w2m"""
    off = CAVE - KBASE + STUB_OFF["w2m"]
    if off + STUB_SLOT > len(kbyte):
        return None
    w = list(struct.unpack_from("<%dI" % (STUB_SLOT // 4), kbyte, off))
    sec, _ = _decode_imm64(w, 2, 9)
    if sec is None:
        return None
    return sec // 86400


def read_uuid(kbyte):
    """-> bytes 16 | None  (doc boot_id da ghi trong stub uuid)"""
    off = CAVE - KBASE + STUB_OFF["uuid"]
    if off + STUB_SLOT > len(kbyte):
        return None
    w = list(struct.unpack_from("<%dI" % (STUB_SLOT // 4), kbyte, off))
    lo, i = _decode_imm64(w, 0, 8)
    hi, i = _decode_imm64(w, i, 9)
    if lo is None or hi is None:
        return None
    return lo.to_bytes(8, "little") + hi.to_bytes(8, "little")


def find_boot_img_in_zip(path):
    z = zipfile.ZipFile(path)
    for n in z.namelist():
        if n.lower().endswith('boot.img'):
            print(f"  [i] lấy boot.img từ: {n}")
            return z.read(n)
    raise SystemExit("  [x] trong zip không có boot.img")


def parse_header(b):
    if b[:8] != b'ANDROID!':
        raise SystemExit("  [x] đây không phải boot.img Android")
    ks, ka, rs, ra, ss, sa, tags, page = struct.unpack_from('<8I', b, 8)
    return ks, rs, page


def bl_target(va, kbyte):
    w = struct.unpack_from('<I', kbyte, va - KBASE)[0]
    if (w >> 26) != 0x25:
        return None
    imm = w & 0x3FFFFFF
    if imm & 0x2000000:
        imm -= 0x4000000
    return va + imm * 4


def site_status(kbyte):
    res = []
    for key, name, va, origw, stub in SITES:
        off = va - KBASE
        if off + 4 > len(kbyte):
            res.append(('bad', f"{name}: ngoài phạm vi"))
            continue
        w = struct.unpack_from('<I', kbyte, off)[0]
        if w == origw:
            res.append(('orig', name))
        elif bl_target(va, kbyte) == CAVE + STUB_OFF[stub]:
            res.append(('patched', name))
        else:
            res.append(('bad', f"{name}: thấy {w:#010x}, cần {origw:#010x}"))
    return res


def state(kbyte):
    """'orig' | 'patched' | 'partial' (anh v3: thieu 2 diem RAW) | 'unknown'"""
    st = [s for s, _ in site_status(kbyte)]
    if all(s == 'orig' for s in st):
        return 'orig'
    if all(s == 'patched' for s in st):
        return 'patched'
    if 'bad' not in st:
        return 'partial'
    return 'unknown'


def check_sites(kbyte):
    return [d for s, d in site_status(kbyte) if s == 'bad']


def patch(boot, days, uuid_bytes, verbose=True):
    ks, rs, page = parse_header(boot)
    if page not in (2048, 4096, 8192, 16384):
        raise SystemExit(f"  [x] page size lạ: {page}")
    if page + ks > len(boot):
        raise SystemExit("  [x] kernel_size vượt quá file")

    kbyte = bytearray(boot[page:page + ks])
    st = state(kbyte)
    cv = CAVE - KBASE
    stubs = build_stubs(days, CAVE, uuid_bytes)

    if st == 'patched':
        if verbose:
            print("  [i] phát hiện ảnh ĐÃ VÁ trước đó -> chỉ đổi lại mốc neo, không vá chồng")
    elif st == 'partial':
        if verbose:
            print("  [i] ảnh vá bản cũ (v3) -> bổ sung 2 điểm MONOTONIC_RAW")
        if any(kbyte[cv + len(stubs):cv + 0x400]):
            raise SystemExit("  [x] vùng đệm cuối .text không còn trống -> kernel khác, dừng.")
    elif st == 'orig':
        if any(kbyte[cv:cv + 0x400]):
            raise SystemExit("  [x] vùng đệm cuối .text không còn trống -> kernel khác, dừng.")
        if verbose:
            print(f"  [i] vá {len(SITES)} điểm, stub {len(stubs)} byte trong cave {CAVE:#x}")
    else:
        bad = check_sites(kbyte)
        raise SystemExit("  [x] kernel KHÔNG khớp (boot.img khác hoặc kernel lạ):\n      "
                         + "\n      ".join(bad) + "\n      -> dùng đúng boot.img của ROM này.")

    kbyte[cv:cv + len(stubs)] = stubs
    added = 0
    for key, name, va, origw, stub in SITES:
        off = va - KBASE
        if struct.unpack_from('<I', kbyte, off)[0] == origw:
            struct.pack_into('<I', kbyte, off, bl(va, CAVE + STUB_OFF[stub]))
            added += 1
    if verbose and st != 'orig':
        print(f"  [i] thêm {added} điểm vá mới")

    out = bytearray(boot)
    out[page:page + ks] = kbyte
    return bytes(out)


def verify(boot_new, boot_old, days, uuid_bytes):
    ks, rs, page = parse_header(boot_old)
    assert len(boot_new) == len(boot_old), "kích thước file đổi"
    assert boot_new[:page] == boot_old[:page], "header đổi"
    assert boot_old[page + ks:] == boot_new[page + ks:], "ramdisk/dtb đổi"
    kn, ko = boot_new[page:page + ks], boot_old[page:page + ks]
    diff = [i for i in range(ks) if kn[i] != ko[i]]
    exp_stub = len(build_stubs(days, CAVE, uuid_bytes))
    lim = len(SITES) * 4 + exp_stub + 4 * 8
    assert len(diff) <= lim, f"đổi quá nhiều byte: {len(diff)} > {lim}"
    for key, name, va, origw, stub in SITES:
        t = bl_target(va, kn)
        assert t == CAVE + STUB_OFF[stub], f"{name}: bl trỏ sai {t}"
    return len(diff)


def make_flash_zip(src_img, out_zip, title):
    ub = """#!/sbin/sh
OUTFD="$2"
ZIP="$3"
ui_print() {
  echo "ui_print $1" > /proc/self/fd/$OUTFD
  echo "ui_print" > /proc/self/fd/$OUTFD
}
ui_print " "
ui_print "  %s"
ui_print " "
BLK=""
for p in /dev/block/bootdevice/by-name/boot /dev/block/platform/11120000.ufs/by-name/boot /dev/block/by-name/boot; do
  if [ -e "$p" ]; then BLK="$p"; break; fi
done
if [ -z "$BLK" ]; then ui_print "  KHONG TIM THAY phan vung boot"; exit 1; fi
ui_print "  boot: $BLK"
rm -rf /tmp/otis_k; mkdir -p /tmp/otis_k
cd /tmp/otis_k
unzip -o "$ZIP" boot.img -d /tmp/otis_k >/dev/null 2>&1
if [ ! -f /tmp/otis_k/boot.img ]; then ui_print "  loi: khong giai nen duoc boot.img"; exit 1; fi
SZ=$(wc -c < /tmp/otis_k/boot.img | tr -d ' ')
PART=$(blockdev --getsize64 "$BLK" 2>/dev/null)
ui_print "  boot.img: $SZ bytes / partition: ${PART:-?}"
if [ -n "$PART" ] && [ "$PART" -lt "$SZ" ]; then
  ui_print "  DUNG: anh lon hon phan vung boot - khong ghi de"
  rm -rf /tmp/otis_k
  exit 1
fi
dd if=/tmp/otis_k/boot.img of="$BLK" bs=4096 conv=notrunc 2>/dev/null
sync
rm -rf /tmp/otis_k
ui_print "  GHI XONG - reboot de ap dung"
exit 0
""" % title
    with zipfile.ZipFile(out_zip, 'w', zipfile.ZIP_DEFLATED) as z:
        z.writestr("META-INF/com/google/android/updater-script",
                   "# OTIS (shell installer, khong dung edify)\n")
        z.writestr("META-INF/com/google/android/update-binary", ub)
        z.write(src_img, "boot.img")


def parse_uuid(s):
    h = s.replace('-', '').strip()
    if not re.fullmatch(r'[0-9a-fA-F]{32}', h):
        raise SystemExit("  [x] --boot-id phải là UUID 8-4-4-4-12 (32 hex)")
    return bytes.fromhex(h)


def format_uuid(b):
    h = b.hex()
    return f"{h[0:8]}-{h[8:12]}-{h[12:16]}-{h[16:20]}-{h[20:32]}"


def main(argv):
    args = argv[1:]
    if not args:
        print(__doc__)
        return 1
    src = args[0]
    days = 3
    uuid_bytes = None
    out_img = None
    out_zip = None
    do_check = False
    i = 1
    while i < len(args):
        a = args[i]
        if a == '--days':
            days = int(args[i + 1]); i += 2
        elif a == '--boot-id':
            uuid_bytes = parse_uuid(args[i + 1]); i += 2
        elif a == '--out':
            out_img = args[i + 1]; i += 2
        elif a == '--zip':
            if i + 1 < len(args) and not args[i + 1].startswith('--'):
                out_zip = args[i + 1]; i += 2
            else:
                out_zip = True; i += 1
        elif a == '--check':
            do_check = True; i += 1
        else:
            print(f"  [?] bỏ qua tham số lạ: {a}"); i += 1

    if days < 1 or days > 365:
        raise SystemExit("  [x] --days phải trong 1..365")
    print(f"  [i] nguồn: {src}")
    if src.lower().endswith('.zip'):
        boot = find_boot_img_in_zip(src)
        stem = os.path.splitext(os.path.basename(src))[0]
    else:
        boot = open(src, 'rb').read()
        stem = os.path.splitext(os.path.basename(src))[0]

    ks, rs, page = parse_header(boot)
    print(f"  [i] boot.img {len(boot)} byte, kernel {ks}, ramdisk {rs}, page {page}")

    if uuid_bytes is None and state(boot[page:page + ks]) in ("patched", "partial"):
        old = read_uuid(boot[page:page + ks])
        if old:
            uuid_bytes = old
            print("  [i] giữ boot_id cũ của ảnh: %s" % format_uuid(old))
    if uuid_bytes is None:
        b = bytearray(random.randrange(256) for _ in range(16))
        b[6] = (b[6] & 0x0F) | 0x40
        b[8] = (b[8] & 0x3F) | 0x80
        uuid_bytes = bytes(b)
    print(f"  [i] neo {days} ngày, boot_id cố định {format_uuid(uuid_bytes)}")

    if do_check:
        kbyte = bytearray(boot[page:page + ks])
        st = state(kbyte)
        if st == 'orig':
            print(f"  [v] boot.img gốc, đủ {len(SITES)} điểm vá khớp kernel này -> vá được (v4)")
            return 0
        if st == 'patched':
            d = read_days(kbyte)
            print("  [v] ảnh đã vá v4 (đủ MONOTONIC_RAW), đang neo %s ngày -> đổi mốc được" % d)
            return 0
        if st == 'partial':
            d = read_days(kbyte)
            print("  [v] ảnh vá bản v3 (đang neo %s ngày) -> vá thêm được 2 điểm MONOTONIC_RAW" % d)
            return 0
        print("  [x] KHÔNG vá được:")
        for b in check_sites(kbyte):
            print("      " + b)
        return 2

    new = patch(boot, days, uuid_bytes)
    nbytes = verify(new, boot, days, uuid_bytes)
    print(f"  [v] hợp lệ: chỉ {nbytes} byte đổi trong kernel, header/ramdisk/dtb y nguyên")

    out_img = out_img or f"{stem}-KERNEL-ANCHOR-{days}d.img"
    open(out_img, 'wb').write(new)
    print(f"  [v] ghi {out_img}  ({len(new)} byte, sha256 {sha(new)[:16]}…)")

    if out_zip:
        zpath = out_zip if isinstance(out_zip, str) else f"{stem}-KERNEL-ANCHOR-{days}d.zip"
        make_flash_zip(out_img, zpath, f"OTIS - kernel anchor {days} ngay (uptime/jiffies/boot_id)")
        print(f"  [v] ghi {zpath}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
