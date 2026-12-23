/* Nucleus entry: multiboot1 (32-bit protected mode) -> 64-bit long mode.
 * Everything runs in ring 0 in one identity-mapped address space. */
.section .multiboot, "a"
.align 4
.long 0x1BADB002
.long 0
.long -(0x1BADB002)

.section .bss
.align 4096
pml4: .skip 4096
pdpt: .skip 4096
pd:   .skip 4096
      .skip 65536
kstack_top:
      .skip 65536
sysstack_top:
user_rsp: .skip 8

.section .rodata
.align 16
gdt:
    .quad 0
    .quad 0x00AF9A000000FFFF      /* 0x08: 64-bit code */
    .quad 0x00CF92000000FFFF      /* 0x10: data */
gdt_ptr:
    .word . - gdt - 1
    .long gdt

.globl init_elf, init_elf_end
.align 16
init_elf:
    .incbin "build/init.elf"
init_elf_end:

.section .text
.code32
.globl _start
_start:
    cli
    mov $kstack_top, %esp

    /* identity-map the first 1 GiB with 2 MiB pages */
    movl $pdpt + 3, pml4
    movl $pd + 3, pdpt
    xor %ecx, %ecx
1:  mov %ecx, %eax
    shl $21, %eax
    or $0x83, %eax
    mov %eax, pd(,%ecx,8)
    inc %ecx
    cmp $512, %ecx
    jne 1b

    mov $pml4, %eax
    mov %eax, %cr3
    mov %cr4, %eax
    or $0x620, %eax               /* PAE | OSFXSR | OSXMMEXCPT */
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

    /* enable AVX state: Rattle assumes x86-64-v3 */
    mov %cr4, %rax
    or $0x40000, %rax             /* OSXSAVE */
    mov %rax, %cr4
    xor %ecx, %ecx
    xor %edx, %edx
    mov $7, %eax                  /* x87 | SSE | AVX */
    xsetbv

    /* SYSCALL lands in syscall_entry, staying in ring 0 */
    mov $0xC0000081, %ecx         /* STAR */
    xor %eax, %eax
    mov $0x00100008, %edx
    wrmsr
    mov $0xC0000082, %ecx         /* LSTAR */
    mov $syscall_entry, %eax
    xor %edx, %edx
    wrmsr
    mov $0xC0000084, %ecx         /* FMASK */
    xor %eax, %eax
    xor %edx, %edx
    wrmsr

    call kmain
2:  hlt
    jmp 2b

/* Linux x86-64 syscall ABI: nr in rax, args rdi rsi rdx r10 r8 r9;
 * clobbers only rax, rcx, r11. The caller may have a red zone, so
 * switch stacks before touching memory. */
syscall_entry:
    mov %rsp, user_rsp(%rip)
    mov $sysstack_top, %rsp
    push %rcx
    push %r11
    push %r9
    push %r8
    push %r10
    push %rdx
    push %rsi
    push %rdi
    push %rax
    sub $8, %rsp
    lea 8(%rsp), %rdi
    call syscall_handler
    add $16, %rsp
    pop %rdi
    pop %rsi
    pop %rdx
    pop %r10
    pop %r8
    pop %r9
    pop %r11
    pop %rcx
    push %r11
    popfq
    mov user_rsp(%rip), %rsp
    jmp *%rcx

/* void enter_program(u64 entry, u64 sp) */
.globl enter_program
enter_program:
    mov %rsi, %rsp
    mov %rdi, %rcx
    xor %eax, %eax
    xor %ebx, %ebx
    xor %edx, %edx
    xor %esi, %esi
    xor %edi, %edi
    xor %ebp, %ebp
    xor %r8d, %r8d
    xor %r9d, %r9d
    xor %r10d, %r10d
    xor %r11d, %r11d
    xor %r12d, %r12d
    xor %r13d, %r13d
    xor %r14d, %r14d
    xor %r15d, %r15d
    jmp *%rcx
