/* /fb and /fb.info on QEMU's std VGA (docs/STAGE5.md). Draws a known
 * picture with pwrite64 and write at several offsets and sizes, reads it
 * back, then waits for a console line: meanwhile the host takes a
 * screendump and tests/fbcheck.py compares every pixel with its own copy
 * of the picture. */
#include "sys.h"

#define W 1024
#define H 768
#define SIZE (W * H * 4UL)
static i64 open(const char *path, int flags) { return sys6(257, 0xFFFFFF9C, (i64)path, flags, 0, 0, 0); }
static i64 pread(int f, void *b, u64 n, u64 off) { return sys6(17, f, (i64)b, (i64)n, (i64)off, 0, 0); }
static i64 pwrite(int f, const void *b, u64 n, u64 off) { return sys6(18, f, (i64)b, (i64)n, (i64)off, 0, 0); }

/* The picture before the patches below; tests/fbcheck.py has the same. */
static void pixel(u8 *p, u64 x, u64 y) {
    p[0] = (u8)x;                                 /* B */
    p[1] = (u8)y;                                 /* G */
    p[2] = (u8)((x >> 8) * 64 + (y >> 8) * 16 + ((x ^ y) & 15));  /* R */
    p[3] = (u8)(x * 7 + y);                       /* X: not shown, but kept */
}
static u8 img[SIZE], back[SIZE];

int main(u64 *sp) {
    (void)sp;
    u64 st[18];
    u32 info[2];
    int fi = (int)open("/fb.info", 0);
    CHECK(fi >= 3);
    CHECK(sys(5, fi, st, 0) == 0 && (st[3] & 0170000) == 0100000 && st[6] == 8);
    CHECK(sys(0, fi, info, 8) == 8 && info[0] == W && info[1] == H);
    CHECK(sys(0, fi, info, 8) == 0);              /* at the end */
    CHECK(pread(fi, info, 8, 4) == 4 && info[0] == H);
    CHECK(sys(1, fi, info, 4) == -9);             /* read-only */
    CHECK(sys(3, fi, 0, 0) == 0);

    int fd = (int)open("/fb", 2);                 /* O_RDWR */
    CHECK(fd >= 3);
    CHECK(sys(5, fd, st, 0) == 0 && (st[3] & 0170000) == 0100000 && st[6] == SIZE);
    for (u64 y = 0; y < H; y++)
        for (u64 x = 0; x < W; x++) pixel(img + 4 * (y * W + x), x, y);
    /* rows 0..299 one pwrite each; 300..599 in one call; 600..767 with
     * write at the position, in pieces that do not end on a pixel */
    for (u64 y = 0; y < 300; y++) CHECK(pwrite(fd, img + y * 4096, 4096, y * 4096) == 4096);
    CHECK(pwrite(fd, img + 300 * 4096, 300 * 4096, 300 * 4096) == 300 * 4096);
    CHECK(sys(8, fd, 600 * 4096, 0) == 600 * 4096);
    for (u64 at = 600 * 4096; at < SIZE;) {
        u64 n = SIZE - at < 12345 ? SIZE - at : 12345;
        CHECK(sys(1, fd, img + at, n) == (i64)n);
        at += n;
    }
    CHECK(sys(8, fd, 0, 1) == (i64)SIZE);         /* the position followed */

    /* patches: 3 bytes at pixel (100, 100) + 1, so G, R, X change and B stays */
    static const u8 three[3] = {0xAA, 0xBB, 0xCC};
    CHECK(pwrite(fd, three, 3, 4 * (100 * W + 100) + 1) == 3);
    memcpy(img + 4 * (100 * W + 100) + 1, three, 3);
    /* a 40x20 block at (500, 400): pure blue, green, red, white stripes in B,G,R,X */
    for (u64 y = 400; y < 420; y++) {
        u8 row[160];
        for (u64 i = 0; i < 40; i++) {
            u8 *p = row + 4 * i;
            p[0] = i < 10 || i >= 30 ? 0xFF : 0; p[1] = (i >= 10 && i < 20) || i >= 30 ? 0xFF : 0;
            p[2] = i >= 20 ? 0xFF : 0; p[3] = 0x5A;
        }
        CHECK(pwrite(fd, row, 160, 4 * (y * W + 500)) == 160);
        memcpy(img + 4 * (y * W + 500), row, 160);
    }
    /* the end: 8 bytes at the last pixel write 4; at the end is ENOSPC */
    static const u8 eight[8] = {1, 2, 3, 4, 5, 6, 7, 8};
    CHECK(pwrite(fd, eight, 8, SIZE - 4) == 4);
    memcpy(img + SIZE - 4, eight, 4);
    CHECK(pwrite(fd, eight, 1, SIZE) == -28);
    CHECK(pwrite(fd, eight, 1, SIZE + 4096) == -28);
    CHECK(sys(1, fd, eight, 1) == -28);           /* the position is at the end */
    CHECK(pwrite(fd, eight, 1, -1L) == -22);

    /* pread64 reads it all back, X bytes included; past the end is 0 */
    CHECK(pread(fd, back, SIZE, 0) == (i64)SIZE);
    for (u64 i = 0; i < SIZE; i++) CHECK(back[i] == img[i]);
    CHECK(pread(fd, back, 16, SIZE - 8) == 8);
    CHECK(pread(fd, back, 16, SIZE) == 0);
    print("fb: drawn\n");

    char c;
    while (sys(0, 0, &c, 1) == 1 && c != '\n') {}  /* the host has taken its screendump */
    print("fb ok\n");
    return 0;
}
