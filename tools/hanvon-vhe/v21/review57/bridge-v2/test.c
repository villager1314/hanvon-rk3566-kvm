#include <assert.h>
#include <pthread.h>
#include <stdio.h>
#include <string.h>
#define BRIDGE_TEST
static _Thread_local int err, tid=1, last_fd, last_flags;
static int closed, fail_map, fail_dup;
static const char *setting;
#define RAM_ENV setting
#define ERR err
#define CALL mock
static __INTPTR_TYPE__ mock(int,...);
#include "bridge.c"
#include <stdarg.h>
static S mock(int nr,...)
{
    va_list ap;
    va_start(ap,nr);
    S r=0;
    switch(nr) {
    case SYS_TID: r=tid; break;
    case SYS_PID: r=77; break;
    case SYS_IOCTL: r=13; break;
    case SYS_DUPCTL: r=fail_dup?-1:19; err=24; break;
    case SYS_CLOSE: assert(va_arg(ap,int)==19);closed++;err=9;break;
    case SYS_UNMAP: break;
    case SYS_MAP:
        r=(S)va_arg(ap,void *);
        (void)va_arg(ap,U);(void)va_arg(ap,int);
        last_flags=va_arg(ap,int);last_fd=va_arg(ap,int);
        if (!r) r=0x10001000;
        if (fail_map) {err=12;r=-1;}
        break;
    default:assert(0);
    }
    va_end(ap);
    return r;
}
static void init(const char *s)
{
    memset(&b,0,sizeof b);state=IDLE;closed=0;setting=s;err=7;
    assert(ioctl(4,CREATE_VM,0)==13 && err==7);
}
static void reserve(U n){mmap(NULL,n+ALIGN,0,0x22,-1,0);}
static void activate(U n,int expected)
{
    mmap((void *)0x10200000,n,3,0x32,-1,0);
    assert(last_fd==expected && last_flags==(expected==19?0x11:0x32));
}
static void *worker(void *unused)
{
    tid=2;
    for(int i=0;i<1000;i++){reserve(1024*MIB);activate(1024*MIB,-1);}
    return NULL;
}
int main(void)
{
    assert(!parse_mib(NULL)&&!parse_mib("1024M")&&!parse_mib("-1"));
    assert(!parse_mib("63")&&!parse_mib("3839")&&!parse_mib("4096")&&!parse_mib("99999999999"));
    init(NULL);assert(state==IDLE);
    fail_dup=1;init("1024");assert(state==DONE);fail_dup=0;
    for(unsigned m=64;m<=3838;m++){
        char s[16];snprintf(s,sizeof s,"%u",m);init(s);
        for(int i=0;i<3;i++){
            U n=i?FLASH:m*MIB;
            reserve(n);activate(n,19);
        }
        assert(closed==1 && state==DONE);
        reserve(FLASH);activate(FLASH,-1);
    }
    puts("PASS 3775 RAM sizes, two flashes, CLOEXEC duplicate lifetime, invalid config");
    U n=1024*MIB;
    init("1024");
    reserve(FLASH);activate(FLASH,-1);
    reserve(n);munmap((void *)0x10001000,n);activate(n,-1);
    reserve(n);activate(FLASH,-1);activate(n,-1);
    reserve(n);mmap((void *)0x10200000,n,3,0x32,-1,4096);assert(last_fd==-1);
    reserve(n);mmap((void *)0x10200000,n,5,0x32,-1,0);assert(last_fd==-1);
    reserve(n);mmap((void *)0x10200000,n,3,0x31,-1,0);assert(last_fd==-1);
    reserve(n);mmap((void *)0x10400000,n,3,0x32,-1,0);assert(last_fd==-1);
    reserve(n);
    pthread_t workers[4];
    for(int i=0;i<4;i++)assert(!pthread_create(&workers[i],NULL,worker,NULL));
    activate(n,19);
    for(int i=0;i<4;i++)assert(!pthread_join(workers[i],NULL));
    reserve(FLASH);fail_map=1;activate(FLASH,19);
    assert(err==12 && state==DONE && closed==1);
    puts("PASS mismatch, munmap, four non-owner threads, mapping failure and errno");
}
