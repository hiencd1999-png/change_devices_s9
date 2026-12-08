/* harness test phan patch ma may AArch64 - chay duoi qemu-aarch64.
 * Freestanding: khong libc, chi syscall. Build xem native/build.sh. */

typedef unsigned long u64;

extern int ta_patch_entry(u64 target, void *hookfn, void **real_out,
                          char *why, int whycap);

static long wr(const char *s, long n)
{
    register long x8 asm("x8") = 64;
    register long x0 asm("x0") = 1;
    register long x1 asm("x1") = (long)s;
    register long x2 asm("x2") = n;
    asm volatile("svc #0" : "+r"(x0) : "r"(x8), "r"(x1), "r"(x2) : "memory");
    return x0;
}
static void puts_(const char *s) { long n = 0; while (s[n]) n++; wr(s, n); }
static void putn(long v)
{
    char t[24]; int n = 0;
    if (v < 0) { puts_("-"); v = -v; }
    if (!v) t[n++] = '0';
    while (v) { t[n++] = (char)('0' + v % 10); v /= 10; }
    char o[24]; for (int i = 0; i < n; i++) o[i] = t[n - 1 - i];
    wr(o, n);
}

/* ham dich: phai co prologue sach (khong PC-relative) */
/* ham du dai (>16 byte) de patch an toan */
__attribute__((noinline)) int target_a(int x)
{
    int v = x * 3 + 7;
    v ^= 0x55;
    v = v * 2 - 3;
    v += 11;
    return v + 1000;
}
__attribute__((noinline)) int target_b(int x)
{
    int v = x * 5 + 3000;
    v ^= 0x33;
    v -= 17;
    return v + 21;
}
/* ham ngan: khong duoc patch */
__attribute__((noinline)) int target_short(int x) { return x + 9; }

static int hook_a(int x) { return x + 2000; }
static int hook_b(int x) { return x + 4000; }

static int fails;

static void ck(int cond, const char *what)
{
    puts_(cond ? "[OK]   " : "[FAIL] ");
    puts_(what);
    puts_("\n");
    if (!cond) fails++;
}

void _start(void)
{
    char why[64];
    void *real = 0;
    int ok;

    /* --- case 1: patch target_a --- */
    int (* volatile fp_a)(int) = target_a;
    int (* volatile fp_b)(int) = target_b;
    int (* volatile fp_s)(int) = target_short;
    int base_a = fp_a(5);
    ok = ta_patch_entry((u64)(void *)target_a, (void *)hook_a, &real, why, sizeof(why));
    ck(ok == 1, "patch target_a thanh cong");
    ck(fp_a(5) == 2005, "goi target_a(5) -> 2005 (hook da chiem)");
    ck(real != 0, "co con tro ham goc (trampoline)");
    if (real) ck(((int (*)(int))real)(5) == base_a, "trampoline tra dung gia tri goc");

    /* --- case 2: patch target_b doc lap --- */
    void *real2 = 0;
    int base_b = fp_b(7);
    ok = ta_patch_entry((u64)(void *)target_b, (void *)hook_b, &real2, why, sizeof(why));
    ck(ok == 1, "patch target_b thanh cong");
    ck(fp_b(7) == 4007, "goi target_b(7) -> 4007");
    if (real2) ck(((int (*)(int))real2)(7) == base_b, "trampoline B tra dung gia tri goc");
    ck(fp_a(1) == 2001, "target_a van hook sau khi patch B");
    ck(fp_s(1) == 10, "ham ngan van chay dung (khong bi dung)");

    /* --- case 3: patch lai chinh target_a (idempotent) --- */
    void *real3 = 0;
    char why2[64];
    ok = ta_patch_entry((u64)(void *)target_a, (void *)hook_b, &real3, why2, sizeof(why2));
    ck(ok == 0, "patch lai bi tu choi (already patched)");
    ck(fp_a(2) == 2002, "target_a giu hook cu -> 2002, khong vong lap");

    /* --- case 4: ham ngan (8 byte) van patch duoc, chi ghi 4 byte --- */
    unsigned int nb_before = ((unsigned int *)(void *)target_b)[0];
    void *real4 = 0; char why4[64];
    ok = ta_patch_entry((u64)(void *)target_short, (void *)hook_a, &real4, why4, sizeof(why4));
    ck(ok == 1, "ham ngan 8 byte van patch duoc");
    ck(fp_s(1) == 2001, "ham ngan chay qua hook -> 2001");
    if (real4) ck(((int (*)(int))real4)(1) == 10, "trampoline ham ngan tra 10");
    ck(((unsigned int *)(void *)target_b)[0] == nb_before, "ham ke ben KHONG bi ghi de");

    puts_(fails ? "CO LOI: " : "TAT CA PASS, fail=");
    putn(fails);
    puts_("\n");

    register long x8 asm("x8") = 94;
    register long x0 asm("x0") = (long)fails;
    asm volatile("svc #0" :: "r"(x8), "r"(x0));
}
