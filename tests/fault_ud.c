/* A Rattle panic ends in ud2 (runtime lib.rt), after writing its message. */
#include "sys.h"
int main(u64 *sp) { (void)sp; print("about to abort\n"); __asm__ volatile("ud2"); return 0; }
