/* Two threads load distinct values into all 16 YMM registers, then take
 * turns by busy-waiting on each other without any system call: only timer
 * preemption lets the other run. After many turns each checks that its
 * YMM registers survived, and so did a value in its red zone (interrupts
 * must not use the interrupted stack). */
#include "sys.h"

#define TURNS 30
static volatile u64 turn;             /* even: thread 0 runs, odd: thread 1 */
static u32 done;
static u64 redzone[2];
static u64 out[2][16][4] __attribute__((aligned(32)));

/* a call keeps gcc from putting spinner's own locals in its red zone */
__attribute__((noinline)) static void finished(void) { __atomic_fetch_add(&done, 1, __ATOMIC_SEQ_CST); }

static void spinner(void *arg) {
    u64 me = (u64)arg, seed[4] __attribute__((aligned(32)));
    for (int i = 0; i < 4; i++) seed[i] = 0x0101010101010101UL * (me * 16 + i + 1);
    /* ymm_k = seed + k (per 64-bit lane), all inside one asm so the compiler can't touch them */
    __asm__ volatile(
        "vmovdqa (%[seed]), %%ymm0\n"
        "vpcmpeqq %%ymm15, %%ymm15, %%ymm15\n"   /* all ones = -1 */
        "vpsubq %%ymm15, %%ymm0, %%ymm1\n"  "vpsubq %%ymm15, %%ymm1, %%ymm2\n"
        "vpsubq %%ymm15, %%ymm2, %%ymm3\n"  "vpsubq %%ymm15, %%ymm3, %%ymm4\n"
        "vpsubq %%ymm15, %%ymm4, %%ymm5\n"  "vpsubq %%ymm15, %%ymm5, %%ymm6\n"
        "vpsubq %%ymm15, %%ymm6, %%ymm7\n"  "vpsubq %%ymm15, %%ymm7, %%ymm8\n"
        "vpsubq %%ymm15, %%ymm8, %%ymm9\n"  "vpsubq %%ymm15, %%ymm9, %%ymm10\n"
        "vpsubq %%ymm15, %%ymm10, %%ymm11\n" "vpsubq %%ymm15, %%ymm11, %%ymm12\n"
        "vpsubq %%ymm15, %%ymm12, %%ymm13\n" "vpsubq %%ymm15, %%ymm13, %%ymm14\n"
        "vpsubq %%ymm15, %%ymm14, %%ymm15\n"
        "movq $0x5a5a5a5a, -8(%%rsp)\n"
        "xor %%ecx, %%ecx\n"
        "1: mov %%rcx, %%rax\n"              /* wait for turn == 2*i + me */
        "add %%rax, %%rax\n"
        "add %[me], %%rax\n"
        "2: cmp %%rax, (%[turn])\n"
        "jne 2b\n"
        "incq (%[turn])\n"
        "inc %%rcx\n"
        "cmp %[turns], %%rcx\n"
        "jne 1b\n"
        "mov -8(%%rsp), %%rax\n"
        "mov %%rax, (%[rz])\n"
        "vmovdqa %%ymm0, 0(%[out])\n"   "vmovdqa %%ymm1, 32(%[out])\n"
        "vmovdqa %%ymm2, 64(%[out])\n"  "vmovdqa %%ymm3, 96(%[out])\n"
        "vmovdqa %%ymm4, 128(%[out])\n" "vmovdqa %%ymm5, 160(%[out])\n"
        "vmovdqa %%ymm6, 192(%[out])\n" "vmovdqa %%ymm7, 224(%[out])\n"
        "vmovdqa %%ymm8, 256(%[out])\n" "vmovdqa %%ymm9, 288(%[out])\n"
        "vmovdqa %%ymm10, 320(%[out])\n" "vmovdqa %%ymm11, 352(%[out])\n"
        "vmovdqa %%ymm12, 384(%[out])\n" "vmovdqa %%ymm13, 416(%[out])\n"
        "vmovdqa %%ymm14, 448(%[out])\n" "vmovdqa %%ymm15, 480(%[out])\n"
        : : [seed] "r"(seed), [me] "r"(me), [turn] "r"(&turn), [turns] "i"(TURNS), [out] "r"(out[me]), [rz] "r"(&redzone[me])
        : "rax", "rcx", "memory", "xmm0", "xmm1", "xmm2", "xmm3", "xmm4", "xmm5", "xmm6", "xmm7",
          "xmm8", "xmm9", "xmm10", "xmm11", "xmm12", "xmm13", "xmm14", "xmm15");
    finished();
    sys(202, &done, 129, 0x7fffffff);
}

int main(u64 *sp) {
    (void)sp;
    u64 t0 = now_ns(1);
    CHECK(spawn(spinner, (void *)0));
    CHECK(spawn(spinner, (void *)1));
    while (__atomic_load_n(&done, __ATOMIC_SEQ_CST) < 2) sys(202, &done, 128, __atomic_load_n(&done, __ATOMIC_SEQ_CST));
    u64 ms = (now_ns(1) - t0) / 1000000;
    for (u64 me = 0; me < 2; me++)
        for (u64 k = 0; k < 16; k++)
            for (u64 i = 0; i < 4; i++)
                CHECK(out[me][k][i] == 0x0101010101010101UL * (me * 16 + i + 1) + k);
    CHECK(turn == 2 * TURNS);
    CHECK(redzone[0] == 0x5a5a5a5a && redzone[1] == 0x5a5a5a5a);
    print("preempt: "); printn(2 * TURNS); print(" turns (forced by the timer on one CPU) in "); printn((i64)ms); print(" ms\n");
    return 0;
}
