/* probe: in ra uptime theo neo + delta, dùng để kiểm chứng trên máy thật.
 * Build freestanding (không libc) -> chạy được trong /data/local/tmp. */
typedef unsigned long u64;
extern void ta_boot_now(void);
extern u64 ta_uptime_seconds(void);
extern u64 ta_delta_ns(void);
static long w(const char *s, long n){ register long x8 asm("x8")=64; register long x0 asm("x0")=1; register long x1 asm("x1")=(long)s; register long x2 asm("x2")=n; asm volatile("svc #0":"+r"(x0):"r"(x8),"r"(x1),"r"(x2):"memory"); return x0; }
static int itoa(u64 v, char *b){ char t[24]; int n=0; if(!v) t[n++]='0'; while(v){ t[n++]=(char)('0'+v%10); v/=10;} for(int i=0;i<n;i++) b[i]=t[n-1-i]; return n; }
void _start(void){
    ta_boot_now();
    char buf[128]; int n=0;
    const char *p="ANCHOR_OK uptime="; while(*p) buf[n++]=*p++;
    n+=itoa(ta_uptime_seconds(), buf+n);
    p=" delta="; while(*p) buf[n++]=*p++;
    n+=itoa(ta_delta_ns(), buf+n);
    buf[n++]='\n';
    w(buf,n);
    register long x8 asm("x8")=93; register long x0 asm("x0")=0; asm volatile("svc #0"::"r"(x8),"r"(x0));
}
