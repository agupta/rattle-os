/* mmap, munmap, mremap and madvise as Rattle's runtime (pages.rt) and heap use them. */
#include "sys.h"

static int all(const u8 *p, u64 n, u8 v) { for (u64 i = 0; i < n; i++) if (p[i] != v) return 0; return 1; }

int main(u64 *sp) {
    (void)sp;
    /* fresh memory is zeros, sizes round up to pages */
    u8 *a = map(1, 0);
    CHECK(a && ((u64)a & 4095) == 0 && all(a, 4096, 0));
    memset(a, 0xAA, 4096);
    u8 *b = map(5 * 4096 + 7, 0);
    CHECK(b && all(b, 6 * 4096, 0));

    /* a huge-page-sized mapping starts on a 2 MiB boundary, as the heap's segments want */
    u8 *seg = map(2UL << 20, 0);
    CHECK(seg && ((u64)seg & ((2UL << 20) - 1)) == 0);
    CHECK(sys(28, seg, 2UL << 20, 14) == 0);   /* MADV_HUGEPAGE: advice only */
    CHECK(sys(28, seg, 2UL << 20, 15) == 0);   /* MADV_NOHUGEPAGE */
    /* the heap maps 4 MiB and trims to an aligned 2 MiB when not placed aligned */
    u8 *four = map(4UL << 20, 0);
    CHECK(four);
    CHECK(sys(11, four, 1UL << 20, 0) == 0);
    CHECK(sys(11, four + (3UL << 20), 1UL << 20, 0) == 0);
    memset(four + (1UL << 20), 1, 2UL << 20);

    /* MADV_DONTNEED reads back zeros */
    memset(seg, 0x55, 2UL << 20);
    CHECK(sys(28, seg, 2UL << 20, 4) == 0);
    CHECK(all(seg, 2UL << 20, 0));

    /* munmap then map again gets memory back, zeroed */
    CHECK(sys(11, a, 4096, 0) == 0);
    u8 *a2 = map(4096, 0);
    CHECK(a2 && all(a2, 4096, 0));
    CHECK(sys(11, (u8 *)a2 + 1, 4096, 0) == -22);

    /* mremap grows, in place when it can, by moving otherwise; data is kept */
    u8 *g = map(8192, 0);
    memset(g, 7, 8192);
    u8 *blocker = map(4096, 0);
    i64 r = sys6(25, (i64)g, 8192, 64 * 4096, 1, 0, 0);
    CHECK(r > 0);
    u8 *moved = (u8 *)r;
    CHECK(all(moved, 8192, 7) && all(moved + 8192, 62 * 4096, 0));
    if (blocker == g + 8192) CHECK(moved != g);
    CHECK(sys6(25, (i64)moved, 64 * 4096, 32 * 4096, 0, 0, 0) == (i64)moved);  /* shrink */
    r = sys6(25, (i64)moved, 32 * 4096, 40 * 4096, 0, 0, 0);
    CHECK(r == (i64)moved || r == -12);        /* without MAYMOVE: in place or refused */

    /* a large Vec-like growth: 1 MiB to 16 MiB, contents preserved */
    u64 *v = map(1UL << 20, 0);
    for (u64 i = 0; i < (1UL << 17); i++) v[i] = i * 3;
    r = sys6(25, (i64)v, 1L << 20, 16L << 20, 1, 0, 0);
    CHECK(r > 0);
    v = (u64 *)r;
    for (u64 i = 0; i < (1UL << 17); i++) CHECK(v[i] == i * 3);
    v[(2UL << 20) - 1] = 1;

    /* refusals */
    CHECK(sys6(9, 0, 4096, 3, 0x02, 3, 0) == -22);   /* file mappings */
    CHECK(sys6(9, 0, 1L << 48, 3, 0x22, -1, 0) == -12);    /* more than the address space */
    CHECK(sys6(25, (i64)v, 16L << 20, 1L << 48, 1, 0, 0) == -12);
    u8 *tera = map(1UL << 40, 0);                            /* reserved, not backed */
    CHECK(tera && tera[(1UL << 40) - 1] == 0);
    CHECK(sys(11, tera, 1UL << 40, 0) == 0);
    CHECK(sys6(25, 0x1000, 4096, 8192, 1, 0, 0) == -14);   /* not this process's memory */

    /* memory goes back: map and unmap 64 MiB eight times */
    for (int i = 0; i < 8; i++) {
        u8 *big = map(64UL << 20, 0);
        CHECK(big);
        big[(64UL << 20) - 1] = 1;
        CHECK(sys(11, big, 64UL << 20, 0) == 0);
    }
    print("memory ok\n");
    return 0;
}
