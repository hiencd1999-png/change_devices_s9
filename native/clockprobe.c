/* OTIS clock probe v4 - in ra TAT CA cac nguon thoi gian ma app co the doc.
 *
 * Muc dich: kiem chung tren may that sau khi flash kernel neo.
 * In ca MONOTONIC_RAW qua vDSO (dung duong app dung) va qua syscall.
 *
 * Freestanding (khong libc) -> chay thang trong /data/local/tmp:
 *     adb push otis_clockprobe /data/local/tmp/ && adb shell chmod 755 /data/local/tmp/otis_clockprobe
 *     adb shell /data/local/tmp/otis_clockprobe
 *
 * Build (khong can NDK):
 *     zig cc -target aarch64-linux-android -nostdlib -static -O2 \
 *            -Wl,-e,_start -o otis_clockprobe clockprobe.c
 */

typedef unsigned long u64;
typedef long i64;

#define CLOCK_REALTIME       0
#define CLOCK_MONOTONIC      1
#define CLOCK_MONOTONIC_RAW  4
#define CLOCK_BOOTTIME       7

struct ts { i64 sec; i64 nsec; };

#ifdef __aarch64__
#define NR_write 64
#define NR_openat 56
#define NR_read 63
#define NR_exit 93
#define NR_clock_gettime 113
#define VDSO_NAME "__kernel_clock_gettime"
#else
#define NR_write 1
#define NR_openat 257
#define NR_read 0
#define NR_exit 60
#define NR_clock_gettime 228
#define VDSO_NAME "__vdso_clock_gettime"
#endif

static long sc3(long n, long a, long b, long c) {
#ifdef __aarch64__
    register long x8 asm("x8") = n;
    register long x0 asm("x0") = a;
    register long x1 asm("x1") = b;
    register long x2 asm("x2") = c;
    asm volatile("svc #0" : "+r"(x0) : "r"(x8), "r"(x1), "r"(x2) : "memory");
    return x0;
#else
    register long rax asm("rax") = n;
    register long rdi asm("rdi") = a;
    register long rsi asm("rsi") = b;
    register long rdx asm("rdx") = c;
    asm volatile("syscall" : "+r"(rax) : "r"(rdi), "r"(rsi), "r"(rdx) : "rcx", "r11", "memory");
    return rax;
#endif
}

static long sys_write(const char *s, long n) { return sc3(NR_write, 1, (long)s, n); }
static long sys_openat(const char *p) { return sc3(NR_openat, -100, (long)p, 0); }
static long sys_read(long fd, void *buf, long n) { return sc3(NR_read, fd, (long)buf, n); }
static long sys_clock(long id, struct ts *t) { return sc3(NR_clock_gettime, id, (long)t, 0); }
static void sys_exit(long c) { sc3(NR_exit, c, 0, 0); for (;;) { } }

static long slen(const char *s) { long n = 0; while (s[n]) n++; return n; }
static void puts_(const char *s) { sys_write(s, slen(s)); }
static void putnum(u64 v) {
    char b[24]; int n = 0;
    if (!v) b[n++] = '0';
    while (v) { b[n++] = (char)('0' + (v % 10)); v /= 10; }
    for (int i = 0; i < n; i++) sys_write(&b[n - 1 - i], 1);
}
static void putnsec_padded(i64 v) {
    char b[9];
    for (int i = 8; i >= 1; i--) { b[i] = (char)('0' + (v % 10)); v /= 10; }
    b[0] = '.';
    sys_write(b, 9);
}

static void print_clock(const char *label, i64 sec, i64 nsec) {
    puts_(label); puts_(" = ");
    putnum((u64)sec); putnsec_padded(nsec); puts_("\n");
}

/* ---------- doc file trong /proc (freestanding) ---------- */
static char fbuf[65536];
static long slurp(const char *path) {
    long fd = sys_openat(path);
    if (fd < 0) return -1;
    long total = 0;
    for (;;) {
        long n = sys_read(fd, fbuf + total, sizeof(fbuf) - 1 - total);
        if (n <= 0) break;
        total += n;
        if (total >= (long)sizeof(fbuf) - 1) break;
    }
    fbuf[total] = 0;
    return total;
}

/* lay so nguyen dau tien trong chuoi */
static u64 first_uint(const char *s, const char **endp) {
    u64 v = 0; int hit = 0;
    while (*s && (*s < '0' || *s > '9')) s++;
    while (*s >= '0' && *s <= '9') { v = v * 10 + (u64)(*s - '0'); s++; hit = 1; }
    if (!hit) { if (endp) *endp = s; return 0; }
    if (endp) *endp = s;
    return v;
}

/* field thu N trong /proc/self/stat (field 22 = starttime) */
static u64 stat_field(const char *s, int want) {
    int f = 1;
    while (*s && f < want) {
        if (*s == ')') { s++; f = 2; break; }
        s++;
    }
    while (*s && f < want) {
        while (*s == ' ') s++;
        if (!*s) break;
        f++;
        while (*s && *s != ' ') s++;
    }
    return first_uint(s, 0);
}

/* ---------- vDSO ---------- */
static u64 vdso_base = 0;

/* doc /proc/self/auxv (cap type/value 16 byte) -> tim AT_SYSINFO_EHDR (33) */
static u64 abuf[512];
static void parse_auxv(void) {
    long fd = sys_openat("/proc/self/auxv");
    if (fd < 0) return;
    long n = sys_read(fd, abuf, sizeof(abuf));
    if (n <= 0) return;
    for (long i = 0; i + 1 < n / 8; i += 2) {
        if (abuf[i] == 33) { vdso_base = abuf[i + 1]; return; }
        if (abuf[i] == 0) return;
    }
}

/* tra symbol trong ELF dynsym cua vDSO -> dia chi ham */
static void *vdso_sym(const char *name) {
    unsigned char *base = (unsigned char *)vdso_base;
    if (!base) return 0;
    u64 e_shoff = *(u64 *)(base + 0x28);
    unsigned short e_shentsize = *(unsigned short *)(base + 0x3A);
    unsigned short e_shnum = *(unsigned short *)(base + 0x3C);
    if (!e_shoff || !e_shnum) return 0;
    unsigned char *dynsym = 0, *dynstr = 0;
    u64 symcnt = 0;
    for (int i = 0; i < e_shnum; i++) {
        unsigned char *sh = base + e_shoff + (u64)i * e_shentsize;
        unsigned int type = *(unsigned int *)(sh + 4);
        if (type == 11) { /* SHT_DYNSYM */
            u64 off = *(u64 *)(sh + 0x18);
            u64 size = *(u64 *)(sh + 0x20);
            unsigned int link = *(unsigned int *)(sh + 0x28);
            unsigned char *ls = base + e_shoff + (u64)link * e_shentsize;
            u64 stroff = *(u64 *)(ls + 0x18);
            dynsym = base + off;
            dynstr = base + stroff;
            symcnt = size / 24;
            break;
        }
    }
    if (!dynsym) return 0;
    for (u64 i = 0; i < symcnt; i++) {
        unsigned char *s = dynsym + i * 24;
        unsigned int nm = *(unsigned int *)s;
        u64 val = *(u64 *)(s + 8);
        const char *sn = (const char *)(dynstr + nm);
        const char *a = sn, *b = name;
        while (*a && *b && *a == *b) { a++; b++; }
        if (!*a && !*b) return (void *)(base + val);
    }
    return 0;
}

typedef long (*cg_t)(int, struct ts *);

void start_body(void) {
    parse_auxv();

    struct ts rt = {0, 0}, mo = {0, 0}, bt = {0, 0}, rs = {0, 0}, rv = {0, 0};
    sys_clock(CLOCK_REALTIME, &rt);
    sys_clock(CLOCK_MONOTONIC, &mo);
    sys_clock(CLOCK_BOOTTIME, &bt);
    long rawok = sys_clock(CLOCK_MONOTONIC_RAW, &rs);

    cg_t cg = (cg_t)vdso_sym(VDSO_NAME);
    long vdok = -1;
    if (cg) vdok = cg(CLOCK_MONOTONIC_RAW, &rv);

    puts_("OTIS-PROBE v4\n");
    print_clock("REALTIME       ", rt.sec, rt.nsec);
    print_clock("MONOTONIC      ", mo.sec, mo.nsec);
    print_clock("BOOTTIME       ", bt.sec, bt.nsec);
    if (rawok == 0) print_clock("MONOTONIC_RAW  ", rs.sec, rs.nsec);
    else puts_("MONOTONIC_RAW   = (syscall loi)\n");
    if (vdok == 0) print_clock("MONOTONIC_RAW_v", rv.sec, rv.nsec);
    else puts_("MONOTONIC_RAW_v = (khong goi duoc vDSO)\n");

    long n = slurp("/proc/uptime");
    if (n > 0) {
        u64 up = first_uint(fbuf, 0);
        puts_("/proc/uptime   = "); putnum(up); puts_("\n");
    } else puts_("/proc/uptime   = (khong doc duoc)\n");

    n = slurp("/proc/stat");
    if (n > 0) {
        const char *p = fbuf;
        while (*p) {
            if (p[0] == 'b' && p[1] == 't' && p[2] == 'i' && p[3] == 'm') {
                u64 bt2 = first_uint(p, 0);
                puts_("btime          = "); putnum(bt2); puts_("\n");
                break;
            }
            while (*p && *p != '\n') p++;
            if (*p) p++;
        }
    }

    n = slurp("/proc/self/stat");
    if (n > 0) {
        u64 st = stat_field(fbuf, 22);
        puts_("self starttime = "); putnum(st); puts_(" (jiffies)\n");
    }

    /* ket luan nhanh: RAW phai xap xi MONOTONIC (lech < 60s) */
    i64 d1 = mo.sec - rs.sec;
    if (rawok == 0) {
        if (d1 < 0) d1 = -d1;
        puts_(d1 <= 60 ? "KET LUAN: RAW khop MONOTONIC -> da an\n"
                       : "KET LUAN: RAW LECH MONOTONIC -> chua an\n");
    }
    if (vdok == 0 && rawok == 0) {
        i64 d2 = rs.sec - rv.sec;
        if (d2 < 0) d2 = -d2;
        puts_(d2 <= 2 ? "KET LUAN: vDSO khop syscall -> patch vDSO ok\n"
                      : "KET LUAN: vDSO KHAC syscall -> patch vDSO chua an\n");
    }
    sys_exit(0);
}

#ifdef __x86_64__
/* x86_64: luc entry rsp%16==0, ABI lai doi 8 -> can can lai truoc khi vao than ham,
 * neu khong movaps se fault. Tren arm64 khong co van de nay. */
__attribute__((naked, noreturn)) void _start(void) {
    asm volatile("and $-16, %rsp\n\tcall start_body\n\thlt");
}
#else
void _start(void) { start_body(); }
#endif
