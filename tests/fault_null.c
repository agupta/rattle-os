/* A load from address 0: the nucleus leaves page 0 unmapped. */
#include "sys.h"
int main(u64 *sp) { (void)sp; volatile u64 *p = 0; __asm__ volatile("" : "+r"(p)); return (int)*p; }
