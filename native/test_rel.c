/* test che do neo TUONG DOI (R<giay>): may luon bao "da chay N giay",
 * va btime + uptime phai = gio thuc -> /proc/stat va clock_gettime khong
 * bao gio mau thuan, ke ca khi dong ho luc cai dat bi sai.
 * Build: gcc -D_GNU_SOURCE -O1 -o test_rel test_rel.c
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>
#include <fcntl.h>

int __real_clock_gettime(int c, void *ts) { return clock_gettime(c, (struct timespec *)ts); }

#define TA_HOST 1
#define TA_CFG_MAIN "/tmp/zt/otis_anchor_rel.conf"
#define TA_CFG_ALT  "/tmp/zt/none.conf"
#define TA_KILL     "/tmp/zt/otis_anchor_off"
#define TA_STATUS_FILE "/tmp/zt/status.txt"
#include "anchor.c"

static int fails;
static void ck(int c, const char *w)
{
    printf("%-52s %s\n", w, c ? "OK" : "FAIL");
    if (!c) fails++;
}

static void write_cfg(const char *s)
{
    FILE *f = fopen(TA_CFG_MAIN, "w");
    if (!f) { perror("cfg"); exit(1); }
    fputs(s, f);
    fclose(f);
}

/* doc 1 dong tu fd memfd */
static int read_fd(int fd, char *buf, int cap)
{
    lseek(fd, 0, SEEK_SET);
    int n = (int)read(fd, buf, cap - 1);
    if (n < 0) n = 0;
    buf[n] = 0;
    return n;
}

int main(void)
{
    system("mkdir -p /tmp/zt");

    /* ---- 1. cfg tuong doi 3 ngay ---- */
    write_cfg("R259200\n11111111-2222-4333-8444-555555555555\n");
    ck(ta_load_cfg() == 1, "doc duoc cfg tuong doi");
    ck(g_rel_mode == 1, "nhan dung mode tuong doi");
    ck(g_rel_secs == 259200, "doc dung so giay 259200");

    u64 raw = ta_now_ns(CLOCK_MONOTONIC_);
    g_next_check = 0;
    ta_refresh(raw);
    ck(g_delta_ns == 259200ULL * 1000000000ULL, "delta = 3 ngay (khong phu thuoc dong ho)");

    /* ---- 2. /proc/uptime bao ~3 ngay ---- */
    int fd = ta_proc_fd("/proc/uptime", 1);
    ck(fd >= 0, "co memfd cho /proc/uptime");
    char buf[512];
    int n = fd >= 0 ? read_fd(fd, buf, sizeof(buf)) : 0;
    if (fd >= 0) close(fd);
    double up = n ? atof(buf) : -1;
    double raw_s = (double)raw / 1e9;
    printf("   uptime gia = %.2f (raw %.2f + 259200)\n", up, raw_s);
    ck(up > raw_s + 259200 - 30 && up < raw_s + 259200 + 60,
       "uptime = raw + 3 ngay");

    /* ---- 3. btime + uptime == gio thuc ---- */
    int sfd = ta_proc_fd("/proc/stat", 1);
    ck(sfd >= 0, "co memfd cho /proc/stat");
    char sbuf[65536];
    int sn = sfd >= 0 ? read_fd(sfd, sbuf, sizeof(sbuf)) : 0;
    if (sfd >= 0) close(sfd);
    long btime = -1;
    if (sn > 0) {
        char *p = strstr(sbuf, "btime ");
        if (p) btime = atol(p + 6);
    }
    long now = (long)time(NULL);
    printf("   btime = %ld, now = %ld, chenh lech = %.0f s\n",
           btime, now, (double)(now - btime) - up);
    ck(btime > 0, "co dong btime");
    ck(llabs((long long)(now - btime) - (long long)up) <= 5,
       "btime + uptime = gio thuc (nhat quan)");

    /* ---- 4. boot_id ---- */
    int bfd = ta_proc_fd("/proc/sys/kernel/random/boot_id", 1);
    char bb[128];
    int bn = bfd >= 0 ? read_fd(bfd, bb, sizeof(bb)) : 0;
    if (bfd >= 0) close(bfd);
    ck(bn > 0 && strncmp(bb, "11111111-2222-4333-8444-555555555555", 36) == 0,
       "boot_id lay tu cfg");

    /* ---- 5. doi so giay -> doi theo, khong can reboot ---- */
    write_cfg("R86400\n11111111-2222-4333-8444-555555555555\n");
    g_next_check = 0;
    ta_refresh(ta_now_ns(CLOCK_MONOTONIC_));
    ck(g_delta_ns == 86400ULL * 1000000000ULL, "doi cfg sang 1 ngay -> delta 1 ngay");

    /* ---- 6. cfg rac / qua lon -> khong ap dung, khong crash ---- */
    write_cfg("R99999999999\nx\n");
    int keep = (g_delta_ns == 86400ULL * 1000000000ULL);
    g_next_check = 0;
    ta_refresh(ta_now_ns(CLOCK_MONOTONIC_));
    ck(keep && g_delta_ns == 86400ULL * 1000000000ULL, "so giay vo ly -> bo qua, giu delta cu");

    write_cfg("R0\nx\n");
    g_next_check = 0;
    ta_refresh(ta_now_ns(CLOCK_MONOTONIC_));
    ck(g_delta_ns == 86400ULL * 1000000000ULL, "R0 -> bo qua");

    /* ---- 7. quay lai epoch tuyet doi van chay duoc ---- */
    {
        long anchor = (long)time(NULL) - 5 * 86400;
        char c[128];
        snprintf(c, sizeof(c), "%ld\n11111111-2222-4333-8444-555555555555\n", anchor);
        write_cfg(c);
        g_next_check = 0;
        ta_refresh(ta_now_ns(CLOCK_MONOTONIC_));
        ck(g_rel_mode == 0, "cfg epoch -> mode epoch");
        {
            long long want = (long long)(5 * 86400 - raw_s);
            long long got = (long long)(g_delta_ns / 1000000000ULL);
            printf("   delta = %lld s (mong doi ~%lld s)\n", got, want);
            ck(want > 0 && got > want - 60 && got < want + 60,
               "epoch 5 ngay -> delta = 5d - uptime that");
        }
    }

    printf("\n%s (%d fail)\n", fails ? "CO LOI" : "TAT CA PASS", fails);
    return fails ? 1 : 0;
}
