/* On several CPUs: a thread spins reading a page whose translation its CPU
 * has cached, while the main thread drops the page with madvise(DONTNEED)
 * (argv[0] ends in "shoot.elf") or munmap ("shoot_unmap.elf"). Only a TLB
 * shootdown that finishes before the call returns makes the reader see
 * zeros (or fault, after munmap) at once. */
#include "sys.h"

static volatile u8 *page;
static volatile u64 spins, seen = 0xFF;
static volatile int go, done;

static void reader(void *arg) {
    (void)arg;
    while (!go) {}
    while (*page == 0x55) spins++;
    seen = *page;
    done = 1;
}

int main(u64 *sp) {
    const char *name = (const char *)sp[1];
    int unmap = name[slen(name) - 9] == 'u';    /* "..._unmap.elf" */
    page = map(4096, 0);
    CHECK(page);
    page[0] = 0x55;
    CHECK(spawn(reader, 0));
    go = 1;
    u64 t0 = now_ns(1);
    while (spins < 100000) CHECK(now_ns(1) - t0 < 10000000000UL);
    print(unmap ? "unmapping now\n" : "dropping now\n");
    CHECK(sys(unmap ? 11 : 28, page, 4096, 4) == 0);
    /* When the call returns, every CPU must already have dropped the old
     * translation: the reader may finish the iteration it was in, no more. */
    u64 s1 = spins;
    for (volatile int k = 0; k < 200000; k++) {}
    u64 s2 = spins;
    print("reader iterations after the call returned: "); printn((i64)(s2 - s1)); print("\n");
    CHECK(s2 - s1 <= 2);
    t0 = now_ns(1);
    while (!done) {
        if (now_ns(1) - t0 > 3000000000UL) { print("FAILED: reader still sees the old page\n"); return 1; }
    }
    CHECK(!unmap && seen == 0);
    print("shoot ok\n");
    return 0;
}
