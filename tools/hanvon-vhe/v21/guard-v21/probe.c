/* Userspace only, no KVM access. Android arm64. */
#include <unistd.h>
#include <sys/syscall.h>
#include <sys/mman.h>
#include <fcntl.h>
#include <stdio.h>
#include <errno.h>
#define CHECK(x) do { if (!(x)) { perror(#x); return 1; } } while (0)
int main(void)
{
    int f = syscall(279,"seal-test",3);
    CHECK(f >= 0);
    CHECK(!ftruncate(f,8192));
    volatile unsigned *p=mmap(NULL,8192,3,MAP_SHARED,f,0);
    CHECK(p!=MAP_FAILED);
    p[0]=42;
    CHECK(!fcntl(f,1033,0x17));
    CHECK(fcntl(f,1034)==0x17);
    p[0]=43;
    CHECK(ftruncate(f,4096)<0 && errno==EPERM);
    CHECK(ftruncate(f,16384)<0 && errno==EPERM);
    CHECK(syscall(47,f,3,0,4096)<0 && errno==EPERM);
    CHECK(madvise((void *)p,4096,MADV_REMOVE)<0 && errno==EPERM);
    CHECK(mmap(NULL,4096,3,MAP_SHARED,f,0)==MAP_FAILED && errno==EPERM);
    CHECK(p[0]==43);
    puts("PASS existing RW, seals=0x17; shrink/grow/punch/remove/new RW rejected");
    return 0;
}
