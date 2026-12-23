#include "sys.h"
int main(u64 *sp) {
    print("hello from ");
    print((const char *)sp[1]);
    print("\n");
    return 0;
}
