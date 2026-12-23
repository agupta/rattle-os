/* Follows the start code of Rattle's runtime (compiler/backend/runtime/src/
 * launch.rt, thread.rt run_program) step by step, then checks the other
 * calls that start-up and std make. */
#include "sys.h"

static const char *skip(const char *s) { while (*s++) {} return s; }

int main(u64 *sp) {
    /* find_top: argc, argv, envp lists; the path follows the last string */
    CHECK(sp[0] == 1 && sp[1] && sp[2] == 0 && sp[3] == 0);
    u64 *aux = sp + 4;
    int pagesz = 0;
    for (; aux[0]; aux += 2) if (aux[0] == 6) pagesz = aux[1] == 4096;
    CHECK(pagesz);
    const char *arg = (const char *)sp[1], *path = skip(arg);
    CHECK(path[0] && slen(path) == slen(arg));
    u64 rbp = ((u64)skip(path) + 9216) & ~4095UL;   /* at or above the top of the stack */
    CHECK(rbp >= (u64)sp);

    /* ask_for_memory, ask_for_limit */
    u64 info[14];
    CHECK(sys(99, info, 0, 0) == 0);
    CHECK(info[4] >= (64UL << 20) && *(u32 *)(info + 13) == 1 && info[5] <= info[4]);
    u64 most = info[4] + info[8], lim[2];
    CHECK(sys(97, 3, lim, 0) == 0);
    u64 size = lim[0] < most ? lim[0] : most;

    /* claim_stack: probe with rt_sigprocmask(3, set, 0, 8), halving until EINVAL */
    i64 r;
    for (;; size /= 2) {
        u64 low = rbp - (size & ~4095UL);
        CHECK(low + 4096 + 16 < (u64)sp);
        r = sys6(14, 3, (i64)low, 0, 8, 0, 0);
        if (r == -22) break;
        CHECK(r == -14);
    }
    u64 low = rbp - (size & ~4095UL);
    print("stack claimed: "); printn((i64)(rbp - low) >> 10); print(" KiB\n");
    CHECK(rbp - low >= (1UL << 20));
    for (volatile u8 *p = (u8 *)low; p < (u8 *)sp - 4096; p += 4096) *p = 1;  /* all of it usable */
    CHECK(sys6(14, 3, 16, 0, 8, 0, 0) == -14);       /* page 0 is not the process's */

    /* ignore_broken_pipes: rt_sigaction(SIGPIPE, {SIG_IGN}, 0, 8) */
    u64 act[4] = {1, 0, 0, 0}, old[4];
    CHECK(sys6(13, 13, (i64)act, 0, 8, 0, 0) == 0);
    CHECK(sys6(13, 13, (i64)act, (i64)old, 8, 0, 0) == 0);
    /* std's rt_sigprocmask_block */
    u64 set = 1UL << 12, oset = 5;
    CHECK(sys6(14, 0, (i64)&set, (i64)&oset, 8, 0, 0) == 0 && oset == 0);

    /* the panic report: pwritev2(2, iov, 1, -1, 0, 0) */
    const char msg[] = "report via pwritev2\n";
    u64 iov[2] = {(u64)msg, sizeof msg - 1};
    CHECK(sys6(328, 2, (i64)iov, 1, -1, 0, 0) == (i64)sizeof msg - 1);
    CHECK(sys6(328, 2, (i64)iov, 1, 0, 0, 0) == -29);
    CHECK(sys(20, 1, iov, 1) == (i64)sizeof msg - 1);
    CHECK(sys(1, 7, msg, 1) == -9);

    /* clocks, randomness, ids */
    CHECK(now_ns(0) / 1000000000UL > 1700000000UL);   /* realtime from the RTC: after 2023 */
    u64 t0 = now_ns(1);
    CHECK(now_ns(1) >= t0);
    u64 ts[2];
    CHECK(sys(228, 99, ts, 0) == -22);
    u64 rnd[4] = {0, 0, 0, 0};
    CHECK(sys(318, rnd, sizeof rnd, 0) == (i64)sizeof rnd);
    CHECK(rnd[0] | rnd[1] | rnd[2] | rnd[3]);
    CHECK(sys(39, 0, 0, 0) > 0 && sys(186, 0, 0, 0) > 0);

    /* anything else is logged and refused */
    CHECK(sys(999, 0, 0, 0) == -38);
    CHECK(sys(158, 0x1002, 0, 0) == -38);   /* arch_prctl: Rattle uses r14, not FS */

    print("startup ok\n");
    return 0;
}
