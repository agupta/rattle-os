/* /kbd on the PS/2 keyboard (docs/STAGE5.md): reads the scancodes of
 * keys the host presses over QMP and prints them in hex; the host checks
 * the line. Also checks the display paths are there or absent as the
 * program's name says ("...nofb.elf": run with -vga none). */
#include "sys.h"

#define KEYS 6                        /* the host presses a, b, Enter: make and break each */
static i64 open(const char *path, int flags) { return sys6(257, 0xFFFFFF9C, (i64)path, flags, 0, 0, 0); }

int main(u64 *sp) {
    const char *name = (const char *)sp[1];
    int nofb = name[slen(name) - 8] == 'n';       /* "...nofb.elf" */
    u64 st[18];
    u8 b[64];
    if (nofb) {
        CHECK(open("/fb", 2) == -2);
        CHECK(open("/fb.info", 0) == -2);
        print("kbd: no display\n");
    } else {
        i64 f = open("/fb", 2);
        CHECK(f >= 3 && sys(3, f, 0, 0) == 0);
    }
    int fd = (int)open("/kbd", 0);
    CHECK(fd >= 3);
    CHECK(sys(5, fd, st, 0) == 0 && (st[3] & 0170000) == 020000);  /* S_IFCHR */
    CHECK(sys(1, fd, b, 1) == -9);                /* read-only */
    CHECK(sys6(17, fd, (i64)b, 1, 0, 0, 0) == -29);
    CHECK(sys(0, fd, b, 0) == 0);
    print("kbd: reading\n");
    u64 got = 0;
    while (got < KEYS) {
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
    print("kbd:"); print(s); print("\n");
    print("kbd ok\n");
    return 0;
}
