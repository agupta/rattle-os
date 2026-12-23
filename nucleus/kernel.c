/* Nucleus: the unverified trusted base. It boots, loads one static
 * x86-64 ELF (the format Rattle emits) and answers its system calls.
 * Keep it small: every line here is outside the proofs. */
typedef unsigned char u8;
typedef unsigned short u16;
typedef unsigned int u32;
typedef unsigned long u64;
typedef long i64;

static inline void outb(u16 p, u8 v) { __asm__ volatile("outb %0,%1" : : "a"(v), "Nd"(p)); }
static inline void outl(u16 p, u32 v) { __asm__ volatile("outl %0,%1" : : "a"(v), "Nd"(p)); }
static inline u8 inb(u16 p) { u8 v; __asm__ volatile("inb %1,%0" : "=a"(v) : "Nd"(p)); return v; }

#define COM1 0x3F8
static void serial_init(void) {
    outb(COM1 + 1, 0); outb(COM1 + 3, 0x80); outb(COM1, 1); outb(COM1 + 1, 0);
    outb(COM1 + 3, 3); outb(COM1 + 2, 0xC7); outb(COM1 + 4, 3);
}
static void putc(char c) { while (!(inb(COM1 + 5) & 0x20)) {} outb(COM1, (u8)c); }
static void puts(const char *s) { while (*s) putc(*s++); }
static void putn(u64 n) {
    char b[21]; int i = 20; b[i] = 0;
    do { b[--i] = '0' + n % 10; n /= 10; } while (n);
    puts(b + i);
}
static void puthex(u64 n) {
    puts("0x");
    for (int i = 60; i >= 0; i -= 4) putc("0123456789abcdef"[(n >> i) & 15]);
}

static void halt(u32 code) {
    outl(0xF4, code);                 /* QEMU isa-debug-exit */
    for (;;) __asm__ volatile("hlt");
}

struct ehdr { u8 ident[16]; u16 type, machine; u32 version; u64 entry, phoff, shoff;
              u32 flags; u16 ehsize, phentsize, phnum, shentsize, shnum, shstrndx; };
struct phdr { u32 type, flags; u64 offset, vaddr, paddr, filesz, memsz, align; };

extern u8 init_elf[], init_elf_end[];
extern void enter_program(u64 entry, u64 sp) __attribute__((noreturn));

static u8 program_stack[1 << 20] __attribute__((aligned(16)));

#define ENOSYS 38
#define EBADF 9

i64 syscall_handler(u64 *f) {
    u64 nr = f[0], a1 = f[1], a2 = f[2], a3 = f[3];
    switch (nr) {
    case 1:                           /* write */
        if (a1 != 1 && a1 != 2) return -EBADF;
        for (u64 i = 0; i < a3; i++) putc(((const char *)a2)[i]);
        return (i64)a3;
    case 60:                          /* exit */
    case 231:                         /* exit_group */
        puts("[nucleus] program exited with status "); putn(a1); puts("\n");
        halt((u32)a1);
    }
    puts("[nucleus] unimplemented syscall "); putn(nr); puts("\n");
    return -ENOSYS;
}

void kmain(void) {
    serial_init();
    puts("[nucleus] long mode, ring 0, single address space\n");

    struct ehdr *e = (struct ehdr *)init_elf;
    if (e->ident[0] != 0x7F || e->ident[1] != 'E' || e->ident[4] != 2 || e->machine != 62) {
        puts("[nucleus] init is not an x86-64 ELF\n");
        halt(0x7F);
    }
    struct phdr *p = (struct phdr *)(init_elf + e->phoff);
    for (int i = 0; i < e->phnum; i++) {
        if (p[i].type != 1) continue; /* PT_LOAD */
        u8 *dst = (u8 *)p[i].vaddr, *src = init_elf + p[i].offset;
        for (u64 j = 0; j < p[i].filesz; j++) dst[j] = src[j];
        for (u64 j = p[i].filesz; j < p[i].memsz; j++) dst[j] = 0;
    }

    /* initial stack as Linux lays it out: argc, argv[], NULL, envp NULL, auxv */
    u64 *sp = (u64 *)(program_stack + sizeof program_stack);
    *--sp = 0; *--sp = 0;             /* AT_NULL */
    *--sp = 4096; *--sp = 6;          /* AT_PAGESZ */
    *--sp = 0;                        /* envp end */
    *--sp = 0;                        /* argv end */
    *--sp = 0;                        /* argc */

    puts("[nucleus] entering init at "); puthex(e->entry); puts("\n");
    enter_program(e->entry, (u64)sp);
}
