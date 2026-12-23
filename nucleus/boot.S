/* Nucleus entry: multiboot1 (32-bit protected mode) -> 64-bit long mode.
 * Everything runs in ring 0 in one identity-mapped address space.
 *
 * Every way into the nucleus (interrupt, exception, SYSCALL) builds the
 * same frame (struct frame in kernel.c) and every way out is IRETQ from
 * one. A task switch is a copy of frames, so no task keeps state on a
 * nucleus stack and the nucleus needs no per-task stacks. */
.section .multiboot, "a"
.align 4
.long 0x1BADB002
.long 3                           /* page-aligned modules, memory map */
.long -(0x1BADB002 + 3)

.section .bss
.align 4096
.globl pml4
pml4: .skip 4096
pdpt: .skip 4096
pd:   .skip 4 * 4096              /* 4 GiB in 2 MiB pages */
pt0:  .skip 4096                  /* first 2 MiB in 4 KiB pages; page 0 absent */
      .skip 16384
.globl kstack_top
kstack_top:                       /* the boot processor's SYSCALL and interrupt stack */

.section .data
.align 16
.globl gdt
gdt:
    .quad 0
    .quad 0x00AF9A000000FFFF      /* 0x08: 64-bit code */
    .quad 0x00CF92000000FFFF      /* 0x10: data */
    .quad 0x00CF9A000000FFFF      /* 0x18: 32-bit code, for starting other CPUs */
    .fill 32, 8, 0                /* 0x20: a TSS for each CPU, filled in by kernel.c */
gdt_end:
gdt_ptr:
    .word . - gdt - 1
    .long gdt

.section .text
.code32
.globl _start
_start:
    cli
    mov $kstack_top, %esp

    movl $pdpt + 3, pml4
    xor %ecx, %ecx
1:  mov %ecx, %eax                /* pdpt[i] = pd + 4096 i */
    shl $12, %eax
    add $pd + 3, %eax
    mov %eax, pdpt(,%ecx,8)
    inc %ecx
    cmp $4, %ecx
    jne 1b
    xor %ecx, %ecx
1:  mov %ecx, %eax                /* identity-map 4 GiB with 2 MiB pages */
    shl $21, %eax
    or $0x83, %eax
    mov %eax, pd(,%ecx,8)
    inc %ecx
    cmp $2048, %ecx
    jne 1b
    movl $pt0 + 3, pd             /* ...but the first 2 MiB in 4 KiB pages, */
    mov $1, %ecx                  /* leaving page 0 absent to catch null */
1:  mov %ecx, %eax
    shl $12, %eax
    or $3, %eax
    mov %eax, pt0(,%ecx,8)
    inc %ecx
    cmp $512, %ecx
    jne 1b

    mov $pml4, %eax
    mov %eax, %cr3
    mov %cr4, %eax
    or $0x40620, %eax             /* PAE | OSFXSR | OSXMMEXCPT | OSXSAVE */
    mov %eax, %cr4
    mov $0xC0000080, %ecx         /* EFER */
    rdmsr
    or $0x101, %eax               /* SCE | LME */
    wrmsr
    mov %cr0, %eax
    and $0xFFFFFFFB, %eax         /* clear EM */
    or $0x80000002, %eax          /* PG | MP */
    mov %eax, %cr0
    lgdt gdt_ptr
    ljmp $0x08, $long_mode

.code64
long_mode:
    mov $0x10, %ax
    mov %ax, %ds
    mov %ax, %es
    mov %ax, %ss
    mov %ax, %fs
    mov %ax, %gs

    mov %ebx, %edi                /* multiboot info */
    call kmain
2:  hlt
    jmp 2b

/* Linux x86-64 syscall ABI: nr in rax, args rdi rsi rdx r10 r8 r9;
 * the kernel clobbers only rax, rcx (= rip) and r11 (= rflags). The
 * caller may have a red zone, so switch stacks before touching memory.
 * FMASK has cleared IF, so nothing can run in between. GS points at
 * this CPU's struct cpu: a scratch word, then its stack top. */
.globl syscall_entry
syscall_entry:
    mov %rsp, %gs:0
    mov %gs:8, %rsp
    push $0x10                    /* ss */
    push %gs:0                    /* rsp */
    push %r11                     /* rflags */
    push $0x08                    /* cs */
    push %rcx                     /* rip */
    push $0                       /* error code */
    push $0x100                   /* "vector" for a system call */
    push %rax
    push %rbx
    push %rcx
    push %rdx
    push %rsi
    push %rdi
    push %rbp
    push %r8
    push %r9
    push %r10
    push %r11
    push %r12
    push %r13
    push %r14
    push %r15
    mov %rsp, %rdi
    call syscall_trap
    jmp restore

/* Interrupt and exception stubs, 16 bytes apart. Those vectors where the
 * CPU pushes no error code push a 0 so that all frames look alike. */
.align 16
.globl isr_stubs
isr_stubs:
.set vec, 0
.rept 48
    .align 16
    .if (vec == 8) || (vec >= 10 && vec <= 14) || (vec == 17) || (vec == 21) || (vec == 29) || (vec == 30)
    .else
    push $0
    .endif
    push $vec
    jmp isr_common
    .set vec, vec + 1
.endr

isr_common:
    push %rax
    push %rbx
    push %rcx
    push %rdx
    push %rsi
    push %rdi
    push %rbp
    push %r8
    push %r9
    push %r10
    push %r11
    push %r12
    push %r13
    push %r14
    push %r15
    mov %rsp, %rdi
    call trap
restore:
    pop %r15
    pop %r14
    pop %r13
    pop %r12
    pop %r11
    pop %r10
    pop %r9
    pop %r8
    pop %rbp
    pop %rdi
    pop %rsi
    pop %rdx
    pop %rcx
    pop %rbx
    pop %rax
    add $16, %rsp                 /* vector and error code */
    iretq

/* void run(void): start the scheduler on an empty frame. */
.globl run
run:
    mov %gs:8, %rsp
    sub $176, %rsp
    mov %rsp, %rdi
    call begin
    jmp restore

/* The idle task: runs only when no other task can. */
.globl idle
idle:
    hlt
    jmp idle

/* Other CPUs start here in real mode, from a copy at 0x7000 (SIPI vector 7),
 * and join the boot processor's GDT and page tables. */
.code16
.globl tramp_start, tramp_end
tramp_start:
    cli
    xor %ax, %ax
    mov %ax, %ds
    lgdtl 0x7000 + (tramp_gdtr - tramp_start)
    mov %cr0, %eax
    or $1, %eax
    mov %eax, %cr0
    ljmpl $0x18, $(0x7000 + tramp32 - tramp_start)
.code32
tramp32:
    mov $0x10, %ax
    mov %ax, %ds
    mov %ax, %ss
    mov $pml4, %eax
    mov %eax, %cr3
    mov %cr4, %eax
    or $0x40620, %eax             /* PAE | OSFXSR | OSXMMEXCPT | OSXSAVE */
    mov %eax, %cr4
    mov $0xC0000080, %ecx         /* EFER: LME */
    rdmsr
    or $0x100, %eax
    wrmsr
    mov %cr0, %eax
    and $0xFFFFFFFB, %eax
    or $0x80000002, %eax          /* PG | MP */
    mov %eax, %cr0
    ljmp $0x08, $ap_long
tramp_gdtr:
    .word gdt_end - gdt - 1
    .long gdt
tramp_end:

.code64
ap_long:
    mov $0x10, %ax
    mov %ax, %ds
    mov %ax, %es
    mov %ax, %ss
    mov %ax, %fs
    mov %ax, %gs
    mov $1, %edi                  /* take the next CPU number */
    lock xadd %edi, ncpu(%rip)
    cmp $16, %edi                 /* NCPU in kernel.c: park any CPU beyond it */
    jae idle
    mov %rdi, %rsp                /* rsp = kstacks + 16 KiB (number + 1) */
    inc %rsp
    shl $14, %rsp
    add $kstacks, %rsp
    call ap_main
