/* /disk on virtio-blk. Built twice: disk.elf (first boot, on a fresh
 * zeroed image of DISK_BYTES) and disk2.elf (second boot, same image).
 * tests/diskimg.py checks the image from the host after each boot. */
#include "sys.h"

#define DISK_BYTES (2097152UL + 1536)   /* 2 MiB and 3 sectors: the last window is partial */
#define MARK1 1599997UL                /* "BOOT1-MARK", across a sector boundary */
#define MARK2 1699995UL                /* "BOOT2-MARK" */
static int fd;
static u32 done;

static u8 pat(u64 o) { return (u8)(o * 131 + (o >> 9) * 7 + 0x5A); }
static int same(const u8 *a, const char *b, u64 n) { while (n--) if (*a++ != (u8)*b++) return 0; return 1; }
static i64 pread(int f, void *b, u64 n, u64 off) { return sys6(17, f, (i64)b, (i64)n, (i64)off, 0, 0); }
static i64 pwrite(int f, const void *b, u64 n, u64 off) { return sys6(18, f, (i64)b, (i64)n, (i64)off, 0, 0); }
static i64 open(const char *path, int flags) { return sys6(257, 0xFFFFFF9C, (i64)path, flags, 0, 0, 0); }

/* Write or check the pattern over [off, off + n) in pieces of `step`,
 * taking short counts as they come. */
static void put(u8 *b, u64 off, u64 n, u64 step) {
    for (u64 i = 0; i < n; i++) b[i] = pat(off + i);
    for (u64 at = 0; at < n;) {
        i64 r = pwrite(fd, b + at, n - at < step ? n - at : step, off + at);
        CHECK(r > 0);
        at += (u64)r;
    }
}
static void check(u8 *b, u64 off, u64 n, u64 step) {
    memset(b, 0, n);
    for (u64 at = 0; at < n;) {
        i64 r = pread(fd, b + at, n - at < step ? n - at : step, off + at);
        CHECK(r > 0);
        at += (u64)r;
    }
    for (u64 i = 0; i < n; i++) CHECK(b[i] == pat(off + i));
}

static const u64 regions[][2] = { {1000, 3000}, {4095, 70000}, {511, 2}, {131071, 1}, {200001, 131075} };
static u8 big[140000];

static u8 tbuf[2][160000];
static void worker(void *arg) {
    u64 i = (u64)arg, off = 1048576 + i * 262144 + 3;
    for (int round = 0; round < 2; round++) {
        put(tbuf[i], off, 150000, i ? 4999 : 70001);
        check(tbuf[i], off, 150000, i ? 7001 : 65536);
    }
    __atomic_fetch_add(&done, 1, __ATOMIC_SEQ_CST);
    sys(202, &done, 129, 1);
}

int main(u64 *sp) {
    const char *name = (const char *)sp[1];
    int second = name[slen(name) - 5] == '2';   /* "...disk2.elf" */
    u8 b[64];
    u64 st[18];
    fd = (int)open("/disk", 0x80002);           /* O_RDWR | O_CLOEXEC */
    CHECK(fd == 3);
    CHECK(sys(5, fd, st, 0) == 0 && (st[3] & 0170000) == 0100000 && st[6] == DISK_BYTES);
    if (second) {
        CHECK(pread(fd, b, 10, MARK1) == 10 && same(b, "BOOT1-MARK", 10));
        print("disk2: found BOOT1-MARK\n");
        for (u64 i = 0; i < sizeof regions / sizeof regions[0]; i++) check(big, regions[i][0], regions[i][1], 1 << 20);
        CHECK(pwrite(fd, "BOOT2-MARK", 10, MARK2) == 10);
        CHECK(sys(74, fd, 0, 0) == 0);
        print("disk2 ok\n");
        return 0;
    }

    /* the pattern at unaligned offsets and lengths, across sectors and windows */
    for (u64 i = 0; i < sizeof regions / sizeof regions[0]; i++) put(big, regions[i][0], regions[i][1], 1 << 20);
    for (u64 i = 0; i < sizeof regions / sizeof regions[0]; i++) check(big, regions[i][0], regions[i][1], 1 << 20);
    CHECK(pread(fd, big, 1000, 500000) == 1000);
    for (int i = 0; i < 1000; i++) CHECK(big[i] == 0);   /* never written */
    CHECK(pread(fd, big, 100000, 30000) == 35536);       /* up to the end of its window */
    print("disk: pattern ok\n");

    /* the position: read, write, lseek; vectored calls do one buffer */
    CHECK(sys(8, fd, 400000, 0) == 400000);
    CHECK(sys(1, fd, "cursor", 6) == 6);
    CHECK(sys(8, fd, -6, 1) == 400000);
    CHECK(sys(0, fd, b, 6) == 6 && same(b, "cursor", 6));
    u64 iov[4] = {(u64)"ab", 2, (u64)"cd", 2};
    CHECK(sys(20, fd, iov, 2) == 2);
    CHECK(sys(8, fd, 0, 1) == 400008);
    CHECK(sys(8, fd, 0, 2) == (i64)DISK_BYTES);
    CHECK(sys(8, fd, -1, 0) == -22);

    /* the end of the device */
    CHECK(pread(fd, b, 10, DISK_BYTES) == 0);
    CHECK(pread(fd, b, 64, DISK_BYTES - 10) == 10);
    CHECK(pwrite(fd, b, 1, DISK_BYTES) == -28);           /* ENOSPC */
    CHECK(pwrite(fd, "ENDS++", 6, DISK_BYTES - 4) == 4);
    CHECK(pread(fd, b, 4, DISK_BYTES - 4) == 4 && same(b, "ENDS", 4));
    CHECK(sys(0, fd, b, 1) == 0);                           /* the position is at the end */
    print("disk: end ok\n");

    /* refusals */
    CHECK(open("/nope", 0) == -2 && open("/disk/", 0) == -2 && open("/disk-and-more", 0) == -2);
    CHECK(sys6(257, 5, (i64)"/disk", 0, 0, 0, 0) == -2);  /* only AT_FDCWD */
    int ro = (int)open("/disk", 0);
    CHECK(ro == 4 && pwrite(ro, b, 1, 0) == -9 && pread(ro, b, 1, 0) == 1);
    CHECK(sys(3, ro, 0, 0) == 0 && sys(3, ro, 0, 0) == -9 && pread(ro, b, 1, 0) == -9);
    CHECK(sys(77, fd, 0, 0) == -22 && sys(217, fd, b, 64) == -20);
    CHECK(pread(fd, b, 0, 0) == 0 && pread(fd, b, 1, -5L) == -22);
    CHECK(pread(fd, (void *)0x1000, 10, 0) == -14);
    CHECK(sys(3, 99, 0, 0) == -9);

    /* two threads doing I/O at once */
    for (u64 i = 0; i < 2; i++) CHECK(spawn(worker, (void *)i));
    for (u32 d; (d = __atomic_load_n(&done, __ATOMIC_SEQ_CST)) < 2;) sys(202, &done, 128, d);
    print("disk: two threads ok\n");

    CHECK(pwrite(fd, "BOOT1-MARK", 10, MARK1) == 10);
    CHECK(sys(74, fd, 0, 0) == 0 && sys(75, fd, 0, 0) == 0);  /* fsync, fdatasync */
    CHECK(sys(3, fd, 0, 0) == 0);
    print("disk ok\n");
    return 0;
}
