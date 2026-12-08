/* harness test tang logic (chay tren host x86-64).
 * Build: gcc -D_GNU_SOURCE -O1 -o test_host test_host.c
 * Khong patch ma may (TA_HOST), chi test phan sinh noi dung + memfd. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>
#include <fcntl.h>

int __real_clock_gettime(int c, void *ts) { return clock_gettime(c, (struct timespec *)ts); }

#define TA_HOST 1
#define TA_CFG_MAIN "/tmp/zt/otis_anchor.conf"
#define TA_CFG_ALT  "/tmp/zt/none.conf"
#define TA_KILL     "/tmp/zt/otis_anchor_off"
#define TA_STATUS_FILE "/tmp/zt/status.txt"
#include "anchor.c"

static int fails;
static void ck(int cond, const char *what)
{
    printf("%-46s %s\n", what, cond ? "OK" : "FAIL");
    if (!cond) fails++;
}

int main(void)
{
    /* ---- 1. read cfg ---- */
    FILE *f = fopen("/tmp/zt/otis_anchor.conf", "w");
    fprintf(f, "1700000000\n11112222-3333-4444-5555-666677778888\n");
    fclose(f);

    ck(ta_load_cfg() == 1, "doc duoc cfg");
    ck(g_anchor == 1700000000ULL, "epoch dung");
    ck(strcmp(g_boot_id, "11112222-3333-4444-5555-666677778888") == 0, "boot_id dung");

    /* ---- 2. delta ---- */
    unsigned long long real_uptime_ns = ta_now_ns(CLOCK_MONOTONIC_);
    double expect_up = (double)real_uptime_ns / 1e9 + 86400.0;
    ta_force_delta(86400ULL * 1000000000ULL);   /* khai them 1 ngay */
    ck(g_delta_ns == 86400ULL * 1000000000ULL, "force delta 1 ngay");

    /* ---- 3. /proc/uptime ---- */
    int fd = ta_proc_fd("/proc/uptime", 1);
    ck(fd >= 0, "memfd cho /proc/uptime");
    if (fd >= 0) {
        char b[128]; memset(b, 0, sizeof(b));
        ssize_t n = read(fd, b, sizeof(b) - 1);
        close(fd);
        ck(n > 0, "doc duoc noi dung");
        double up = atof(b);
        printf("   uptime gia = %.2f (mong doi %.2f)\n", up, expect_up);
        ck(up > expect_up - 5 && up < expect_up + 5, "uptime = that + delta");
    }

    /* ---- 4. boot_id ---- */
    fd = ta_proc_fd("/proc/sys/kernel/random/boot_id", 1);
    ck(fd >= 0, "memfd cho boot_id");
    if (fd >= 0) {
        char b[128]; memset(b, 0, sizeof(b));
        ssize_t n = read(fd, b, sizeof(b) - 1);
        close(fd);
        ck(n == 37 && strncmp(b, "11112222-3333", 13) == 0, "boot_id dung noi dung");
    }

    /* ---- 5. /proc/stat: btime + jiffies ---- */
    fd = ta_proc_fd("/proc/stat", 1);
    ck(fd >= 0, "memfd cho /proc/stat");
    if (fd >= 0) {
        static char b[70000]; memset(b, 0, sizeof(b));
        ssize_t n = read(fd, b, sizeof(b) - 1);
        close(fd);
        ck(n > 100, "stat khong rong");
        char *bt = strstr(b, "\nbtime ");
        ck(bt != NULL, "co dong btime");
        if (bt) {
            unsigned long long v = strtoull(bt + 7, NULL, 10);
            printf("   btime gia = %llu (mong doi 1700000000)\n", v);
            ck(v == 1700000000ULL, "btime = epoch neo");
        }
        /* dong cpu tong: idle phai duoc cong delta (86400s * 100Hz = 8.64M) */
        char *cu = strstr(b, "cpu ");
        ck(cu != NULL, "co dong cpu tong");
        if (cu) {
            unsigned long long u=0,ni=0,sy=0,id=0;
            sscanf(cu, "cpu %llu %llu %llu %llu", &u, &ni, &sy, &id);
            printf("   cpu idle = %llu\n", id);
            ck(id > 8600000ULL, "idle da cong ~8.64M jiffies");
        }
        /* khong duoc mat dong nao */
        int lines = 0;
        for (char *p = b; *p; p++) if (*p == '\n') lines++;
        printf("   so dong stat = %d\n", lines);
        ck(lines > 3, "stat con du dong");
    }

    /* ---- 6. path la -> khong gia ---- */
    ck(ta_proc_fd("/proc/cpuinfo", 1) < 0, "path khac khong bi gia");
    ck(ta_proc_fd("/proc/uptime", 1) >= 0, "path dung bi gia");

    /* ---- 7. delta = 0 -> tat han ---- */
    ta_force_delta(0);
    ck(ta_proc_fd("/proc/uptime", 1) < 0, "delta 0 -> khong gia gi");

    printf("\n%s (%d fail)\n", fails ? "CO LOI" : "TAT CA PASS", fails);
    return fails ? 1 : 0;
}
