/* Stand-in for a Rattle-built init until the Rattle compiler is built:
 * a static ELF with no libc that speaks only the Linux syscall ABI. */
static long sys(long n, long a, long b, long c) {
    long r;
    __asm__ volatile("syscall" : "=a"(r) : "a"(n), "D"(a), "S"(b), "d"(c) : "rcx", "r11", "memory");
    return r;
}
void _start(void) {
    static const char msg[] = "hello from init\n";
    sys(1, 1, (long)msg, sizeof msg - 1);
    sys(231, 0, 0, 0);
    for (;;) {}
}
