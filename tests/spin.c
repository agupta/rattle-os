/* Runs for one second beside a program blocked in read, on one CPU, and
 * counts the times it lost the CPU for 8 ms or more. A reader that spun
 * instead of sleeping would take a 10 ms slice about every other slice. */
#include "sys.h"

int main(u64 *sp) {
    (void)sp;
    u64 t0 = now_ns(1), last = t0, now, gaps = 0;
    while ((now = now_ns(1)) - t0 < 1000000000UL) {
        if (now - last >= 8000000) gaps++;
        last = now;
    }
    print("spin: "); printn((i64)gaps); print(" gaps\n");
    CHECK(gaps < 5);
    print("spin ok\n");
    return 0;
}
