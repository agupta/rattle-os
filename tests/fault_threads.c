/* The main thread faults while its other threads spin, so on several CPUs
 * they are running elsewhere when the process ends. The nucleus must stop
 * them before it gives their memory to anyone else, and other programs
 * must carry on. */
#include "sys.h"

static volatile u64 spins[3];

static void spinner(void *arg) {
    volatile u64 *mine = &spins[(u64)arg];
    u8 *page = map(1 << 20, 0);       /* keeps writing its own memory */
    for (u64 i = 0;; i++) { (*mine)++; page[i % (1 << 20)] = 0xEE; }
}

int main(u64 *sp) {
    (void)sp;
    for (u64 i = 0; i < 3; i++) CHECK(spawn(spinner, (void *)i));
    while (!spins[0] || !spins[1] || !spins[2]) sys(24, 0, 0, 0);
    print("spinners running, now faulting\n");
    return (int)*(volatile u64 *)0;
}
