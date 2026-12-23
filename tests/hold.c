/* Keeps the machine up for a program that exits as soon as it has drawn:
 * the nucleus halts once every process has exited, so this one waits for a
 * console line (the host sends it after the screendump), then exits 0. */
#include "sys.h"

int main(u64 *sp) {
    (void)sp;
    char c;
    print("hold: waiting\n");
    for (;;) {
        i64 r = sys(0, 0, &c, 1);
        CHECK(r == 1);
        if (c == '\n') break;
    }
    print("hold ok\n");
    return 0;
}
