/* test end-to-end tren arm64 (glibc): nap lib, kiem tra tinh nhat quan
 * giua clock_gettime va /proc. Build + chay xem native/build.sh (muc e2e). */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <fcntl.h>
#include <unistd.h>
#include <dlfcn.h>

/* path cfg do build truyen vao; khong co thi dung mac dinh */
#include "anchor.c"
extern const char *ta_last_why(void);

static int fails;
static void ck(int c, const char *w)
{
    printf("%-52s %s\n", w, c ? "OK" : "FAIL");
    if (!c) fails++;
}

int main(void)
{
    {
        void *h = dlopen("libc.so.6", RTLD_NOW);
        void *p = dlsym(h, "clock_gettime");
        unsigned int *w = (unsigned int *)p;
        /* doc bang syscall truc tiep de chac chan khong bi hook */
        printf("entry clock_gettime: %08x %08x  (b-patch? %s)\n",
               w[0], w[1],
               ((w[0] & 0xFC000000u) == 0x14000000u) ? "CO" : "KHONG");
    }
    printf("hook count = %d   why='%s'   delta_ns=%lu\n",
           ta_hook_count(), ta_last_why(), ta_delta_ns());

    /* 1. libc monotonic */
    struct timespec mono; clock_gettime(CLOCK_MONOTONIC, &mono);
    double up_libc = (double)mono.tv_sec + mono.tv_nsec / 1e9;

    /* 2. /proc/uptime qua open() */
    int fd = open("/proc/uptime", O_RDONLY);
    double up_proc = -1;
    if (fd >= 0) {
        char b[128]; ssize_t n = read(fd, b, sizeof(b) - 1);
        if (n > 0) { b[n] = 0; up_proc = atof(b); }
        close(fd);
    }
    printf("   libc monotonic = %.2f\n", up_libc);
    printf("   /proc/uptime   = %.2f\n", up_proc);
    ck(fd >= 0, "open('/proc/uptime') thanh cong");
    ck(up_proc > 0, "doc duoc /proc/uptime");
    ck(up_proc > 86400.0, "uptime > 1 ngay (da bi neo)");
    ck(up_libc - up_proc < 3.0 && up_proc - up_libc < 3.0,
       "libc va /proc KHOP NHAU (sai lech < 3s)");

    /* 3. realtime khong bi doi */
    struct timespec rt; clock_gettime(CLOCK_REALTIME, &rt);
    printf("   realtime = %ld (phai la thoi gian that, > 1700000000)\n", (long)rt.tv_sec);
    ck(rt.tv_sec > 1700000000L, "CLOCK_REALTIME khong bi neo");

    /* 4. boot_id */
    fd = open("/proc/sys/kernel/random/boot_id", O_RDONLY);
    if (fd >= 0) {
        char b[128]; ssize_t n = read(fd, b, sizeof(b) - 1);
        if (n > 0) b[n] = 0;
        close(fd);
        size_t bl = strlen(b);
        while (bl && (b[bl-1] == '\n' || b[bl-1] == '\r')) b[--bl] = 0;
        printf("   boot_id = %s\n", b);
        ck(bl == 36, "boot_id 36 ky tu");
        ck(strcmp(b, "11112222-3333-4444-5555-666677778888") == 0, "boot_id = moc khai");
    } else ck(0, "open boot_id");

    /* 5. /proc/stat qua fopen + btime phai = anchor */
    FILE *f = fopen("/proc/stat", "r");
    ck(f != NULL, "fopen('/proc/stat') thanh cong");
    long btime = -1;
    if (f) {
        char line[512]; int lines = 0;
        while (fgets(line, sizeof(line), f)) {
            lines++;
            if (strncmp(line, "btime ", 6) == 0) btime = atol(line + 6);
        }
        fclose(f);
        printf("   stat lines=%d btime=%ld (anchor=%lu)\n", lines, btime, g_anchor);
        ck(lines > 3, "fopen doc duoc nhieu dong");
        ck(btime == (long)g_anchor, "btime = moc neo");
    }

    /* 6. file khac khong bi anh huong */
    fd = open("/proc/self/cmdline", O_RDONLY);
    ck(fd >= 0, "file khac van mo binh thuong");
    if (fd >= 0) close(fd);

    printf("\n%s (fail=%d)\n", fails ? "CO LOI" : "TAT CA PASS", fails);
    return fails ? 1 : 0;
}
