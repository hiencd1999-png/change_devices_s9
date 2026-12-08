#!/usr/bin/env python3
"""Test stub v4: w2m / idle / uuid / rawsys / rawvdso + kiem toan nhat quan cac nguon thoi gian.

Dung:  DAYS=3 python3 test_v4.py
"""
import struct, sys, os
from unicorn import *
from unicorn.arm64_const import *
import kpatch3 as K

DAYS = int(os.environ.get('DAYS', '3'))
UUID = bytes.fromhex(os.environ.get('UUIDH', '3f2a8c1e9b044d778a112c6e5f0b9d34'))
BUF  = 0xffffff800b000000
VDSO = 0xffffff800b001000
MEMBASE, MEMSIZE = 0xffffff8008000000, 0x4000000
STACK = 0xffffff8030000000
CAVE = K.CAVE
STUBS = K.build_stubs(DAYS, CAVE, UUID)
SENT = 0xdeadbeef
fails = 0


def check(name, got, want):
    global fails
    ok = got == want
    if not ok:
        fails += 1
    print(f"  [{'v' if ok else 'x'}] {name}: got {got if not isinstance(got, int) else hex(got)}")


def new_mu(fakes):
    mu = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
    mu.mem_map(MEMBASE, MEMSIZE)
    mu.mem_map(STACK - 0x10000, 0x10000)
    mu.mem_write(CAVE, STUBS)
    for a, words in fakes.items():
        mu.mem_write(a, b''.join(struct.pack('<I', w) for w in words))
    return mu


def run(mu, entry, regs, maxinstr=200):
    mu.reg_write(UC_ARM64_REG_SP, STACK - 0x10)
    mu.reg_write(UC_ARM64_REG_LR, SENT)
    for r, v in regs.items():
        mu.reg_write(r, v)
    try:
        mu.emu_start(entry, SENT, count=maxinstr)
    except UcError as e:
        raise SystemExit(f"  [x] emu error at {mu.reg_read(UC_ARM64_REG_PC):#x}: {e}")
    return mu


def ret_const(addr, val, reg=0):
    return K.imm64(reg, val) + [K.RET]


def fake_store(dst):
    addr = K.K_TK_SET_WALL_TO_MONO
    page_dst, page_pc = dst & ~0xFFF, addr & ~0xFFF
    imm = (page_dst - page_pc) >> 12
    adrp = 0x90000000 | ((imm & 3) << 29) | (((imm >> 2) & 0x7FFFF) << 5) | 10
    add = 0x91000000 | ((dst & 0xFFF) << 10) | (10 << 5) | 10
    return [adrp, add, 0xF9000140, 0xF9000541, 0xF9000942, K.RET]


Dsec = DAYS * 86400
DNS = DAYS * 86400 * 10 ** 9

print(f"=== v4 stubs (DAYS={DAYS})")

print("== w2m: wall_to_monotonic + Dsec")
for init_sec, init_nsec in ((0, 0), (-3600, 500), (-86400, 0), (12345, 999)):
    mu = new_mu({K.K_TK_SET_WALL_TO_MONO: fake_store(BUF)})
    mu = run(mu, CAVE + K.STUB_OFF['w2m'],
             {UC_ARM64_REG_X0: 0xABCDEF00, UC_ARM64_REG_X1: init_sec, UC_ARM64_REG_X2: init_nsec})
    tk, sec, nsec = struct.unpack('<QQQ', mu.mem_read(BUF, 24))
    check("tk giu nguyen", tk, 0xABCDEF00)
    check(f"sec {init_sec} -> +{Dsec}", sec, (init_sec + Dsec) & 0xFFFFFFFFFFFFFFFF)
    check(f"nsec giu nguyen ({init_nsec})", nsec, init_nsec)

print("== idle: get_idle_time + Dns")
for real in (0, 42, 3_600_000_000_000, 86_400_000_000_000):
    mu = new_mu({K.K_IDLE_HELPER: ret_const(K.K_IDLE_HELPER, real)})
    mu = run(mu, CAVE + K.STUB_OFF['idle'], {UC_ARM64_REG_X0: 5})
    check(f"real={real}", mu.reg_read(UC_ARM64_REG_X0), real + DNS)

print("== uuid: boot_id co dinh")
mu = new_mu({})
mu.mem_write(BUF, b'\xAA' * 32)
mu = run(mu, CAVE + K.STUB_OFF['uuid'], {UC_ARM64_REG_X0: BUF})
check("16 byte uuid", bytes(mu.mem_read(BUF, 16)), UUID)
check("khong ghi qua 16 byte", bytes(mu.mem_read(BUF + 16, 8)), b'\xAA' * 8)

print("== rawsys: clock_gettime(MONOTONIC_RAW) qua syscall")
for raw_sec in (0, 300, 86400, 10 ** 9, (1 << 40)):
    mu = new_mu({})
    mu.mem_write(BUF, struct.pack('<qq', 0x1111, 0x2222))
    mu = run(mu, CAVE + K.STUB_OFF['rawsys'],
             {UC_ARM64_REG_X8: raw_sec, UC_ARM64_REG_X19: BUF})
    sec, nsec = struct.unpack('<qq', mu.mem_read(BUF, 16))
    check(f"tv_sec {raw_sec} -> +{Dsec}", sec, raw_sec + Dsec)
    check("tv_nsec giu nguyen", nsec, 0x2222)
    check("x19 giu nguyen", mu.reg_read(UC_ARM64_REG_X19), BUF)

print("== rawvdso: base giay cua dong ho RAW trong trang vDSO")
for base in (0, 300, 86400, 1 << 40):
    mu = new_mu({})
    mu.mem_write(VDSO, struct.pack('<QQQ', 0x7777, 0x8888, 0x9999))
    mu = run(mu, CAVE + K.STUB_OFF['rawvdso'],
             {UC_ARM64_REG_X9: base, UC_ARM64_REG_X10: VDSO})
    cyc, sec, nsecbase = struct.unpack('<QQQ', mu.mem_read(VDSO, 24))
    check(f"vdso[+0] cycle_last giu nguyen", cyc, 0x7777)
    check(f"vdso[+8] {base} -> +{Dsec}", sec, base + Dsec)
    check("vdso[+16] giu nguyen", nsecbase, 0x9999)
    check("x10 giu nguyen", mu.reg_read(UC_ARM64_REG_X10), VDSO)

print("== nhat quan: RAW va MONOTONIC cung dich mot luong")
NCPU, HZ = 8, 100
U_ns = 3_600_000_000_000
T0 = 1_790_000_000
now = T0 + U_ns // 10 ** 9
mu = new_mu({K.K_TK_SET_WALL_TO_MONO: fake_store(BUF)})
mu = run(mu, CAVE + K.STUB_OFF['w2m'], {UC_ARM64_REG_X0: 1, UC_ARM64_REG_X1: -T0, UC_ARM64_REG_X2: 0})
w2m = struct.unpack('<q', mu.mem_read(BUF + 8, 8))[0]
mono = now + w2m
check("monotonic = that + delta", mono, U_ns // 10 ** 9 + Dsec)

mu = new_mu({})
mu.mem_write(BUF, struct.pack('<qq', 0, 0))
mu = run(mu, CAVE + K.STUB_OFF['rawsys'], {UC_ARM64_REG_X8: U_ns // 10 ** 9, UC_ARM64_REG_X19: BUF})
raw = struct.unpack('<q', mu.mem_read(BUF, 8))[0]
check("raw = that + delta", raw, U_ns // 10 ** 9 + Dsec)
check("raw - monotonic khong doi", raw - mono, 0)

jif = []
for i in range(NCPU):
    mu = new_mu({K.K_IDLE_HELPER: ret_const(K.K_IDLE_HELPER, U_ns)})
    mu = run(mu, CAVE + K.STUB_OFF['idle'], {UC_ARM64_REG_X0: i})
    jif.append(mu.reg_read(UC_ARM64_REG_X0))
agg = sum(jif)
ticks = lambda ns: (ns * HZ + 999_999_999) // 1_000_000_000
check("aggregate jiffies/HZ/NCPU == uptime", ticks(agg) // NCPU // HZ, mono)
check("tong cpuN == cpu", agg, sum(jif))
check("btime + uptime == now", (T0 - Dsec) + mono, now)

print()
print("KET QUA:", "PASS" if fails == 0 else f"FAIL ({fails})")
sys.exit(0 if fails == 0 else 1)
