/* The main thread faults while its other threads spin, so on several CPUs
 * they are running elsewhere when the process ends. The nucleus must stop
 * them before it gives their memory to anyone else, and other programs
 * must carry on.
 *
 * Other programs compete for the CPUs, so a spinner may be waiting for a
 * CPU rather than running when the main thread faults; the nucleus then
 * frees it at once and rightly says nothing about stopping it. So the main
 * thread faults only right after it has seen all three spinners advance in
 * two short windows in a row (a few hundred reads each, with no system
 * call): then all four threads were running at once, and a running thread
 * loses its CPU only when its time slice ends (10 ms, far longer than the
 * windows). This makes the stop all but certain; it does not prove it.
 * With one CPU the spinners never advance beside it, and it faults after
 * 2 s anyway. */
#include "sys.h"

static volatile u64 spins[3];

static void spinner(void *arg) {
    volatile u64 *mine = &spins[(u64)arg];
    u8 *page = map(1 << 20, 0);       /* keeps writing its own memory */
    for (u64 i = 0;; i++) { (*mine)++; page[i % (1 << 20)] = 0xEE; }
}

/* 1 if all three spinners advance while this thread reads them at most 500 times */
static int advancing(void) {
    u64 a = spins[0], b = spins[1], c = spins[2];
    for (int k = 0; k < 500; k++)
        if (spins[0] != a && spins[1] != b && spins[2] != c) return 1;
    return 0;
}

int main(u64 *sp) {
    (void)sp;
    for (u64 i = 0; i < 3; i++) CHECK(spawn(spinner, (void *)i));
    /* past the first pass over their pages, so they no longer enter the nucleus */
    while (spins[0] < 1 << 20 || spins[1] < 1 << 20 || spins[2] < 1 << 20) sys(24, 0, 0, 0);
    print("spinners running, now faulting once all run at once\n");
    u64 t0 = now_ns(1);
    for (u64 k = 1; !(advancing() && advancing()); k++)
        if (k % 4096 == 0 && now_ns(1) - t0 > 2000000000UL) break;
    return (int)*(volatile u64 *)0;
}
