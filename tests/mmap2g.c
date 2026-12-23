/* Map 2 GiB, touch a page every 64 MiB, unmap: 2100 times. 2100 * 32 pages
 * is more than 256 MiB, so a leaked frame per page would run out. */
#include "sys.h"

static u64 free_ram(void) { u64 info[14]; CHECK(sys(99, info, 0, 0) == 0); return info[5]; }

int main(u64 *sp) {
    (void)sp;
    u64 start = 0;
    for (int i = 0; i < 2100; i++) {
        u8 *p = map(2UL << 30, 0);
        CHECK(p);
        for (u64 k = 0; k < 32; k++) { CHECK(p[k << 26] == 0); p[k << 26] = (u8)(k + 1); }
        for (u64 k = 0; k < 32; k++) CHECK(p[k << 26] == (u8)(k + 1));
        CHECK(sys(11, p, 2UL << 30, 0) == 0);
        if (i == 0) start = free_ram();   /* after the page tables exist */
    }
    u64 end = free_ram();
    print("free after first round "); printn((i64)(start >> 10)); print(" KiB, after last "); printn((i64)(end >> 10)); print(" KiB\n");
    CHECK(end >= start);
    print("mmap2g ok\n");
    return 0;
}
