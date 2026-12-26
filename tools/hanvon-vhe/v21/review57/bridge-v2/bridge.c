/* Android 11/AArch64, QEMU 11.1.4 virt, one VM per process.
 * Only the VM creator may consume a reservation. No diagnostic pointer reads.
 * This library assumes a trusted launcher and no external close_range/dup2
 * over descriptors owned by the library. */
typedef __UINTPTR_TYPE__ U;
typedef __INTPTR_TYPE__ S;
#ifndef BRIDGE_TEST
#if !defined(__aarch64__) || !defined(__ANDROID__)
#error Android arm64 only
#endif
extern long syscall(long, ...);
extern int *__errno(void);
extern char *getenv(const char *);
#define CALL syscall
#define ERR (*__errno())
#define RAM_ENV getenv("BRIDGE_RAM_MIB")
#endif
enum { SYS_DUPCTL=25, SYS_IOCTL=29, SYS_CLOSE=57, SYS_PID=172,
       SYS_TID=178, SYS_UNMAP=215, SYS_MAP=222, DUP_CLOEXEC=1030,
       CREATE_VM=0xae01, MIB=1048576, ALIGN=2*MIB, FLASH=64*MIB };
enum { IDLE, CLAIMED, ACTIVE, DONE };
static int state;
static struct {
    S pid, tid;
    int fd;
    U ram, next, length;
    unsigned step;
} b;

static U parse_mib(const char *s)
{
    unsigned n=0;
    if (!s || !*s) return 0;
    while (*s) {
        if (*s<'0' || *s>'9') return 0;
        n=n*10+(*s++-'0');
        if (n>3838) return 0; /* Guest RAM only; Flash is separate */
    }
    return n>=64 ? (U)n*MIB : 0;
}

static int owner(void)
{
    return __atomic_load_n(&state,__ATOMIC_ACQUIRE)==ACTIVE &&
           CALL(SYS_TID)==b.tid && CALL(SYS_PID)==b.pid;
}

static void finish(void)
{
    __atomic_store_n(&state,DONE,__ATOMIC_RELEASE);
    CALL(SYS_CLOSE,b.fd);
}

/* Preserve the third argument register for both pointer and scalar ioctls. */
int ioctl(int fd, unsigned req, U arg)
{
    S rc=CALL(SYS_IOCTL,fd,req,arg);
    if (req!=CREATE_VM || rc<0) return (int)rc;
    int saved=ERR, expected=IDLE;
    U size=parse_mib(RAM_ENV);
    if (size && __atomic_compare_exchange_n(&state,&expected,CLAIMED,0,
                                             __ATOMIC_ACQ_REL,__ATOMIC_ACQUIRE)) {
        b.fd=(int)CALL(SYS_DUPCTL,rc,DUP_CLOEXEC,3);
        if (b.fd>=0) {
            b.pid=CALL(SYS_PID);
            b.tid=CALL(SYS_TID);
            b.ram=size;
        }
        __atomic_store_n(&state,b.fd>=0 ? ACTIVE : DONE,__ATOMIC_RELEASE);
    }
    ERR=saved;
    return (int)rc;
}

int munmap(void *a,U n)
{
    if (owner()) b.next=0;
    return (int)CALL(SYS_UNMAP,a,n);
}

void *mmap(void *a,U n,int prot,int flags,int fd,S off)
{
    int mine=owner();
    int convert=0, reserve=0;
    if (mine) {
        U size=b.step ? FLASH : b.ram;
        convert=b.next && (U)a==b.next && n==b.length &&
                prot==3 && flags==0x32 && fd==-1 && !off;
        b.next=0; /* only the next mmap on this thread may match */
        reserve=!a && n==size+ALIGN && !prot && flags==0x22 &&
                fd==-1 && !off;
        if (convert) {
            flags=0x11; /* MAP_SHARED|MAP_FIXED; QEMU supplied MAP_FIXED */
            fd=b.fd;
        }
    }
    S r=CALL(SYS_MAP,a,n,prot,flags,fd,off);
    int saved=ERR;
    if (convert) {
        if (r==-1 || ++b.step==3) finish();
    } else if (reserve && r!=-1 && (U)r<=(U)-1-n) {
        b.next=((U)r+ALIGN-1)&~((U)ALIGN-1);
        b.length=n-ALIGN;
    }
    ERR=saved;
    return (void *)r;
}
