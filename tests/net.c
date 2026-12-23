/* /net and /net.mac on virtio-net with QEMU user networking: ask the
 * gateway 10.0.2.2 for its hardware address by ARP and read the reply. */
#include "sys.h"

static i64 open(const char *path, int flags) { return sys6(257, 0xFFFFFF9C, (i64)path, flags, 0, 0, 0); }
static void hex(const u8 *m) {
    char s[18];
    for (int i = 0; i < 6; i++) {
        s[3 * i] = "0123456789abcdef"[m[i] >> 4];
        s[3 * i + 1] = "0123456789abcdef"[m[i] & 15];
        s[3 * i + 2] = i < 5 ? ':' : '\n';
    }
    sys(1, 1, s, 18);
}
static void watchdog(void *arg) {   /* a read that never returned fails the test, not the run */
    (void)arg;
    u64 t[2] = {20, 0};
    sys(35, t, 0, 0);
    print("net: no reply in 20 s\n");
    exit_group(1);
}

static u8 frame[2048];
static i64 arp(int fd, const u8 *mac) {
    static const u8 head[] = {0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0, 0, 0, 0, 0, 0, 0x08, 0x06,
                              0, 1, 0x08, 0, 6, 4, 0, 1};
    u8 f[42] = {0};
    memcpy(f, head, sizeof head);
    memcpy(f + 6, mac, 6);
    memcpy(f + 22, mac, 6);                       /* sender: us, 10.0.2.15 */
    f[28] = 10; f[29] = 0; f[30] = 2; f[31] = 15;
    f[38] = 10; f[39] = 0; f[40] = 2; f[41] = 2;  /* target: the gateway */
    return sys(1, fd, f, sizeof f);
}

int main(u64 *sp) {
    (void)sp;
    u8 mac[8], st[144];
    int m = (int)open("/net.mac", 0);
    CHECK(m >= 3);
    CHECK(sys(0, m, mac, 8) == 6);
    CHECK(sys(0, m, mac + 6, 2) == 0);            /* then the end */
    CHECK(sys6(17, m, (i64)(mac + 6), 2, 4, 0, 0) == 2 && mac[6] == mac[4] && mac[7] == mac[5]);
    CHECK(sys(5, m, st, 0) == 0 && *(u64 *)(st + 48) == 6);
    CHECK(sys(1, m, mac, 1) == -9);               /* read only */
    CHECK(sys(3, m, 0, 0) == 0);
    print("net: mac "); hex(mac);
    CHECK(mac[0] == 0x52 && mac[1] == 0x54 && mac[2] == 0);   /* QEMU's prefix */

    CHECK(spawn(watchdog, 0));
    int fd = (int)open("/net", 2);
    CHECK(fd >= 3);
    CHECK(sys(1, fd, frame, 1515) == -90);        /* EMSGSIZE: longer than Ethernet allows */
    CHECK(sys6(18, fd, (i64)frame, 42, 0, 0, 0) == -29);  /* no offsets */
    CHECK(arp(fd, mac) == 42);
    for (;;) {
        i64 n = sys(0, fd, frame, sizeof frame);
        CHECK(n > 0);
        if (n >= 42 && frame[12] == 8 && frame[13] == 6 && frame[21] == 2 &&
            frame[28] == 10 && frame[29] == 0 && frame[30] == 2 && frame[31] == 2) break;
    }
    for (int i = 0; i < 6; i++) CHECK(frame[i] == mac[i]);
    print("net: 10.0.2.2 is at "); hex(frame + 22);
    /* a frame longer than the buffer is cut */
    CHECK(arp(fd, mac) == 42);
    CHECK(sys(0, fd, frame, 20) == 20 && frame[12] == 8 && frame[13] == 6);
    print("net ok\n");
    return 0;
}
