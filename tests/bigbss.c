/* 256 MiB of .bss, like a default Rattle executable's table space, at
 * -m 256M: only touched pages may cost memory. The nucleus itself writes
 * into an untouched page (sysinfo into .bss, as Rattle's start code does). */
#include "sys.h"

#define BIG (256UL << 20)
static u8 big[BIG];
static u64 info_in_bss[14 + 512];

int main(u64 *sp) {
    (void)sp;
    u64 *info = info_in_bss + 512;    /* likely on a page nothing touched yet */
    CHECK(sys(99, info, 0, 0) == 0);
    u64 before = info[5];
    print("free before: "); printn((i64)(before >> 20)); print(" MiB of "); printn((i64)(info[4] >> 20)); print("\n");
    CHECK(info[4] < BIG + (64UL << 20));   /* really less RAM than .bss plus a bit */
    for (u64 k = 0; k < 64; k++) {    /* 64 scattered pages */
        u64 at = (k * 0x3FFF001UL) % BIG;
        CHECK(big[at] == 0);
        big[at] = (u8)(k + 1);
    }
    for (u64 k = 0; k < 64; k++) CHECK(big[(k * 0x3FFF001UL) % BIG] == (u8)(k + 1));
    for (u64 at = 12345; at < BIG; at += 7777777) CHECK(big[at] == 0 || big[at] < 65);
    CHECK(big[BIG - 1] == 0);
    CHECK(sys(99, info, 0, 0) == 0);
    print("free after: "); printn((i64)(info[5] >> 20)); print(" MiB\n");
    CHECK(before - info[5] < (4UL << 20));   /* about 100 pages, not 256 MiB */
    print("bigbss ok\n");
    return 0;
}
