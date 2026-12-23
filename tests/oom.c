/* Touch more memory than the machine has: the nucleus must kill only this. */
#include "sys.h"
int main(u64 *sp) {
    (void)sp;
    u8 *p = map(1UL << 30, 0);
    CHECK(p);
    print("touching 1 GiB\n");
    for (u64 at = 0; at < (1UL << 30); at += 4096) p[at] = 1;
    print("FAILED: touched 1 GiB in 256 MiB\n");
    return 1;
}
