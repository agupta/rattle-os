/* Wall-clock time and /random (docs/STAGE5.md, "trust"). The host feeds its own time
 * (`date +%s`) to the console; CLOCK_REALTIME, read from the CMOS RTC at boot, must be within
 * 5 s of it and advance with the monotonic clock. /random reads as bytes from RDRAND: a read
 * returns all it was asked for, two reads differ, the bits are about half ones, and it is a
 * read-only character device without positions. */
#include "sys.h"

int main(u64 *sp) {
    (void)sp;
    char line[32];
    u64 got = 0, host = 0;
    print("clock: reading\n");     /* the test feeds the time once this line is out */
    while (got == 0 || line[got - 1] != '\n') {
        i64 r = sys(0, 0, line + got, sizeof line - got);
        CHECK(r > 0);
        got += (u64)r;
    }
    for (u64 i = 0; i + 1 < got; i++) { CHECK(line[i] >= '0' && line[i] <= '9'); host = host * 10 + (u64)(line[i] - '0'); }
    u64 guest = now_ns(0) / 1000000000UL;
    print("clock: guest "); printn((i64)guest); print(", host "); printn((i64)host); print("\n");
    CHECK(guest + 5 >= host && guest <= host + 5);
    print("clock: realtime within 5 s of the host\n");
    u64 r0 = now_ns(0), m0 = now_ns(1), nap[2] = {1, 0};
    CHECK(sys(35, nap, 0, 0) == 0);
    u64 dr = now_ns(0) - r0, dm = now_ns(1) - m0;
    CHECK(dr >= 1000000000UL && dr < 1200000000UL && dr + 2000000 >= dm && dr <= dm + 2000000);

    static u8 a[4096], b[4096];
    i64 fd = sys6(257, 0xFFFFFF9C, (i64)"/random", 0, 0, 0, 0);
    CHECK(fd >= 0);
    CHECK(sys(0, fd, a, sizeof a) == (i64)sizeof a);
    CHECK(sys(0, fd, b, 5) == 5);
    CHECK(sys(0, fd, b, sizeof b) == (i64)sizeof b);
    u64 ones = 0, same = 0;
    for (u64 i = 0; i < sizeof a; i++) { for (int k = 0; k < 8; k++) ones += a[i] >> k & 1; same += a[i] == b[i]; }
    print("random: "); printn((i64)ones); print(" ones in 32768 bits, "); printn((i64)same); print(" equal bytes of 4096\n");
    CHECK(ones > 16384 - 800 && ones < 16384 + 800 && same < 64);
    u64 st[18];
    CHECK(sys(5, fd, st, 0) == 0 && (st[3] & 0170000) == 020000);  /* S_IFCHR */
    CHECK(sys(1, fd, a, 1) == -9);    /* read-only */
    CHECK(sys6(17, fd, (i64)a, 1, 0, 0, 0) == -29);  /* no pread */
    CHECK(sys(8, fd, 0, 0) == -29);   /* no lseek */
    CHECK(sys(0, fd, 16, 8) == -14);  /* a bad buffer */
    CHECK(sys(0, fd, a, 0) == 0);
    CHECK(sys(3, fd, 0, 0) == 0);
    i64 fd2 = sys6(257, 0xFFFFFF9C, (i64)"/random", 2, 0, 0, 0);   /* O_RDWR: still read-only */
    CHECK(fd2 >= 0 && sys(1, fd2, a, 1) == -9 && sys(0, fd2, a, 1) == 1);
    CHECK(sys6(257, 0xFFFFFF9C, (i64)"/randomx", 0, 0, 0, 0) == -2);
    CHECK(sys6(257, 0xFFFFFF9C, (i64)"/rando", 0, 0, 0, 0) == -2);
    print("random ok\n");
    print("clock ok\n");
    return 0;
}
