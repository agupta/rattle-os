/* Runs beside oom.c: waits until memory has run low and come back (the
 * other process was killed), then uses 64 MiB and exits 0. */
#include "sys.h"

static u64 free_ram(void) { u64 info[14]; CHECK(sys(99, info, 0, 0) == 0); return info[5]; }

int main(u64 *sp) {
    (void)sp;
    u64 nap[2] = {0, 20000000}, t0 = now_ns(1);
    int low = 0;
    for (;;) {
        u64 f = free_ram();
        if (f < (16UL << 20)) low = 1;
        if (low && f > (128UL << 20)) break;
        CHECK(now_ns(1) - t0 < 60000000000UL);
        CHECK(sys(35, nap, 0, 0) == 0);
    }
    u8 *p = map(64UL << 20, 0);
    CHECK(p);
    for (u64 at = 0; at < (64UL << 20); at += 4096) p[at] = 2;
    print("survivor ok\n");
    return 0;
}
