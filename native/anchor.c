/*
 * time anchor v2 - neo moc thoi gian he thong ve mot thoi diem boot gia dinh.
 *
 * Vi sao can: sau khi doi profile, may vua reboot nen /proc/uptime va
 * SystemClock chi vai phut, trong khi ho so khai "may da dung N ngay".
 * Thu vien nay chặn 2 duong:
 *   1) libc clock_gettime  -> CLOCK_MONOTONIC / BOOTTIME / MONOTONIC_RAW
 *   2) libc open/openat/fopen -> /proc/uptime, /proc/stat (btime + jiffies),
 *      /proc/sys/kernel/random/boot_id  (tra ve memfd, khong can mount, khong can root)
 * CLOCK_REALTIME giu nguyen.
 *
 * Dac tinh:
 *   - Khong phu thuoc libc: chi dung syscall truc tiep (aarch64: svc #0).
 *     Khong co symbol ngoai -> .so luon load duoc, khong so BIND_NOW loi.
 *   - Tu tim dia chi ham bang cach doc /proc/self/maps + parse ELF .dynsym.
 *   - Moc neo doc tu (uu tien truoc):
 *       /system/etc/otis_anchor.conf     (system_file -> moi domain doc duoc)
 *       /data/local/tmp/.otispc_anchor   (ban cu, duong lui)
 *     Dong 1: <boot_epoch_giay>   Dong 2 (tuy chon): <boot_id>
 *   - Kill switch: co file /system/etc/otis_anchor_off -> khong lam gi.
 *   - Khong co file neo / file sai -> khong lam gi (im lang, an toan).
 *
 * Build: xem native/build.sh (zig cc hoac NDK clang).
 */

typedef unsigned char      u8;
typedef unsigned short     u16;
typedef unsigned int       u32;
typedef unsigned long      u64;
typedef long               i64;

#ifndef TA_CFG_MAIN
#define TA_CFG_MAIN "/system/etc/otis_anchor.conf"
#endif
#ifndef TA_CFG_ALT
#define TA_CFG_ALT  "/data/local/tmp/.otispc_anchor"
#endif
#ifndef TA_KILL
#define TA_KILL     "/system/etc/otis_anchor_off"
#endif
#ifndef TA_STATUS_FILE
#define TA_STATUS_FILE "/data/local/tmp/.otispc_anchor_status"
#endif

/* ----------------------------------------------------------- syscall layer */
#if defined(TA_HOST)
#include <dlfcn.h>
#include <fcntl.h>
#include <stdlib.h>
#include <sys/mman.h>
#include <sys/types.h>
#include <time.h>
#include <string.h>
#include <unistd.h>
#define SYS_read         0
#define SYS_write        1
#define SYS_openat       257
#define SYS_close        3
#define SYS_mmap         9
#define SYS_mprotect     10
#define SYS_lseek        8
#define SYS_munmap       11
#define SYS_getpid       39
#define TA_SYS_MEMFD     319
#else
#define SYS_read         63
#define SYS_write        64
#define SYS_openat       56
#define SYS_close        57
#define SYS_mmap         222
#define SYS_mprotect     226
#define SYS_lseek        62
#define SYS_munmap       215
#define SYS_getpid       172
#define TA_SYS_MEMFD     279
#endif
#define SYS_clock_gettime 113

#define AT_FDCWD_        (-100)
#define O_RDONLY_        0
#define O_WRONLY_        1
#define O_CREAT_         0100
#define O_TRUNC_         01000
#define O_ACCMODE_       3
#define SEEK_END_        2
#define SEEK_SET_        0
#define PROT_READ_       1
#define PROT_WRITE_      2
#define PROT_EXEC_       4
#define MAP_PRIVATE_     2
#define CLOCK_REALTIME_  0
#define CLOCK_MONOTONIC_ 1
#define CLOCK_MONOTONIC_RAW_ 4
#define CLOCK_BOOTTIME_  7

extern int __real_clock_gettime(int, void *);
static int openat_(int dirfd, const char *p, int flags, int mode);

static long ta_sys7(long n, long a, long b, long c, long d, long e, long f)
{
#if defined(TA_HOST)
    (void)n;
    /* host: dùng libc cho tiện test, cùng ngữ nghĩa */
    switch (n) {
    case SYS_openat:  return (long)openat_((int)a, (const char *)b, (int)c, (int)d);
    case SYS_read:    return (long)read((int)a, (void *)b, (size_t)c);
    case SYS_write:   return (long)write((int)a, (const void *)b, (size_t)c);
    case SYS_close:   return (long)close((int)a);
    case SYS_mmap:    return (long)mmap((void *)a, (size_t)b, (int)c, (int)d, (int)e, (i64)f);
    case SYS_mprotect:return (long)mprotect((void *)a, (size_t)b, (int)c);
    case SYS_lseek:   return (long)lseek((int)a, (long)b, (int)c);
    case SYS_getpid:  return (long)getpid();
    case SYS_clock_gettime: return (long)__real_clock_gettime((int)a, (void *)b);
    case TA_SYS_MEMFD:return (long)memfd_create((const char *)a, (unsigned)b);
    }
    return -1;
#else
    register long x8 asm("x8") = n;
    register long x0 asm("x0") = a;
    register long x1 asm("x1") = b;
    register long x2 asm("x2") = c;
    register long x3 asm("x3") = d;
    register long x4 asm("x4") = e;
    register long x5 asm("x5") = f;
    asm volatile("svc #0"
                 : "+r"(x0)
                 : "r"(x8), "r"(x1), "r"(x2), "r"(x3), "r"(x4), "r"(x5)
                 : "memory");
    return x0;
#endif
}

static long ta_sys(long n, long a, long b, long c, long d, long e)
{
    return ta_sys7(n, a, b, c, d, e, 0);
}

#if defined(TA_HOST)
static int openat_(int dirfd, const char *p, int flags, int mode)
{
    return openat(dirfd, p, flags, (mode_t)mode);
}
#endif

/* ------------------------------------------------------------- tiny string */
static int ta_strlen(const char *s) { int n = 0; while (s[n]) n++; return n; }

static int ta_streq(const char *a, const char *b)
{
    while (*a && *a == *b) { a++; b++; }
    return *a == *b;
}

static int ta_strnmatch(const char *s, const char *pat, int n)
{
    for (int i = 0; i < n; i++) {
        if (!s[i]) return 0;
        if (pat[i] != '?' && s[i] != pat[i]) return 0;
    }
    return 1;
}

static void ta_memcpy(void *d, const void *s, u64 n)
{
    u8 *dd = (u8 *)d; const u8 *ss = (const u8 *)s;
    for (u64 i = 0; i < n; i++) dd[i] = ss[i];
}

static void ta_memset(void *d, u8 v, u64 n)
{
    u8 *dd = (u8 *)d;
    for (u64 i = 0; i < n; i++) dd[i] = v;
}

/* ---------------------------------------------------------------- file I/O */
static int ta_open_ro(const char *path)
{
    return (int)ta_sys(SYS_openat, AT_FDCWD_, (long)path, O_RDONLY_, 0, 0);
}

/* đọc tối đa cap-1 byte, trả về số byte đọc được (0 = lỗi) */
static int ta_read_all(const char *path, char *buf, int cap)
{
    int fd = ta_open_ro(path);
    if (fd < 0) return 0;
    int total = 0;
    for (;;) {
        long n = ta_sys(SYS_read, fd, (long)(buf + total), cap - 1 - total, 0, 0);
        if (n <= 0) break;
        total += (int)n;
        if (total >= cap - 1) break;
    }
    ta_sys(SYS_close, fd, 0, 0, 0, 0);
    buf[total] = 0;
    return total;
}

static void ta_write_file(const char *path, const char *text, int len)
{
    int fd = (int)ta_sys(SYS_openat, AT_FDCWD_, (long)path,
                         O_WRONLY_ | O_CREAT_ | O_TRUNC_, 0644, 0);
    if (fd < 0) return;
    ta_sys(SYS_write, fd, (long)text, len, 0, 0);
    ta_sys(SYS_close, fd, 0, 0, 0, 0);
}

/* ---------------------------------------------------------------- helpers  */
static u64 ta_now_ns(int clk)
{
    u64 ts[2] = {0, 0};
    if (ta_sys(SYS_clock_gettime, clk, (long)ts, 0, 0, 0) != 0) return 0;
    return ts[0] * 1000000000ULL + ts[1];
}

static long ta_parse_long(const char *s)
{
    long v = 0; int neg = 0;
    while (*s == ' ' || *s == '\t') s++;
    if (*s == '-') { neg = 1; s++; }
    while (*s >= '0' && *s <= '9') { v = v * 10 + (*s - '0'); s++; }
    return neg ? -v : v;
}

/* ghi số thập phân vào buf, trả về số byte đã ghi */
static int ta_utoa(u64 v, char *b)
{
    char t[24]; int n = 0;
    if (!v) t[n++] = '0';
    while (v) { t[n++] = (char)('0' + (v % 10)); v /= 10; }
    for (int i = 0; i < n; i++) b[i] = t[n - 1 - i];
    return n;
}

static int ta_append(char *out, int o, int cap, const char *s)
{
    while (*s && o < cap - 1) out[o++] = *s++;
    return o;
}

static int ta_append_num(char *out, int o, int cap, u64 v)
{
    char nb[24];
    int n = ta_utoa(v, nb);
    for (int i = 0; i < n && o < cap - 1; i++) out[o++] = nb[i];
    return o;
}

/* ------------------------------------------------------------- ELF parsing */
typedef struct {
    u64 base;          /* địa chỉ load của module */
    u64 sym_off;       /* st_value của symbol tìm được (offset trong file ảo) */
    int ok;
    int reason;
} ta_sym_t;

/* tìm base của libc trong /proc/self/maps */
static int ta_find_libc(u64 *base, char *path_out, int path_cap)
{
    static char maps[64 * 1024];
    int n = ta_read_all("/proc/self/maps", maps, sizeof(maps));
    if (n <= 0) return 0;

    char *p = maps;
    while (p && *p) {
        char *eol = p;
        while (*eol && *eol != '\n') eol++;

        /* "start-end perms offset dev inode  path" */
        u64 start = 0, off = 0;
        char *q = p;
        while (*q && *q != '-') { if (*q >= '0' && *q <= '9') start = start * 16 + (u64)(*q - '0'); q++; }
        if (*q == '-') {
            q++;
            while (*q && *q != ' ') q++;
        }
        /* bỏ perm */
        while (*q == ' ') q++;
        while (*q && *q != ' ') q++;
        /* offset */
        while (*q == ' ') q++;
        while (*q && *q != ' ' && *q != '\n') {
            if (*q >= '0' && *q <= '9') off = off * 16 + (u64)(*q - '0');
            else if (*q >= 'a' && *q <= 'f') off = off * 16 + (u64)(*q - 'a' + 10);
            else if (*q >= 'A' && *q <= 'F') off = off * 16 + (u64)(*q - 'A' + 10);
            q++;
        }
        while (*q == ' ') q++;
        while (*q && *q != ' ') q++;   /* dev */
        while (*q == ' ') q++;
        while (*q && *q != ' ') q++;   /* inode */
        while (*q == ' ') q++;

        char *fname = q;
        int flen = 0;
        while (fname[flen] && fname[flen] != '\n') flen++;

        /* chỉ lấy mapping có offset 0 (ELF header) và tên chứa libc.so */
        if (off == 0 && flen > 0) {
            int has_libc = 0;
            for (int i = 0; i + 6 < flen; i++) {
                if (ta_strnmatch(fname + i, "libc.so", 7)) { has_libc = 1; break; }
            }
            if (has_libc) {
                *base = start;
                int cp = flen < path_cap - 1 ? flen : path_cap - 1;
                ta_memcpy(path_out, fname, (u64)cp);
                path_out[cp] = 0;
                return 1;
            }
        }
        p = (*eol == '\n') ? eol + 1 : eol;
        if (!*p) break;
    }
    return 0;
}

static u64 ta_vaddr_to_off(const u8 *img, u64 phoff, u16 phnum, u64 vaddr)
{
    for (u16 i = 0; i < phnum; i++) {
        const u8 *ph = img + phoff + (u64)i * 56;
        u32 type = *(const u32 *)(ph + 0);
        u64 p_off = *(const u64 *)(ph + 8);
        u64 p_vaddr = *(const u64 *)(ph + 16);
        u64 p_filesz = *(const u64 *)(ph + 32);
        if (type == 1 /* PT_LOAD */ && vaddr >= p_vaddr && vaddr < p_vaddr + p_filesz)
            return p_off + (vaddr - p_vaddr);
    }
    return 0;
}

/* đọc .dynsym của file ELF trên đĩa, tìm symbol theo tên */
static int ta_elf_find(const char *path, const char *want, u64 *value_out)
{
    int fd = ta_open_ro(path);
    if (fd < 0) return 0;
    long size = ta_sys(SYS_lseek, fd, 0, SEEK_END_, 0, 0);
    if (size <= 0) { ta_sys(SYS_close, fd, 0, 0, 0, 0); return 0; }

    long map = ta_sys7(SYS_mmap, 0, size, PROT_READ_, MAP_PRIVATE_, fd, 0);
    ta_sys(SYS_close, fd, 0, 0, 0, 0);
    if (map < 0) return 0;

    const u8 *img = (const u8 *)map;
    /* ELF64 header */
    if (size < 64 || img[0] != 0x7f || img[1] != 'E' || img[2] != 'L' || img[3] != 'F')
        return 0;

    u64 phoff = *(const u64 *)(img + 0x20);
    u16 phnum = *(const u16 *)(img + 0x38);

    u64 dyn_vaddr = 0, dyn_size = 0;
    for (u16 i = 0; i < phnum; i++) {
        const u8 *ph = img + phoff + (u64)i * 56;
        if (*(const u32 *)(ph + 0) == 2 /* PT_DYNAMIC */) {
            dyn_vaddr = *(const u64 *)(ph + 16);
            dyn_size = *(const u64 *)(ph + 32);
        }
    }
    if (!dyn_vaddr) return 0;
    u64 dyn_off = ta_vaddr_to_off(img, phoff, phnum, dyn_vaddr);
    if (!dyn_off) dyn_off = dyn_vaddr;   /* fallback */

    u64 symtab = 0, strtab = 0, hash = 0, gnu_hash = 0;
    for (u64 o = dyn_off; o + 16 <= dyn_off + dyn_size; o += 16) {
        i64 tag = *(const i64 *)(img + o);
        u64 val = *(const u64 *)(img + o + 8);
        if (tag == 0) break;
        if (tag == 5) strtab = val;
        else if (tag == 6) symtab = val;
        else if (tag == 4) hash = val;
        else if ((u64)tag == 0x6ffffef5ULL) gnu_hash = val;
    }
    if (!symtab || !strtab) return 0;

    u64 sym_off = ta_vaddr_to_off(img, phoff, phnum, symtab);
    u64 str_off = ta_vaddr_to_off(img, phoff, phnum, strtab);
    if (!sym_off || !str_off) return 0;

    u64 nsyms = 0;
    if (hash) {
        u64 h_off = ta_vaddr_to_off(img, phoff, phnum, hash);
        if (h_off) nsyms = *(const u32 *)(img + h_off + 4);   /* nchain */
    } else if (gnu_hash) {
        u64 g_off = ta_vaddr_to_off(img, phoff, phnum, gnu_hash);
        if (g_off) {
            u32 nbuckets = *(const u32 *)(img + g_off + 0);
            u32 symoffset = *(const u32 *)(img + g_off + 4);
            u32 bloom_size = *(const u32 *)(img + g_off + 8);
            u64 buckets = g_off + 16 + (u64)bloom_size * 8;
            u32 maxsym = symoffset;
            for (u32 i = 0; i < nbuckets; i++) {
                u32 b = *(const u32 *)(img + buckets + (u64)i * 4);
                if (b > maxsym) maxsym = b;
            }
            if (maxsym == 0) return 0;
            u64 chain = buckets + (u64)nbuckets * 4;
            u32 idx = maxsym;
            for (u32 guard = 0; guard < 200000; guard++) {
                u32 v = *(const u32 *)(img + chain + (u64)(idx - symoffset) * 4);
                if (v & 1) break;
                idx++;
            }
            nsyms = (u64)idx + 1;
        }
    }
    if (!nsyms) return 0;

    for (u64 i = 0; i < nsyms; i++) {
        const u8 *sym = img + sym_off + i * 24;
        u32 name_off = *(const u32 *)(sym + 0);
        u16 shndx = *(const u16 *)(sym + 6);
        u64 value = *(const u64 *)(sym + 8);
        if (shndx == 0 || !value || !name_off) continue;
        const char *nm = (const char *)(img + str_off + name_off);
        if (ta_streq(nm, want)) { *value_out = value; return 1; }
    }
    return 0;
}

/* ------------------------------------------------------------ anchor state */
static u64 g_anchor;          /* epoch boot gia dinh           */
static char g_boot_id[40];    /* boot_id khai bao (co the rong) */
static int g_anchor_valid;
static int g_rel_mode;        /* 1 = neo tuong doi (giay), 0 = epoch tuyet doi */
static u64 g_rel_secs;        /* so giay muon may bao da chay */

/* doc cau hinh tu 1 file; tra ve 1 neu doc duoc moc hop le
 *
 * Dinh dang file (2 dong):
 *   dong 1:  <epoch>        -> neo tuyet doi: may bao da chay tu moc nay
 *            R<giay>        -> neo tuong doi: luon bao "da chay <giay>",
 *                              khong phu thuoc dong ho luc cai dat
 *   dong 2:  <boot_id>      -> giu nguyen qua cac lan reboot
 */
static int ta_read_cfg(const char *path)
{
    static char buf[256];
    int n = ta_read_all(path, buf, sizeof(buf));
    if (n <= 0) return 0;

    int rel = (buf[0] == 'R' || buf[0] == 'r');
    long a = ta_parse_long(rel ? buf + 1 : buf);
    if (a <= 0) return 0;

    if (rel) {
        if ((u64)a > 400ULL * 86400ULL) return 0;
        g_rel_mode = 1;
        g_rel_secs = (u64)a;
    } else {
        g_rel_mode = 0;
        g_anchor = (u64)a;
    }

    /* dong 2 = boot_id (uuid 36 ky tu) */
    char *p = buf;
    while (*p && *p != '\n') p++;
    if (*p == '\n') {
        p++;
        int i = 0;
        while (*p && *p != '\n' && *p != '\r' && i < (int)sizeof(g_boot_id) - 1)
            g_boot_id[i++] = *p++;
        g_boot_id[i] = 0;
    }
    return 1;
}

static int ta_load_cfg(void)
{
    if (ta_read_cfg(TA_CFG_MAIN)) return 1;
    if (ta_read_cfg(TA_CFG_ALT)) return 1;
    return 0;
}

/* ------------------------------------------------------- /proc content mocks */
#define TA_BUF_STAT 65536

static u64 g_delta_ns;
static u64 g_next_check;

/* /proc/uptime: "<uptime_giay>.<centi> <idle>.<centi>\n" */
static int ta_build_uptime(char *out, int cap)
{
    u64 mono = ta_now_ns(CLOCK_MONOTONIC_);
    if (!mono) return 0;
    u64 up = (mono + g_delta_ns) / 1000000000ULL;
    u64 centi = ((mono + g_delta_ns) % 1000000000ULL) / 10000000ULL;
    int o = 0;
    o = ta_append_num(out, o, cap, up);
    o = ta_append(out, o, cap, ".");
    if (centi < 10) o = ta_append(out, o, cap, "0");
    o = ta_append_num(out, o, cap, centi);
    o = ta_append(out, o, cap, " ");
    o = ta_append_num(out, o, cap, up);
    o = ta_append(out, o, cap, ".00\n");
    return o;
}

static int ta_build_boot_id(char *out, int cap)
{
    if (!g_boot_id[0]) return 0;
    int o = 0;
    o = ta_append(out, o, cap, g_boot_id);
    o = ta_append(out, o, cap, "\n");
    return o;
}

/* /proc/stat: doc ban that, thay btime + cong jiffies vao idle */
static int ta_build_stat(char *out, int cap)
{
    static char raw[TA_BUF_STAT];
    int n = ta_read_all("/proc/stat", raw, sizeof(raw));
    if (n <= 0) return 0;
    if (n >= (int)sizeof(raw) - 1) return 0;   /* bi cat -> khong gia */

    long djiff = (long)(g_delta_ns / 10000000ULL);   /* HZ = 100 */
    int o = 0;
    char *p = raw;
    while (*p && o < cap - 96) {
        char *eol = p;
        while (*eol && *eol != '\n') eol++;
        int len = (int)(eol - p);

        if (len > 6 && ta_strnmatch(p, "btime ", 6)) {
            o = ta_append(out, o, cap, "btime ");
            o = ta_append_num(out, o, cap, g_anchor);
            o = ta_append(out, o, cap, "\n");
        } else if (len >= 3 && ta_strnmatch(p, "cpu", 3)) {
            /* copy nguyen dong, cong djiff vao truong thu 4 (idle) */
            int tok = 0, i = 0;
            while (i < len && o < cap - 32) {
                if (p[i] == ' ') { out[o++] = p[i++]; continue; }
                /* bat dau 1 token */
                int st = i;
                while (i < len && p[i] != ' ') i++;
                int tl = i - st;
                if (tok >= 1 && tok <= 10) {
                    u64 v = 0;
                    for (int k = st; k < i; k++)
                        if (p[k] >= '0' && p[k] <= '9') v = v * 10 + (u64)(p[k] - '0');
                    if (tok == 4) v += (u64)djiff;      /* truong thu 4 sau label */
                    o = ta_append_num(out, o, cap, v);
                } else {
                    for (int k = st; k < i && o < cap - 2; k++) out[o++] = p[k];
                }
                tok++;
                (void)tl;
            }
            o = ta_append(out, o, cap, "\n");
        } else {
            for (int k = 0; k < len && o < cap - 2; k++) out[o++] = p[k];
            o = ta_append(out, o, cap, "\n");
        }
        p = (*eol == '\n') ? eol + 1 : eol;
        if (!*p) break;
    }
    return o;
}

/* tao memfd chua noi dung gia cho path; -1 neu khong khop */
static int ta_proc_fd(const char *path, int want_stat)
{
    static char buf[TA_BUF_STAT + 256];
    int n = 0;

    if (!g_delta_ns) return -1;

    if (ta_streq(path, "/proc/uptime")) {
        n = ta_build_uptime(buf, sizeof(buf));
    } else if (ta_streq(path, "/proc/sys/kernel/random/boot_id")) {
        n = ta_build_boot_id(buf, sizeof(buf));
    } else if (want_stat && ta_streq(path, "/proc/stat")) {
        n = ta_build_stat(buf, sizeof(buf));
    }
    if (n <= 0) return -1;

    int fd = (int)ta_sys7(TA_SYS_MEMFD, (long)"otis", 0, 0, 0, 0, 0);
    if (fd < 0) return -1;
    long w = ta_sys(SYS_write, fd, (long)buf, n, 0, 0);
    if (w != n) { ta_sys(SYS_close, fd, 0, 0, 0, 0); return -1; }
    ta_sys(SYS_lseek, fd, 0, SEEK_SET_, 0, 0);
    return fd;
}

/* ------------------------------------------------------------------- hooks */
static int (*g_real_cgt)(int, void *);
static int (*g_real_open)(const char *, int, unsigned);
static int (*g_real_openat)(int, const char *, int, unsigned);
static void *(*g_real_fopen)(const char *, const char *);
static void *(*g_real_fopen64)(const char *, const char *);
static int g_hooked;
static char g_last_why[128];
static u64 g_tramps[16];
static int g_tramp_n;

static void ta_refresh(u64 raw_mono)
{
    if (raw_mono <= g_next_check) return;
    g_next_check = raw_mono + 30ULL * 1000000000ULL;

    if (!ta_load_cfg()) {           /* khong doc duoc -> giu delta cu */
        return;
    }
    u64 real_now = ta_now_ns(CLOCK_REALTIME_);
    if (!real_now) return;

    if (g_rel_mode) {
        /* May luon bao "da chay <rel> giay" ke tu lan boot that.
         * btime = now - uptime gia -> /proc/stat va clock_gettime khop nhau,
         * khong phu thuoc dong ho luc cai dat (TWRP sai gio van dung). */
        u64 d = g_rel_secs * 1000000000ULL;
        g_delta_ns = d;
        u64 fake = raw_mono + d;
        g_anchor = (real_now > fake) ? (real_now - fake) / 1000000000ULL : 0;
        return;
    }

    i64 want = (i64)real_now - (i64)g_anchor * 1000000000LL;
    if (want < 0 || (u64)want > 400ULL * 86400ULL * 1000000000ULL) return;

    i64 d = want - (i64)raw_mono;
    /* máy đã chạy lâu hơn số ngày khai: không kéo đồng hồ lùi, giữ nguyên */
    if (d < 0) { g_delta_ns = 0; return; }
    g_delta_ns = (u64)d;
}

static int ta_hook_cgt(int clk, void *ts)
{
    int rc = g_real_cgt ? g_real_cgt(clk, ts) : -1;

    u64 raw_mono = ta_now_ns(CLOCK_MONOTONIC_);
    ta_refresh(raw_mono);

    if (rc == 0 && ts && g_delta_ns &&
        (clk == CLOCK_MONOTONIC_ || clk == CLOCK_BOOTTIME_ ||
         clk == CLOCK_MONOTONIC_RAW_ || clk == 6 || clk == 9)) {
        u64 *t = (u64 *)ts;
        u64 total = t[0] * 1000000000ULL + t[1] + g_delta_ns;
        t[0] = total / 1000000000ULL;
        t[1] = total % 1000000000ULL;
    }
    return rc;
}

static int ta_hook_open(const char *path, int flags, unsigned mode)
{
    if (path && (flags & O_ACCMODE_) == O_RDONLY_ && !(flags & O_CREAT_)) {
        int fd = ta_proc_fd(path, 1);
        if (fd >= 0) return fd;
    }
    return g_real_open ? g_real_open(path, flags, mode) : -1;
}

static int ta_hook_openat(int dirfd, const char *path, int flags, unsigned mode)
{
    if (path && dirfd == AT_FDCWD_ &&
        (flags & O_ACCMODE_) == O_RDONLY_ && !(flags & O_CREAT_)) {
        int fd = ta_proc_fd(path, 1);
        if (fd >= 0) return fd;
    }
    return g_real_openat ? g_real_openat(dirfd, path, flags, mode) : -1;
}

static void *ta_hook_fopen(const char *path, const char *mode)
{
    if (path && mode && (mode[0] == 'r') && !(mode[1] == '+' || mode[2] == '+')) {
        int fd = ta_proc_fd(path, 1);
        if (fd >= 0) {
            char fdp[64];
            int o = ta_append(fdp, 0, sizeof(fdp), "/proc/self/fd/");
            o = ta_append_num(fdp, o, sizeof(fdp), (u64)fd);
            void *f = g_real_fopen ? g_real_fopen(fdp, mode) : 0;
            ta_sys(SYS_close, fd, 0, 0, 0, 0);
            if (f) return f;
        }
    }
    return g_real_fopen ? g_real_fopen(path, mode) : 0;
}

static void *ta_hook_fopen64(const char *path, const char *mode)
{
    if (path && mode && (mode[0] == 'r') && !(mode[1] == '+' || mode[2] == '+')) {
        int fd = ta_proc_fd(path, 1);
        if (fd >= 0) {
            char fdp[64];
            int o = ta_append(fdp, 0, sizeof(fdp), "/proc/self/fd/");
            o = ta_append_num(fdp, o, sizeof(fdp), (u64)fd);
            void *f = g_real_fopen64 ? g_real_fopen64(fdp, mode) : 0;
            ta_sys(SYS_close, fd, 0, 0, 0, 0);
            if (f) return f;
        }
    }
    return g_real_fopen64 ? g_real_fopen64(path, mode) : 0;
}

/* -------------------------------------------------------------- patch code */
/* Chien luoc: ghi dung 4 byte tai entry = "b trampoline" (B range +-128MB).
 *   - Khong bao gio ghi de len ham ke ben (ham 4 byte cung hook duoc).
 *   - Trampoline dat gan target (mmap hint) de lenh B voi toi.
 *   - Relocate ADRP/ADR/LDR-literal va cac lenh nhay truoc khi copy:
 *       ADRP/ADR   -> tinh lai trang theo PC moi
 *       LDR lit    -> chep hang so xuong literal pool cua trampoline
 *       B.cond/CBZ/TBZ -> dao dieu kien nhay qua 1 lenh + B toi dich goc
 *   - Gap ret/br/b thi dung (khong can nhay ve).
 */

#if !defined(TA_HOST)
static void ta_flush_icache(u64 addr, u64 len)
{
    u64 a0 = addr & ~63ULL;
    u64 end = addr + len;
    for (u64 a = a0; a < end; a += 64)
        asm volatile("dc cvau, %0" :: "r"(a) : "memory");
    asm volatile("dsb ish" ::: "memory");
    for (u64 a = a0; a < end; a += 64)
        asm volatile("ic ivau, %0" :: "r"(a) : "memory");
    asm volatile("dsb ish\nisb" ::: "memory");
}
#endif

static void ta_setwhy(char *why, int cap, const char *s)
{
    int i = 0;
    while (s[i] && i < cap - 1) { why[i] = s[i]; i++; }
    why[i] = 0;
}

static i64 ta_sext(u64 v, int bits)
{
    u64 m = 1ULL << (bits - 1);
    return (i64)((v ^ m) - m);
}

static u32 ta_enc_b(u64 pc, u64 dest)
{
    i64 off = ((i64)dest - (i64)pc) >> 2;
    if (off < -(1LL << 25) || off >= (1LL << 25)) return 0;
    return 0x14000000u | ((u32)off & 0x03FFFFFFu);
}

#define TA_LIT_OFF 512   /* literal pool trong trampoline */

#if !defined(TA_HOST)
static int ta_mmap_near(u64 target, u64 *out)
{
    const u64 sz = 8192;
    for (u64 d = 0x200000; d <= 0x4000000ULL; d <<= 1) {
        for (int sgn = -1; sgn <= 1; sgn += 2) {
            u64 hint = (sgn > 0) ? (target + d) : (target - d);
            hint &= ~0xFFFFULL;
            long r = ta_sys7(SYS_mmap, (long)hint, (long)sz,
                             PROT_READ_ | PROT_WRITE_ | PROT_EXEC_,
                             MAP_PRIVATE_ | 0x20, -1, 0);
            if (r <= 0) continue;
            i64 dist = (i64)r - (i64)target;
            if (dist < 0) dist = -dist;
            if (dist < 0x7000000LL) { *out = (u64)r; return 1; }
            ta_sys(SYS_munmap, r, (long)sz, 0, 0, 0);
        }
    }
    long r = ta_sys7(SYS_mmap, 0, (long)sz, PROT_READ_ | PROT_WRITE_ | PROT_EXEC_,
                     MAP_PRIVATE_ | 0x20, -1, 0);
    if (r > 0) {
        i64 dist = (i64)r - (i64)target;
        if (dist < 0) dist = -dist;
        if (dist < 0x7000000LL) { *out = (u64)r; return 1; }
        ta_sys(SYS_munmap, r, (long)sz, 0, 0, 0);
    }
    return 0;
}
#endif

static u64 ta_adr_dest(u64 pc, u32 w)
{
    i64 immlo = (i64)((w >> 29) & 3);
    i64 immhi = (i64)((w >> 5) & 0x7FFFF);
    i64 imm = (immhi << 2) | immlo;
    imm = ta_sext((u64)imm, 21);
    if ((w & 0x80000000u) != 0)   /* ADRP: page relative */
        return (pc & ~0xFFFULL) + (imm << 12);
    return pc + imm;              /* ADR: byte offset */
}

static u32 ta_adr_reenc(u32 w, u64 pc_new, u64 dest)
{
    i64 imm;
    if ((w & 0x80000000u) != 0) {
        /* ADRP chi quan tam trang; offset trong trang do lenh sau lo */
        imm = ((i64)(dest & ~0xFFFULL) - (i64)(pc_new & ~0xFFFULL)) >> 12;
    } else {
        imm = (i64)dest - (i64)pc_new;
    }
    if (imm < -(1LL << 20) || imm >= (1LL << 20)) return 0;
    u32 immlo = (u32)imm & 3u;
    u32 immhi = ((u32)imm >> 2) & 0x7FFFFu;
    return (w & 0x9F00001Fu) | (immlo << 29) | (immhi << 5);
}

static int ta_is_ret_br(u32 w)
{
    if (w == 0xD65F03C0u) return 1;
    if ((w & 0xFFFFFC1Fu) == 0xD65F0000u) return 1;   /* ret xN */
    if ((w & 0xFFFFFC1Fu) == 0xD61F0000u) return 1;   /* br  xN */
    return 0;
}

static int ta_is_cond(u32 w)
{
    if ((w & 0xFF000000u) == 0x54000000u) return 1;   /* b.cond  */
    if ((w & 0x7E000000u) == 0x34000000u) return 1;   /* cbz/cbnz*/
    if ((w & 0x7E000000u) == 0x36000000u) return 1;   /* tbz/tbnz*/
    return 0;
}

static u64 ta_cond_dest(u64 pc, u32 w)
{
    if ((w & 0x7E000000u) == 0x36000000u) {           /* tbz: imm14 */
        i64 imm = ta_sext((u64)((w >> 5) & 0x3FFF), 14);
        return pc + (imm << 2);
    }
    i64 imm = ta_sext((u64)((w >> 5) & 0x7FFFF), 19); /* imm19 */
    return pc + (imm << 2);
}

static u32 ta_cond_invert_skip(u32 w)
{
    u32 x = w ^ 1u;                     /* b.cond: dao bit dieu kien */
    if ((w & 0x7E000000u) == 0x34000000u) x = w ^ 0x01000000u;   /* cbz<->cbnz */
    if ((w & 0x7E000000u) == 0x36000000u) x = w ^ 0x01000000u;   /* tbz<->tbnz */
    if ((w & 0x7E000000u) == 0x36000000u) {
        x = (x & ~(0x3FFFu << 5)) | (2u << 5);       /* imm14 = 2 */
    } else {
        x = (x & ~(0x7FFFFu << 5)) | (2u << 5);      /* imm19 = 2 */
    }
    return x;
}

int ta_patch_entry(u64 target, void *hookfn, void **real_out,
                   char *why, int whycap)
{
#if defined(TA_HOST)
    (void)target; (void)why; (void)whycap;
    (void)hookfn; (void)real_out;
    return 1;
#else
    u32 *t = (u32 *)target;

    /* da patch boi chinh ta? (B trong dai trampoline) */
    if ((t[0] & 0xFC000000u) == 0x14000000u) {
        i64 off = ta_sext((u64)(t[0] & 0x03FFFFFFu), 26) << 2;
        u64 dest = target + (u64)off;
        for (int i = 0; i < g_tramp_n; i++) {
            if (dest >= g_tramps[i] && dest < g_tramps[i] + 8192) {
                ta_setwhy(why, whycap, "already patched");
                return 0;
            }
        }
    }

    u64 tramp = 0;
    if (!ta_mmap_near(target, &tramp)) {
        ta_setwhy(why, whycap, "no trampoline near target");
        return 0;
    }

    u32 code[32];
    /* 4 word dau: ldr x16,#8 ; br x16 ; .quad hookfn  -> nhay toi ham hook.
     * prologue goc bat dau tu word 4 (tramp+16), do la g_real. */
    code[0] = 0x58000050u;
    code[1] = 0xD61F0200u;
    *(u64 *)&code[2] = (u64)hookfn;
    int n = 4;
    u8 *lit = (u8 *)tramp + TA_LIT_OFF;
    int lit_used = 0;
    int resume_needed = 1;
    int i = 0;
    char bad[64];
    bad[0] = 0;

    for (; i < 4; i++) {
        u32 w = t[i];
        u64 pc = target + (u64)i * 4;

        if (ta_is_ret_br(w)) { code[n++] = w; i++; resume_needed = 0; break; }

        if ((w & 0xFC000000u) == 0x14000000u) {          /* B */
            i64 off = ta_sext((u64)(w & 0x03FFFFFFu), 26) << 2;
            u32 e = ta_enc_b(tramp + (u64)n * 4, pc + (u64)off);
            if (!e) { ta_setwhy(bad, sizeof(bad), "B out of range"); break; }
            code[n++] = e; i++; resume_needed = 0; break;
        }
        if ((w & 0xFC000000u) == 0x94000000u) {          /* BL */
            ta_setwhy(bad, sizeof(bad), "BL in prologue");
            break;
        }
        if (ta_is_cond(w)) {
            u64 dest = ta_cond_dest(pc, w);
            code[n++] = ta_cond_invert_skip(w);
            u32 e = ta_enc_b(tramp + (u64)n * 4, dest);
            if (!e) { ta_setwhy(bad, sizeof(bad), "cond dest out of range"); break; }
            code[n++] = e;
            i++; resume_needed = 1;
            break;
        }
        if ((w & 0x9F000000u) == 0x90000000u ||          /* ADRP */
            (w & 0x9F000000u) == 0x10000000u) {          /* ADR  */
            u64 dest = ta_adr_dest(pc, w);
            u32 e = ta_adr_reenc(w, tramp + (u64)n * 4, dest);
            if (!e) { ta_setwhy(bad, sizeof(bad), "adrp/adr out of range"); break; }
            code[n++] = e;
            continue;
        }
        if ((w & 0x3B000000u) == 0x18000000u) {          /* LDR literal */
            i64 imm = ta_sext((u64)((w >> 5) & 0x7FFFF), 19);
            u64 src = pc + (u64)(imm << 2);
            u64 dst = (u64)lit + (u64)lit_used;
            if (lit_used > 256 - 8) { ta_setwhy(bad, sizeof(bad), "literal pool full"); break; }
            if ((w & 0x40000000u) != 0) {                /* 64-bit */
                *(u64 *)dst = *(volatile u64 *)src;
                lit_used += 8;
            } else {
                *(u32 *)dst = *(volatile u32 *)src;
                lit_used += 4;
                while (lit_used & 7) lit_used++;
            }
            i64 off = ((i64)dst - (i64)(tramp + (u64)n * 4)) >> 2;
            if (off < -(1LL << 18) || off >= (1LL << 18)) {
                ta_setwhy(bad, sizeof(bad), "ldr literal out of range"); break;
            }
            code[n++] = (w & ~(0x7FFFFu << 5)) | (((u32)off & 0x7FFFFu) << 5);
            continue;
        }
        code[n++] = w;   /* lenh thuong */
    }

    if (bad[0]) {
        ta_sys(SYS_munmap, (long)tramp, 8192, 0, 0, 0);
        ta_setwhy(why, whycap, bad);
        return 0;
    }

    if (resume_needed) {
        u64 resume = target + (u64)i * 4;
        u32 e = ta_enc_b(tramp + (u64)n * 4, resume);
        if (!e) {
            ta_sys(SYS_munmap, (long)tramp, 8192, 0, 0, 0);
            ta_setwhy(why, whycap, "resume out of range");
            return 0;
        }
        code[n++] = e;
    }

    /* copy code vao trampoline */
    for (int k = 0; k < n; k++) ((u32 *)tramp)[k] = code[k];
    ta_sys(SYS_mprotect, (long)tramp, 8192, PROT_READ_ | PROT_EXEC_, 0, 0);
    ta_flush_icache(tramp, (u64)n * 4 + 64);
    ta_flush_icache(tramp + TA_LIT_OFF, (u64)lit_used + 64);

    /* patch entry: 4 byte "b tramp" */
    long pg = (long)target & ~4095L;
    if (ta_sys(SYS_mprotect, pg, 4096, PROT_READ_ | PROT_WRITE_ | PROT_EXEC_, 0, 0) != 0) {
        ta_sys(SYS_munmap, (long)tramp, 8192, 0, 0, 0);
        ta_setwhy(why, whycap, "mprotect entry fail");
        return 0;
    }
    u32 b = ta_enc_b(target, tramp);
    if (!b) {
        ta_sys(SYS_mprotect, pg, 4096, PROT_READ_ | PROT_EXEC_, 0, 0);
        ta_sys(SYS_munmap, (long)tramp, 8192, 0, 0, 0);
        ta_setwhy(why, whycap, "entry B out of range");
        return 0;
    }
    t[0] = b;
    ta_flush_icache(target, 4);

    if (g_tramp_n < (int)(sizeof(g_tramps) / sizeof(g_tramps[0])))
        g_tramps[g_tramp_n++] = tramp;

    *real_out = (void *)(tramp + 16);
    return 1;
#endif
}

/* resolve + patch 1 symbol trong libc */
static int ta_patch_symbol(const char *sym, void *hookfn, void **real_out,
                           char *why, int whycap)
{
#if defined(TA_HOST)
    void *h = dlopen("libc.so.6", RTLD_NOW);
    (void)why;
    if (!h) return 0;
    void *p = dlsym(h, sym);
    if (!p) return 0;
    *real_out = p;
    (void)hookfn; (void)whycap;
    return 1;
#else
    static u64 base;
    static char libc_path[256];
    static int resolved;

    if (!resolved) {
        resolved = 1;
        libc_path[0] = 0;
        if (!ta_find_libc(&base, libc_path, sizeof(libc_path))) base = 0;
    }
    if (!base) {
        for (int k = 0; k < 16 && k < whycap - 1; k++) why[k] = "libc not in maps"[k];
        why[whycap - 1] = 0;
        return 0;
    }
    u64 val = 0;
    if (!ta_elf_find(libc_path, sym, &val)) {
        ta_setwhy(why, whycap, "symbol not found");
        return 0;
    }
    return ta_patch_entry(base + val, hookfn, real_out, why, whycap);
#endif
}

/* ------------------------------------------------------------------ entry  */
static void ta_status(const char *state)
{
    char out[192];
    int n = 0;
    n = ta_append(out, n, sizeof(out), "state=");
    n = ta_append(out, n, sizeof(out), state);
    n = ta_append(out, n, sizeof(out), "\nanchor=");
    n = ta_append_num(out, n, sizeof(out), g_anchor);
    n = ta_append(out, n, sizeof(out), g_rel_mode ? "\nmode=rel" : "\nmode=epoch");
    n = ta_append(out, n, sizeof(out), "\ndelta_ns=");
    n = ta_append_num(out, n, sizeof(out), g_delta_ns);
    n = ta_append(out, n, sizeof(out), "\nhooks=");
    if (g_real_cgt)  n = ta_append(out, n, sizeof(out), "clock_gettime ");
    if (g_real_open) n = ta_append(out, n, sizeof(out), "open ");
    if (g_real_openat) n = ta_append(out, n, sizeof(out), "openat ");
    if (g_real_fopen) n = ta_append(out, n, sizeof(out), "fopen ");
    if (g_real_fopen64) n = ta_append(out, n, sizeof(out), "fopen64 ");
    n = ta_append(out, n, sizeof(out), "\n");
    ta_write_file(TA_STATUS_FILE, out, n);
}

static void ta_install(void)
{
    if (g_hooked) return;
    g_hooked = 1;

    /* kill switch */
    {
        int kfd = ta_open_ro(TA_KILL);
        if (kfd >= 0) { ta_sys(SYS_close, kfd, 0, 0, 0, 0); return; }
    }

    if (!ta_load_cfg()) { ta_status("no anchor"); return; }

    u64 raw = ta_now_ns(CLOCK_MONOTONIC_);
    g_next_check = 0;
    ta_refresh(raw);
    if (!g_delta_ns) { ta_status("anchor too old / no delta"); return; }

    char why[64];
    void *r = 0;

    why[0] = 0;
    if (ta_patch_symbol("clock_gettime", (void *)ta_hook_cgt, &r, why, sizeof(why)))
        g_real_cgt = (int (*)(int, void *))r;
    else ta_setwhy(g_last_why, sizeof(g_last_why), why);

    r = 0; why[0] = 0;
    if (ta_patch_symbol("open", (void *)ta_hook_open, &r, why, sizeof(why)))
        g_real_open = (int (*)(const char *, int, unsigned))r;

    r = 0; why[0] = 0;
    if (ta_patch_symbol("openat", (void *)ta_hook_openat, &r, why, sizeof(why)))
        g_real_openat = (int (*)(int, const char *, int, unsigned))r;

    r = 0; why[0] = 0;
    if (ta_patch_symbol("fopen", (void *)ta_hook_fopen, &r, why, sizeof(why)))
        g_real_fopen = (void *(*)(const char *, const char *))r;

    r = 0; why[0] = 0;
    if (ta_patch_symbol("fopen64", (void *)ta_hook_fopen64, &r, why, sizeof(why)))
        g_real_fopen64 = (void *(*)(const char *, const char *))r;

    if (!g_last_why[0] && !g_real_cgt) ta_setwhy(g_last_why, sizeof(g_last_why), "unknown");
    if (!g_real_cgt) ta_status(g_last_why);
    else ta_status("installed");
}

__attribute__((constructor)) static void ta_boot(void) { ta_install(); }

/* probe gọi trực tiếp (binary freestanding không chạy init_array) */
void ta_boot_now(void) { ta_install(); }

/* dùng cho probe: trả về mốc uptime hiện tại theo neo (giây) */
u64 ta_uptime_seconds(void)
{
    u64 mono = ta_now_ns(CLOCK_MONOTONIC_);
    if (g_delta_ns) mono += g_delta_ns;
    return mono / 1000000000ULL;
}

u64 ta_delta_ns(void) { return g_delta_ns; }

/* cho harness test: bao so hook da cai */
int ta_hook_count(void)
{
    int c = 0;
    if (g_real_cgt) c++;
    if (g_real_open) c++;
    if (g_real_openat) c++;
    if (g_real_fopen) c++;
    if (g_real_fopen64) c++;
    return c;
}

/* chan doan: ly do lan cai dat gan nhat that bai (rong = ok) */
const char *ta_last_why(void) { return g_last_why; }

/* cho harness test: gia lap anchor truc tiep, khong can file */
void ta_force_delta(u64 ns) { g_delta_ns = ns; }
