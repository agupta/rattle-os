/* Console input on fd 0 (run with input fed to the serial port some
 * seconds after boot): the first read blocks until bytes arrive; then a
 * read returns what is buffered, up to its count. */
#include "sys.h"

static int same(const char *a, const char *b, u64 n) { while (n--) if (*a++ != *b++) return 0; return 1; }

int main(u64 *sp) {
    (void)sp;
    char buf[64];
    print("console: reading\n");
    u64 t0 = now_ns(1);
    i64 r = sys(0, 0, buf, sizeof buf);
    u64 waited = now_ns(1) - t0, got = (u64)r;
    CHECK(r > 0);
    while (buf[got - 1] != '\n') {
        r = sys(0, 0, buf + got, sizeof buf - got);
        CHECK(r > 0);
        got += (u64)r;
    }
    print("console: line after "); printn((i64)(waited / 1000000)); print(" ms\n");
    CHECK(got == 12 && same(buf, "hello world\n", 12));
    CHECK(waited > 200000000);        /* it blocked until the input came */

    /* the next line arrives while we sleep; reads then take what is there */
    u64 nap[2] = {2, 0};
    CHECK(sys(35, nap, 0, 0) == 0);
    CHECK(sys(0, 0, buf, 3) == 3 && same(buf, "xyz", 3));
    u64 iov[4] = {(u64)buf, 0, (u64)buf + 8, 64};   /* readv: an empty buffer, then one */
    CHECK(sys(19, 0, iov, 2) == 3 && same(buf + 8, "12\n", 3));

    u64 st[18];
    CHECK(sys(5, 0, st, 0) == 0 && (st[3] & 0170000) == 020000);  /* S_IFCHR */
    CHECK(sys(0, 1, buf, 1) == -9);   /* fd 1 is output only */
    CHECK(sys(1, 0, buf, 1) == -9);   /* fd 0 input only */
    CHECK(sys6(17, 0, (i64)buf, 1, 0, 0, 0) == -29);  /* no pread on the console */
    CHECK(sys(8, 0, 0, 0) == -29);    /* nor lseek */
    CHECK(sys(0, 0, buf, 0) == 0);    /* a read of nothing does not block */
    /* no devices are attached in this test */
    CHECK(sys6(257, 0xFFFFFF9C, (i64)"/disk", 0, 0, 0, 0) == -2);
    CHECK(sys6(257, 0xFFFFFF9C, (i64)"/net", 0, 0, 0, 0) == -2);
    CHECK(sys6(257, 0xFFFFFF9C, (i64)"/net.mac", 0, 0, 0, 0) == -2);
    print("console ok\n");
    return 0;
}
