/* Shared by the C stand-ins for Rattle programs: static PIE, no libc, raw
 * `syscall`, compiled with a red zone and AVX2 (-march=x86-64-v3). */
typedef unsigned char u8;
typedef unsigned int u32;
typedef unsigned long u64;
typedef long i64;

static inline i64 sys6(i64 n, i64 a, i64 b, i64 c, i64 d, i64 e, i64 f) {
    register i64 r10 __asm__("r10") = d, r8 __asm__("r8") = e, r9 __asm__("r9") = f;
    i64 r;
    __asm__ volatile("syscall" : "=a"(r) : "a"(n), "D"(a), "S"(b), "d"(c), "r"(r10), "r"(r8), "r"(r9)
                     : "rcx", "r11", "memory");
    return r;
}
#define sys(n, a, b, c) sys6(n, (i64)(a), (i64)(b), (i64)(c), 0, 0, 0)

void *memset(void *d, int c, u64 n) { u8 *p = d; while (n--) *p++ = (u8)c; return d; }
void *memcpy(void *d, const void *s, u64 n) { u8 *p = d; const u8 *q = s; while (n--) *p++ = *q++; return d; }

static inline u64 slen(const char *s) { u64 n = 0; while (s[n]) n++; return n; }
static inline void print(const char *s) { sys(1, 1, s, slen(s)); }
static inline void printn(i64 v) {
    char b[24]; int i = 23; b[i] = 0;
    int neg = v < 0; u64 n = neg ? -(u64)v : (u64)v;
    do { b[--i] = '0' + n % 10; n /= 10; } while (n);
    if (neg) b[--i] = '-';
    print(b + i);
}
static inline __attribute__((noreturn)) void exit_group(int s) { sys(231, s, 0, 0); for (;;) {} }
#define CHECK(c) do { if (!(c)) { print("FAILED: " #c " at line "); printn(__LINE__); print("\n"); exit_group(1); } } while (0)

static inline u64 now_ns(int clock) { u64 ts[2]; CHECK(sys(228, clock, ts, 0) == 0); return ts[0] * 1000000000UL + ts[1]; }
static inline void *map(u64 size, int flags) {
    i64 r = sys6(9, 0, (i64)size, 3, 0x22 | flags, -1, 0);
    return r < 0 ? 0 : (void *)r;
}

/* Futex mutex (Drepper's "Futexes are tricky", mutex 2): 0 free, 1 held, 2 contended */
static u64 slept;                     /* times a lock() was put to sleep and woken */
static inline void lock(u32 *m) {
    u32 c = __sync_val_compare_and_swap(m, 0, 1);
    if (!c) return;
    if (c != 2) c = __atomic_exchange_n(m, 2, __ATOMIC_ACQUIRE);
    while (c) {
        if (sys(202, m, 128, 2) == 0) __atomic_fetch_add(&slept, 1, __ATOMIC_RELAXED);
        c = __atomic_exchange_n(m, 2, __ATOMIC_ACQUIRE);
    }
}
static inline void unlock(u32 *m) { if (__atomic_fetch_sub(m, 1, __ATOMIC_RELEASE) != 1) { *m = 0; sys(202, m, 129, 1); } }

/* Start a thread the way Rattle's runtime does (thread.rt: spawn, run_child,
 * end_child): mmap a MAP_STACK region, clone with flags 0x50f00, and when
 * the entry returns, munmap the region it runs on and exit(0) without
 * touching the stack again. */
#define THREAD_STACK (256UL << 10)
static inline int spawn(void (*entry)(void *), void *arg) {
    u8 *region = map(THREAD_STACK, 0x20000);
    if (!region) return 0;
    i64 r;
    register i64 r8 __asm__("r8") = (i64)arg, r9 __asm__("r9") = (i64)entry;
    register i64 rdx __asm__("rdx") = (i64)region;
    __asm__ volatile(
        "syscall\n"
        "test %%rax, %%rax\n"
        "jnz 1f\n"
        "mov %%rdx, %%rbx\n"          /* child: region base, kept across the call */
        "xor %%ebp, %%ebp\n"
        "mov %%r8, %%rdi\n"
        "call *%%r9\n"
        "mov %%rbx, %%rdi\n"          /* munmap(region, THREAD_STACK) */
        "mov %[size], %%rsi\n"
        "mov $11, %%eax\n"
        "syscall\n"
        "xor %%edi, %%edi\n"          /* exit(0) */
        "mov $60, %%eax\n"
        "syscall\n"
        "ud2\n"
        "1:\n"
        : "=a"(r), "+r"(rdx), "+r"(r8), "+r"(r9)
        : "a"(56L), "D"(0x50f00L), "S"(region + THREAD_STACK), [size] "i"(THREAD_STACK)
        : "rcx", "r11", "memory");
    return r > 0;
}

/* Linux puts argc at the initial rsp; pass it to main. */
int main(u64 *sp);
__asm__(".globl _start\n_start:\n mov %rsp, %rdi\n call main\n mov %eax, %edi\n mov $231, %eax\n syscall\n ud2\n");
