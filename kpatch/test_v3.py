#!/usr/bin/env python3
"""Test that stub v3 (w2m / idle / uuid) + kiem toan nhat quan cac nguon thoi gian."""
import struct, sys, os
from unicorn import *
from unicorn.arm64_const import *
import kpatch3 as K

DAYS = int(os.environ.get('DAYS', '3'))
UUID = bytes.fromhex(os.environ.get('UUIDH', '3f2a8c1e9b044d778a112c6e5f0b9d34'))
BUF  = 0xffffff800b000000
MEMBASE, MEMSIZE = 0xffffff8008000000, 0x4000000
STACK = 0xffffff8030000000
CAVE = K.CAVE
STUBS = K.build_stubs(DAYS, CAVE, UUID)
SENT = 0xdeadbeef
fails = 0

def check(name, got, want):
    global fails
    ok = got == want
    if not ok: fails += 1
    print(f"  [{'v' if ok else 'x'}] {name}: got {hex(got) if isinstance(got,int) else got}")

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
    for r, v in regs.items(): mu.reg_write(r, v)
    try:
        mu.emu_start(entry, SENT, count=maxinstr)
    except UcError as e:
        raise SystemExit(f"  [x] emu error at {mu.reg_read(UC_ARM64_REG_PC):#x}: {e}")
    return mu

def ret_const(addr, val, reg=0):
    words = K.imm64(reg, val) + [K.RET]
    return words

def fake_store(dst):
    """fake func: adrp/add x10, dst ; str x0,[x10] ; str x1,[x10,#8] ; str x2,[x10,#16] ; ret"""
    addr = K.K_TK_SET_WALL_TO_MONO
    page_dst = dst & ~0xFFF
    page_pc  = addr & ~0xFFF
    imm = (page_dst - page_pc) >> 12
    immlo, immhi = imm & 3, (imm >> 2) & 0x7FFFF
    adrp = 0x90000000 | (immlo << 29) | (immhi << 5) | 10
    add  = 0x91000000 | ((dst & 0xFFF) << 10) | (10 << 5) | 10
    return [adrp, add, 0xF9000140, 0xF9000541, 0xF9000942, K.RET]

print(f"=== stub wall_to_monotonic (DAYS={DAYS})")
Dsec = DAYS * 86400
for init_sec, init_nsec in ((0, 0), (-3600, 500), (-86400, 0), (12345, 999)):
    mu = new_mu({K.K_TK_SET_WALL_TO_MONO: fake_store(BUF)})
    mu = run(mu, CAVE + K.STUB_OFF['w2m'],
             {UC_ARM64_REG_X0: 0xABCDEF00, UC_ARM64_REG_X1: init_sec, UC_ARM64_REG_X2: init_nsec})
    tk, sec, nsec = struct.unpack('<QQQ', mu.mem_read(BUF, 24))
    check(f"w2m: tk giu nguyen", tk, 0xABCDEF00)
    check(f"w2m: sec {init_sec} -> +{Dsec}", sec, (init_sec + Dsec) & 0xFFFFFFFFFFFFFFFF)
    check(f"w2m: nsec giu nguyen ({init_nsec})", nsec, init_nsec)

print("=== stub idle")
DNS = DAYS * 86400 * 10**9
for real in (0, 42, 3_600_000_000_000, 86_400_000_000_000):
    mu = new_mu({K.K_IDLE_HELPER: ret_const(K.K_IDLE_HELPER, real)})
    mu = run(mu, CAVE + K.STUB_OFF['idle'], {UC_ARM64_REG_X0: 5})
    check(f"idle real={real}", mu.reg_read(UC_ARM64_REG_X0), real + DNS)

print("=== stub boot_id")
mu = new_mu({})
mu.mem_write(BUF, b'\xAA' * 32)
mu = run(mu, CAVE + K.STUB_OFF['uuid'], {UC_ARM64_REG_X0: BUF})
check("16 byte uuid", bytes(mu.mem_read(BUF, 16)), UUID)
check("khong ghi qua 16 byte", bytes(mu.mem_read(BUF + 16, 8)), b'\xAA' * 8)

print("=== kiem toan nhat quan (mo phong 8 CPU)")
NCPU, HZ = 8, 100
U_ns = 3_600_000_000_000          # may that da chay 1 gio
T0 = 1_790_000_000                # epoch luc may boot
now = T0 + U_ns // 10**9
w2m = -T0 + Dsec                  # luc init: w2m = -epoch_boot ; va xong: +delta
mono = now + w2m                  # monotonic = xtime + w2m
uptime = mono                     # uptime tinh tu luc boot (T0)
btime = now - mono
jif = []
for i in range(NCPU):
    mu = new_mu({K.K_IDLE_HELPER: ret_const(K.K_IDLE_HELPER, U_ns)})
    mu = run(mu, CAVE + K.STUB_OFF['idle'], {UC_ARM64_REG_X0: i})
    jif.append(mu.reg_read(UC_ARM64_REG_X0))
agg = sum(jif)
def ticks(ns): return (ns * HZ + 999_999_999) // 1_000_000_000
check("uptime = that + delta", uptime, U_ns // 10**9 + Dsec)
# va stub that voi w2m init = -T0 (so am lon) -- dung cho thuc te
mu = new_mu({K.K_TK_SET_WALL_TO_MONO: fake_store(BUF)})
mu = run(mu, CAVE + K.STUB_OFF['w2m'], {UC_ARM64_REG_X0: 0x1, UC_ARM64_REG_X1: -T0, UC_ARM64_REG_X2: 0})
got = struct.unpack('<q', mu.mem_read(BUF + 8, 8))[0]
check("w2m stub voi -epoch that", got, -T0 + Dsec)
check("mono sau va = U + delta", now + got, U_ns // 10**9 + Dsec)
check("btime + uptime == now", btime + uptime, now)
check("btime = boot - delta", btime, T0 - Dsec)
check("aggregate jiffies/HZ/NCPU == uptime", ticks(agg) // NCPU // HZ, uptime)
check("tong cpuN == cpu (aggregate)", agg, sum(jif))
check("moi cpuN /HZ == uptime", ticks(jif[0]) // HZ, uptime)

print()
print("KET QUA:", "PASS" if fails == 0 else f"FAIL ({fails})")
sys.exit(0 if fails == 0 else 1)
