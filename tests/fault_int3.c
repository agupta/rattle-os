/* Rattle's stack overflow routine is int3 then ud2 (runtime lib.rt). */
#include "sys.h"
int main(u64 *sp) { (void)sp; __asm__ volatile("int3; ud2"); return 0; }
