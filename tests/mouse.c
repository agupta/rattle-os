/* /mouse on the PS/2 mouse (docs/STAGE5.md): reads the packets of moves
 * and clicks the host makes over QMP and prints them in hex; the host
 * checks the line. Built with -DBYTES=17 as wheel.elf (wave 67): a move,
 * then the wheel turned one step each way through the monitor's
 * mouse_move dx dy dz: each turn a packet and its wheel byte, then the
 * packet of the release (docs/STAGE5.md, /mouse). */
#include "sys.h"

#ifndef BYTES
#define BYTES 9                       /* the host makes a move, a press, a release: 3 packets */
#endif
static i64 open(const char *path, int flags) { return sys6(257, 0xFFFFFF9C, (i64)path, flags, 0, 0, 0); }

int main(u64 *sp) {
    (void)sp;
    u64 st[18];
    u8 b[64];
    int fd = (int)open("/mouse", 0);
    CHECK(fd >= 3);
    CHECK(sys(5, fd, st, 0) == 0 && (st[3] & 0170000) == 020000);  /* S_IFCHR */
    CHECK(sys(1, fd, b, 1) == -9);                /* read-only */
    print("mouse: reading\n");
    u64 got = 0;
    while (got < BYTES) {
        i64 r = sys(0, fd, b + got, sizeof b - got);
        CHECK(r > 0);
        got += (u64)r;
    }
    char s[3 * sizeof b + 1];
    for (u64 i = 0; i < got; i++) {
        s[3 * i] = ' ';
        s[3 * i + 1] = "0123456789abcdef"[b[i] >> 4];
        s[3 * i + 2] = "0123456789abcdef"[b[i] & 15];
    }
    s[3 * got] = 0;
    print("mouse:"); print(s); print("\n");
    print("mouse ok\n");
    return 0;
}
