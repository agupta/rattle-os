/* Nucleus: the unverified trusted base. It boots, loads static-PIE x86-64
 * ELF programs (the format Rattle emits) from multiboot modules, runs
 * their threads preemptively on all cores and answers the Linux system
 * calls that Rattle's runtime makes (docs/RUNTIME_ABI.md).
 * Keep it small: every line here is outside the proofs. */
typedef unsigned char u8;
typedef unsigned short u16;
typedef unsigned int u32;
typedef unsigned long u64;
typedef long i64;

static inline void outb(u16 p, u8 v) { __asm__ volatile("outb %0,%1" : : "a"(v), "Nd"(p)); }
static inline void outl(u16 p, u32 v) { __asm__ volatile("outl %0,%1" : : "a"(v), "Nd"(p)); }
static inline u8 inb(u16 p) { u8 v; __asm__ volatile("inb %1,%0" : "=a"(v) : "Nd"(p)); return v; }
static inline void cpuid(u32 leaf, u32 sub, u32 r[4]) {
    __asm__ volatile("cpuid" : "=a"(r[0]), "=b"(r[1]), "=c"(r[2]), "=d"(r[3]) : "a"(leaf), "c"(sub));
}

/* gcc may emit calls to these for struct copies */
void *memcpy(void *d, const void *s, u64 n) {
    void *r = d;
    __asm__ volatile("rep movsb" : "+D"(d), "+S"(s), "+c"(n) : : "memory");
    return r;
}
void *memset(void *d, int c, u64 n) {
    void *r = d;
    __asm__ volatile("rep stosb" : "+D"(d), "+c"(n) : "a"(c) : "memory");
    return r;
}

/* ---- serial console ---- */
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

static void halt(u64 status) {
    puts("[nucleus] halt: status "); putn(status); puts("\n");
    outl(0xF4, (u32)status);          /* QEMU isa-debug-exit: exits (status << 1) | 1 */
    for (;;) __asm__ volatile("cli; hlt");
}
static void die(const char *why) { puts("[nucleus] fatal: "); puts(why); puts("\n"); halt(255); }

/* ---- tasks ---- */
struct frame { u64 r15, r14, r13, r12, r11, r10, r9, r8, rbp, rdi, rsi, rdx, rcx, rbx, rax,
               vec, err, rip, cs, rflags, rsp, ss; };
/* DYING: its process has ended but it is still running on another CPU */
enum { FREE, READY, RUNNING, BLOCKED, DYING };
struct task { struct frame f; int state, proc; u64 tid, wait_addr, deadline; };
#define NTASK 64
#define NPROC 16
#define NCPU 16
static struct task tasks[NTASK];      /* tasks[c] for c < NCPU is CPU c's idle task */
static u8 xstate[NTASK][4096] __attribute__((aligned(64)));
static struct { int live, threads; const char *name; } procs[NPROC + 1];
static int live_procs;
static u64 next_tid = 1, exit_status, xsave_bytes;

/* Per CPU, found through GS: boot.S reads the first two words. */
static struct cpu { u64 scratch, stack; int id, task, up, apic; volatile u64 seen; } cpus[NCPU];
static inline int this_cpu(void) { int c; __asm__ volatile("mov %%gs:16, %0" : "=r"(c)); return c; }
#define cur (cpus[this_cpu()].task)  /* the task this CPU runs */
u8 kstacks[NCPU][16384] __attribute__((aligned(16)));
static u8 exstacks[NCPU][4096] __attribute__((aligned(16)));
static u8 dfstacks[NCPU][4096] __attribute__((aligned(16)));
volatile int ncpu = 1;

#define LAPIC(r) (*(volatile u32 *)(0xFEE00000UL + (r)))
#define TIMER_VECTOR 40
#define SHOOT_VECTOR 41               /* flush your TLB */
#define WAKE_VECTOR 42                /* an idle CPU has work */

/* TLB shootdown: whoever changes the shared page tables bumps tlb_gen and
 * waits until every running CPU has flushed and recorded that generation. */
static volatile u64 tlb_gen;
static void flush(void) {
    u64 g = tlb_gen, c3;
    __asm__ volatile("mov %%cr3, %0; mov %0, %%cr3" : "=r"(c3) : : "memory");
    cpus[this_cpu()].seen = g;
}

/* One lock for the whole nucleus, held from entry to IRETQ. A CPU waiting
 * for it has interrupts off, so it answers shootdowns here. */
static volatile int big;
static void lock(void) {
    while (__atomic_exchange_n(&big, 1, __ATOMIC_ACQUIRE)) {
        if (cpus[this_cpu()].seen != tlb_gen) flush();
        __asm__ volatile("pause");
    }
}
static void unlock(void) { __atomic_store_n(&big, 0, __ATOMIC_RELEASE); }

static void xsave(int t) { __asm__ volatile("xsave64 %0" : "+m"(xstate[t]) : "a"(~0u), "d"(~0u)); }
static void xrstor(int t) { __asm__ volatile("xrstor64 %0" : : "m"(xstate[t]), "a"(~0u), "d"(~0u)); }

/* ---- time: PIT at ~1 kHz; clock resolution is one tick ---- */
#define TICK_NS 999847UL              /* 1193 / 1193182 Hz */
#define QUANTUM 10                    /* ticks per time slice */
static volatile u64 ticks;
static u64 boot_unix;
static u64 now_ns(void) { return ticks * TICK_NS; }

static u8 cmos(u8 r) { outb(0x70, r); return inb(0x71); }
static void rtc_init(void) {
    while (cmos(0x0A) & 0x80) {}      /* wait out an update */
    u64 v[6]; u8 regs[6] = {0, 2, 4, 7, 8, 9}, bcd = !(cmos(0x0B) & 4);
    for (int i = 0; i < 6; i++) { v[i] = cmos(regs[i]); if (bcd) v[i] = (v[i] >> 4) * 10 + (v[i] & 15); }
    u64 y = 2000 + v[5], m = v[4], d = v[3];  /* days from civil (Howard Hinnant) */
    y -= m <= 2;
    u64 era = y / 400, yoe = y - era * 400, doy = (153 * (m + (m > 2 ? -3 : 9)) + 2) / 5 + d - 1;
    u64 days = era * 146097 + yoe * 365 + yoe / 4 - yoe / 100 + doy - 719468;
    boot_unix = days * 86400 + v[2] * 3600 + v[1] * 60 + v[0];
}

/* ---- memory ----
 * Frames: one byte each, identity-mapped below 4 GiB with the nucleus, its
 * page tables and the LAPIC. Programs share one virtual range above that,
 * [VBASE, VTOP), made of reservations whose pages get a zeroed frame when
 * first touched (docs/MEMORY.md). */
#define MAXPAGES (1UL << 20)          /* boot.S identity-maps 4 GiB */
#define VBASE (1UL << 40)
#define VTOP (127UL << 40)
#define NRES 4096
static u8 used[MAXPAGES];             /* 1: in use, or not RAM */
static u64 npages, nfree, cursor;
static struct res { u64 start, end; int proc; } res[NRES];  /* sorted, disjoint */
static int nres;
extern u64 pml4[];

static u64 frame(void) {              /* a zeroed frame, or 0 */
    for (u64 k = 0; nfree && k < npages; k++, cursor = (cursor + 1) % npages)
        if (!used[cursor]) {
            used[cursor] = 1;
            nfree--;
            return (u64)memset((void *)(cursor << 12), 0, 4096);
        }
    return 0;
}

static struct res *find(u64 a) {      /* the reservation holding a, or 0 */
    int lo = 0, hi = nres;
    while (lo < hi) { int m = (lo + hi) / 2; if (res[m].end <= a) lo = m + 1; else hi = m; }
    return lo < nres && res[lo].start <= a ? &res[lo] : 0;
}
static int insert(int i, u64 start, u64 end, int p) {
    if (nres == NRES) return 0;
    for (int j = nres++; j > i; j--) res[j] = res[j - 1];
    res[i] = (struct res){ start, end, p };
    return 1;
}
/* Reserve len bytes aligned to `align` (a power of two), as low as possible,
 * or as high as possible for stacks. 0 if there is no room. */
static u64 reserve(u64 len, u64 align, int top, int p) {
    len = (len + 4095) & ~4095UL;
    if (!len || len > VTOP - VBASE) return 0;
    for (int k = 0; k <= nres; k++) {
        int i = top ? nres - k : k;   /* try the gap below res[i] */
        u64 lo = i ? res[i - 1].end : VBASE, hi = i < nres ? res[i].start : VTOP;
        u64 at = top ? (hi - len) & -align : (lo + align - 1) & -align;
        if (hi - lo >= len && at >= lo && at + len <= hi) return insert(i, at, at + len, p) ? at : 0;
    }
    return 0;
}

/* The page-table entry for va, making tables on the way if `make`; 0 if
 * there is none (then `gap` is the span the missing table covers) or
 * memory ran out. */
static u64 gap;
static u64 *walk(u64 va, int make) {
    u64 *t = pml4;
    for (int sh = 39; sh > 12; sh -= 9) {
        u64 *e = &t[(va >> sh) & 511];
        if (!(*e & 1)) {
            gap = 1UL << sh;
            if (!make || !(*e = frame())) return 0;
            *e |= 3;
        }
        t = (u64 *)(*e & ~0xFFFUL);
    }
    return &t[(va >> 12) & 511];
}

static void shootdown(void) {
    int me = this_cpu(), others = 0;
    tlb_gen++;
    flush();
    for (int c = 0; c < NCPU; c++) others |= c != me && cpus[c].up;
    if (!others) return;
    LAPIC(0x310) = 0;
    LAPIC(0x300) = 0xC4000 | SHOOT_VECTOR;    /* to all but me */
    while (LAPIC(0x300) & 0x1000) {}
    for (int c = 0; c < NCPU; c++)
        while (c != me && cpus[c].up && cpus[c].seen != tlb_gen) __asm__ volatile("pause");
}

/* Free the frames mapped in [a, b); 1 if there were any. */
static int drop(u64 a, u64 b) {
    int any = 0;
    while (a < b) {
        u64 *e = walk(a, 0);
        if (!e) { a = (a | (gap - 1)) + 1; continue; }
        if (*e & 1) { used[*e >> 12] = 0; nfree++; *e = 0; any = 1; }
        a += 4096;
    }
    return any;
}

/* Free process p's frames in [a, b), and its reservations there if `remove`. */
static void cut(u64 a, u64 b, int p, int remove) {
    int any = 0;
    for (int i = 0; i < nres; i++) {
        struct res *r = &res[i];
        if (r->proc != p || r->end <= a || r->start >= b) continue;
        u64 s = a > r->start ? a : r->start, e = b < r->end ? b : r->end;
        any |= drop(s, e);
        if (!remove) continue;
        if (s > r->start && e < r->end) { if (insert(i + 1, e, r->end, p)) { res[i].end = s; i++; } }
        else if (s > r->start) r->end = s;
        else if (e < r->end) r->start = e;
        else { for (int j = i + 1; j < nres; j++) res[j - 1] = res[j]; nres--; i--; }
    }
    if (any) shootdown();
}

/* Give each page of [a, a + n) a frame, for process p: 0, or -EFAULT if a
 * page is in none of p's reservations, or -ENOMEM. */
static i64 back(u64 a, u64 n, int p) {
    if (!n) return 0;
    if (a + n < a) return -14;
    for (u64 v = a & ~4095UL; v < a + n; v += 4096) {
        struct res *r = find(v);
        if (!r || r->proc != p) return -14;
        u64 *e = walk(v, 1);
        if (!e || (!(*e & 1) && !(*e = frame()))) return -12;
        *e |= 3;
    }
    return 0;
}

extern u8 _end[];
static void mem_init(u32 *mbi) {
    if (!(mbi[0] & (1 << 6))) die("no multiboot memory map");
    u64 reserved = (u64)_end;
    for (u32 i = 0; i < ((mbi[0] & 8) ? mbi[5] : 0); i++) {
        u32 *m = (u32 *)(u64)mbi[6] + 4 * i;
        if (m[1] > reserved) reserved = m[1];
    }
    memset(used, 1, MAXPAGES);
    for (u8 *e = (u8 *)(u64)mbi[12]; e < (u8 *)(u64)(mbi[12] + mbi[11]); e += *(u32 *)e + 4) {
        u64 base = *(u64 *)(e + 4), len = *(u64 *)(e + 12);
        if (*(u32 *)(e + 20) != 1) continue;
        for (u64 p = (base + 4095) >> 12; p < (base + len) >> 12 && p < MAXPAGES; p++) {
            used[p] = 0;
            if (p + 1 > npages) npages = p + 1;
        }
    }
    memset(used, 1, (reserved + 4095) >> 12);
    for (u64 p = 0; p < npages; p++) nfree += !used[p];
    puts("[nucleus] memory: "); putn(nfree >> 8); puts(" MiB free of ");
    putn(npages >> 8); puts(" MiB\n");
}

/* ---- processes ---- */
#define STACK_LIMIT (8UL << 20)       /* what getrlimit(RLIMIT_STACK) reports */
#define STACK_BYTES (STACK_LIMIT + (64UL << 10))

static int new_task(int proc) {
    for (int t = NCPU; t < NTASK; t++)
        if (tasks[t].state == FREE) {
            tasks[t] = (struct task){ .state = READY, .proc = proc, .tid = next_tid++ };
            procs[proc].threads++;
            return t;
        }
    return 0;
}

struct ehdr { u8 ident[16]; u16 type, machine; u32 version; u64 entry, phoff, shoff;
              u32 flags; u16 ehsize, phentsize, phnum, shentsize, shnum, shstrndx; };
struct phdr { u32 type, flags; u64 offset, vaddr, paddr, filesz, memsz, align; };

static void load(const u8 *img, const char *name) {
    const struct ehdr *e = (const struct ehdr *)img;
    puts("[nucleus] loading "); puts(name);
    if (*(u32 *)e->ident != 0x464C457F || e->ident[4] != 2 || e->machine != 62 || e->type != 3)
        { puts(": not an x86-64 static PIE, skipped\n"); return; }
    int pid = 1;
    while (pid <= NPROC && procs[pid].live) pid++;
    if (pid > NPROC) { puts(": too many processes\n"); return; }
    const struct phdr *ph = (const struct phdr *)(img + e->phoff);
    u64 span = 0, align = 4096;
    for (int i = 0; i < e->phnum; i++) {
        if (ph[i].type != 1) continue;   /* PT_LOAD */
        if (ph[i].vaddr + ph[i].memsz > span) span = ph[i].vaddr + ph[i].memsz;
        if (ph[i].align > align) align = ph[i].align;
    }
    /* Only the file's bytes and the start-up stack get frames now. */
    u64 len = 0;
    while (name[len]) len++;
    u64 base = reserve(span, align, 0, pid), stack = reserve(STACK_BYTES, 4096, 1, pid);
    char *s = (char *)(stack + STACK_BYTES - 8 - 2 * (len + 1));
    u64 low = ((u64)s & ~15UL) - 64;
    int ok = base && stack && !back(low, stack + STACK_BYTES - low, pid);
    for (int i = 0; i < e->phnum; i++)
        ok = ok && (ph[i].type != 1 || !back(base + ph[i].vaddr, ph[i].filesz, pid));
    int t = ok ? new_task(pid) : 0;
    if (!t) { cut(VBASE, VTOP, pid, 1); procs[pid].threads = 0; puts(": out of memory\n"); return; }
    for (int i = 0; i < e->phnum; i++)
        if (ph[i].type == 1) memcpy((void *)(base + ph[i].vaddr), img + ph[i].offset, ph[i].filesz);

    /* The stack as Linux lays it out. Rattle's start code finds the top
     * of the stack from the end of the path, which follows the last
     * argument string when there are no environment variables. */
    memcpy(s, name, len + 1);                   /* argv[0] */
    memcpy(s + len + 1, name, len + 1);         /* the path */
    u64 *sp = (u64 *)((u64)s & ~15UL);
    *--sp = 0; *--sp = 0;                       /* AT_NULL */
    *--sp = 4096; *--sp = 6;                    /* AT_PAGESZ */
    *--sp = 0;                                  /* end of envp */
    *--sp = 0; *--sp = (u64)s;                  /* argv */
    *--sp = 1;                                  /* argc */

    procs[pid].live = 1; procs[pid].name = name; live_procs++;
    tasks[t].f = (struct frame){ .rip = base + e->entry, .cs = 8, .rflags = 0x202,
                                 .rsp = (u64)sp, .ss = 0x10 };
    memset(xstate[t], 0, 4096);
    *(u32 *)(xstate[t] + 24) = 0x1F80;          /* MXCSR */
    puts(" as process "); putn(pid); puts(" at "); puthex(base); puts("\n");
}

/* A process's pages go back once none of its tasks runs on any CPU. */
static void reap(int pid) {
    for (int t = NCPU; t < NTASK; t++)
        if (tasks[t].proc == pid && tasks[t].state == DYING) return;
    cut(VBASE, VTOP, pid, 1);
}

static void end_process(int pid, u64 status) {
    int elsewhere = 0;
    for (int t = NCPU; t < NTASK; t++)
        if (tasks[t].proc == pid && tasks[t].state != FREE) {
            elsewhere += tasks[t].state == RUNNING && t != cur;
            tasks[t].state = tasks[t].state == RUNNING && t != cur ? DYING : FREE;
        }
    reap(pid);
    puts("[nucleus] process "); putn(pid); puts(" ("); puts(procs[pid].name);
    puts(") exited with status "); putn(status);
    if (elsewhere) { puts(", stopping "); putn(elsewhere); puts(" thread(s) on other CPUs"); }
    puts("\n");
    procs[pid].live = procs[pid].threads = 0;
    if (status && !exit_status) exit_status = status;
    if (!--live_procs) halt(exit_status);
}

/* Save the running task (unless it has ended) and resume the next ready
 * one round-robin, or keep it, or run this CPU's idle task. `f` is the
 * frame that IRETQ will pop, so resuming a task is copying its frame there. */
static void schedule(struct frame *f) {
    int c = cur, next = this_cpu();
    for (int k = 1; k <= NTASK; k++) {
        int t = (c + k) % NTASK;
        if (t >= NCPU && tasks[t].state == READY) { next = t; break; }
    }
    if (next < NCPU && tasks[c].state == RUNNING) return;
    if (tasks[c].state != FREE) {
        tasks[c].f = *f;
        xsave(c);
        if (tasks[c].state == RUNNING) tasks[c].state = READY;
    }
    cur = next;
    tasks[next].state = RUNNING;
    *f = tasks[next].f;
    xrstor(next);
}

/* Called on entry with the lock held: a task whose process ended while it
 * ran here goes no further. */
static int dying(struct frame *f) {
    if (tasks[cur].state != DYING) return 0;
    tasks[cur].state = FREE;
    reap(tasks[cur].proc);
    schedule(f);
    return 1;
}

void begin(struct frame *f) {
    lock();
    flush();                          /* from now on this CPU takes part in shootdowns */
    cpus[this_cpu()].up = 1;
    cur = this_cpu();
    tasks[cur].state = RUNNING;
    *f = tasks[cur].f;
    xrstor(cur);
    schedule(f);
    unlock();
}

/* ---- faults and interrupts ---- */
static const char *exc_names = "DEDBNIBPOFBRUDNMDFCOTSNPSSGPPF15MFACMCXFVECP";
static const char *reg_names = "r15r14r13r12r11r10r9 r8 rbprdirsirdxrcxrbxrax";

static void fault(struct frame *f) {
    u64 cr2, *r = (u64 *)f;
    __asm__ volatile("mov %%cr2, %0" : "=r"(cr2));
    puts("\n[nucleus] fault on CPU "); putn(this_cpu()); puts(": vector "); putn(f->vec);
    if (f->vec < 22) { puts(" (#"); putc(exc_names[2 * f->vec]); putc(exc_names[2 * f->vec + 1]); putc(')'); }
    puts(" error "); puthex(f->err); puts(" rip "); puthex(f->rip);
    puts(" cr2 "); puthex(cr2); puts(" rsp "); puthex(f->rsp); puts(" rflags "); puthex(f->rflags);
    for (int i = 0; i < 15; i++) {
        puts(i % 4 ? "  " : "\n[nucleus]   ");
        for (int j = 0; j < 3; j++) putc(reg_names[3 * i + j]);
        putc(' '); puthex(r[i]);
    }
    puts("\n");
    if (cur < NCPU || (f->rip >= 0x100000 && f->rip < (u64)_end)) die("fault in the nucleus");
    puts("[nucleus] task "); putn(tasks[cur].tid); puts(" of process "); putn(tasks[cur].proc);
    puts(" killed\n");
    /* status as a shell reports death by signal: SIGTRAP, SIGILL, SIGFPE, SIGSEGV */
    u64 sig = f->vec == 3 ? 5 : f->vec == 6 ? 4 : (f->vec == 0 || f->vec == 16 || f->vec == 19) ? 8 : 11;
    end_process(tasks[cur].proc, 128 + sig);
    schedule(f);
}

static void oom(struct frame *f) {
    int p = tasks[cur].proc;
    puts("[nucleus] out of memory: process "); putn(p); puts(" ("); puts(procs[p].name);
    puts(") killed\n");
    end_process(p, 137);              /* as SIGKILL */
    schedule(f);
}

/* Wake idle CPUs if some task is ready. */
static void kick(void) {
    int ready = 0;
    for (int t = NCPU; t < NTASK; t++) ready |= tasks[t].state == READY;
    for (int c = 0; ready && c < NCPU; c++)
        if (c != this_cpu() && cpus[c].up && cpus[c].task < NCPU) {
            LAPIC(0x310) = (u32)cpus[c].apic << 24;
            LAPIC(0x300) = 0x4000 | WAKE_VECTOR;
            while (LAPIC(0x300) & 0x1000) {}
        }
}

void trap(struct frame *f) {
    /* The nucleus backs program buffers before it uses them, so a fault in
     * the nucleus is a bug; it may hold the lock, so report it without. */
    if (f->vec < 32 && (f->rip >= 0x100000 && f->rip < (u64)_end)) fault(f);
    if (f->vec == SHOOT_VECTOR) { flush(); LAPIC(0xB0) = 0; return; }
    lock();
    if (dying(f)) { unlock(); return; }
    if (f->vec == 14 && !(f->err & 1) && cur >= NCPU) {  /* first touch of a reserved page? */
        u64 cr2;
        __asm__ volatile("mov %%cr2, %0" : "=r"(cr2));
        i64 r = back(cr2, 1, tasks[cur].proc);
        if (r == -12) oom(f);
        if (r != -14) { unlock(); return; }
    }
    if (f->vec < 32) fault(f);
    else if (f->vec == 32) {          /* PIT, boot CPU only: the clock and timeouts */
        ticks++;
        outb(0x20, 0x20);
        for (int t = NCPU; t < NTASK; t++)
            if (tasks[t].state == BLOCKED && tasks[t].deadline && tasks[t].deadline <= now_ns())
                tasks[t].state = READY;   /* f.rax was set to the timeout result when it blocked */
        kick();
        if (cur < NCPU || ticks % QUANTUM == 0) schedule(f);
    } else if (f->vec == TIMER_VECTOR || f->vec == WAKE_VECTOR) {
        LAPIC(0xB0) = 0;              /* a time slice ended on another CPU, or it was woken */
        if (f->vec == TIMER_VECTOR || cur < NCPU) schedule(f);
    }                                 /* anything else is spurious */
    unlock();
}

/* ---- system calls ---- */
#define EBADF 9
#define EAGAIN 11
#define ENOMEM 12
#define EFAULT 14
#define EINVAL 22
#define ESPIPE 29
#define ENOSYS 38
#define ETIMEDOUT 110
#define NORET (1L << 62)               /* the frame already holds what to resume */

static i64 write_out(u64 fd, const char *p, u64 n) {
    if (fd != 1 && fd != 2) return -EBADF;
    for (u64 i = 0; i < n; i++) putc(p[i]);
    return (i64)n;
}

/* Block the running task until a wake, or until `ns` from now if ns is
 * not 0. `timeout_result` is what it then returns. */
static i64 block(struct frame *f, u64 addr, u64 ns, i64 timeout_result) {
    tasks[cur].state = BLOCKED;
    tasks[cur].wait_addr = addr;
    tasks[cur].deadline = ns ? now_ns() + ns : 0;
    f->rax = timeout_result;
    schedule(f);
    return NORET;
}
static u64 timespec_ns(const u64 *ts) { return ts[0] * 1000000000UL + ts[1]; }

/* Every buffer a call uses is backed first, so the nucleus never faults on
 * program memory: a bad pointer is -EFAULT and running out of memory ends
 * the process. */
#define TOUCH(a, n) do { i64 e_ = back((u64)(a), (u64)(n), p); \
    if (e_ == -ENOMEM) { oom(f); return NORET; } if (e_) return e_; } while (0)

static i64 sys(struct frame *f) {
    u64 nr = f->rax, a1 = f->rdi, a2 = f->rsi, a3 = f->rdx, a4 = f->r10;
    int p = tasks[cur].proc;
    switch (nr) {
    case 1:                           /* write */
        TOUCH(a2, a3);
        return write_out(a1, (const char *)a2, a3);
    case 20:                          /* writev */
    case 328: {                       /* pwritev2: only at the cursor (offset -1) */
        if (nr == 328 && a4 != ~0UL) return -ESPIPE;
        i64 n = 0;
        TOUCH(a2, 16 * a3);
        for (u64 i = 0; i < a3; i++) {
            const u64 *iov = (const u64 *)a2 + 2 * i;
            TOUCH(iov[0], iov[1]);
            i64 r = write_out(a1, (const char *)iov[0], iov[1]);
            if (r < 0) return r;
            n += r;
        }
        return n;
    }
    case 9: {                         /* mmap: private anonymous only, reserved not backed */
        if ((f->r10 & 0x33) != 0x22 || !a2) return -EINVAL;
        /* Like Linux 6.7+, a multiple of 2 MiB starts on a 2 MiB boundary.
         * Stacks come from the top: the runtime's mremap routine expects
         * other mappings below the stack, as on Linux. */
        u64 a = reserve(a2, a2 % (2UL << 20) ? 4096 : 2UL << 20, (f->r10 & 0x20000) != 0, p);
        return a ? (i64)a : -ENOMEM;
    }
    case 11:                          /* munmap */
        if ((a1 & 4095) || a1 + a2 < a1) return -EINVAL;
        cut(a1, (a1 + a2 + 4095) & ~4095UL, p, 1);
        return 0;
    case 25: {                        /* mremap: within one reservation, as Linux wants one mapping */
        u64 old = (a2 + 4095) & ~4095UL, new = (a3 + 4095) & ~4095UL;
        if ((a1 & 4095) || !new || (f->r10 & ~1UL)) return -EINVAL;
        struct res *r = find(a1);
        if (!r || r->proc != p || a1 + old > r->end) return -EFAULT;
        if (new <= old) { cut(a1 + new, a1 + old, p, 1); return (i64)a1; }
        if (r->end == a1 + old && (r + 1 == res + nres ? VTOP : r[1].start) >= a1 + new) {
            r->end = a1 + new;        /* grow in place: the new pages are untouched */
            return (i64)a1;
        }
        if (!(f->r10 & 1)) return -ENOMEM;
        u64 to = reserve(new, new % (2UL << 20) ? 4096 : 2UL << 20, 0, p);
        if (!to) return -ENOMEM;
        for (u64 v = a1; v < a1 + old; v += 4096) {   /* move the frames, not the bytes */
            u64 *e = walk(v, 0), *d;
            if (!e) { v = (v | (gap - 1)) - 4095; continue; }
            if (!(*e & 1)) continue;
            if (!(d = walk(to + (v - a1), 1))) { oom(f); return NORET; }
            *d = *e;
            *e = 0;
        }
        shootdown();
        cut(a1, a1 + old, p, 1);
        return (i64)to;
    }
    case 28:                          /* madvise: DONTNEED gives the frames back */
        if (a3 == 4) cut(a1, (a1 + a2 + 4095) & ~4095UL, p, 0);
        return 0;
    case 13:                          /* rt_sigaction: no signal is ever delivered */
        if (a3) { TOUCH(a3, 32); memset((void *)a3, 0, 32); }
        return 0;
    case 14:                          /* rt_sigprocmask */
        if (f->r10 != 8) return -EINVAL;
        if (a2) TOUCH(a2, 8);         /* the start code probes the stack so */
        if (a2 && a1 > 2) return -EINVAL;
        if (a3) { TOUCH(a3, 8); *(u64 *)a3 = 0; }
        return 0;
    case 97:                          /* getrlimit */
        TOUCH(a2, 16);
        ((u64 *)a2)[0] = a1 == 3 ? STACK_LIMIT : ~0UL;
        ((u64 *)a2)[1] = ~0UL;
        return 0;
    case 99: {                        /* sysinfo, in bytes */
        u64 *s = (u64 *)a1;
        TOUCH(a1, 112);
        memset(s, 0, 112);
        s[0] = now_ns() / 1000000000UL;
        s[4] = npages << 12;          /* totalram */
        s[5] = nfree << 12;           /* freeram */
        *(u16 *)(s + 10) = (u16)live_procs;
        *(u32 *)(s + 13) = 1;         /* mem_unit */
        return 0;
    }
    case 24:                          /* sched_yield */
        f->rax = 0;
        schedule(f);
        return NORET;
    case 35:                          /* nanosleep */
        TOUCH(a1, 16);
        return block(f, 0, timespec_ns((const u64 *)a1) + 1, 0);
    case 202: {                       /* futex: WAIT and WAKE, private or not */
        u64 op = a2 & ~128UL;
        if (op == 0) {
            TOUCH(a1, 4);
            if (a4) TOUCH(a4, 16);
            if (*(volatile u32 *)a1 != (u32)a3) return -EAGAIN;
            return block(f, a1, a4 ? timespec_ns((const u64 *)a4) + 1 : 0, a4 ? -ETIMEDOUT : 0);
        }
        if (op != 1) break;
        i64 n = 0;
        for (int t = NCPU; t < NTASK && (u64)n < (u32)a3; t++)
            if (tasks[t].state == BLOCKED && tasks[t].wait_addr == a1 && tasks[t].proc == p) {
                tasks[t].state = READY;
                tasks[t].f.rax = 0;
                n++;
            }
        return n;
    }
    case 56: {                        /* clone: threads only, exactly as Rattle's runtime asks */
        if (a1 != 0x50F00) return -EINVAL;
        int t = new_task(p);
        if (!t) return -EAGAIN;
        tasks[t].f = *f;
        tasks[t].f.rax = 0;
        tasks[t].f.rsp = a2;
        xsave(t);                     /* the child starts with the parent's FPU/AVX state */
        return (i64)tasks[t].tid;
    }
    case 60:                          /* exit: this thread */
        tasks[cur].state = FREE;
        if (!--procs[p].threads) end_process(p, a1 & 255);
        schedule(f);
        return NORET;
    case 231:                         /* exit_group */
        end_process(p, a1 & 255);
        schedule(f);
        return NORET;
    case 228: {                       /* clock_gettime */
        u64 ns = now_ns(), *ts = (u64 *)a2;
        TOUCH(a2, 16);
        if (a1 == 0) ns += boot_unix * 1000000000UL;
        else if (a1 != 1 && a1 != 4 && a1 != 7) return -EINVAL;
        ts[0] = ns / 1000000000UL;
        ts[1] = ns % 1000000000UL;
        return 0;
    }
    case 318:                         /* getrandom */
        TOUCH(a1, a2);
        for (u64 i = 0; i < a2; i++) {
            u64 v; u8 ok;
            do __asm__ volatile("rdrand %0; setc %1" : "=r"(v), "=qm"(ok)); while (!ok);
            ((u8 *)a1)[i] = (u8)v;
        }
        return (i64)a2;
    case 39: return p;                /* getpid */
    case 186: return (i64)tasks[cur].tid;  /* gettid */
    }
    puts("[nucleus] unimplemented syscall "); putn(nr); puts("\n");
    return -ENOSYS;
}

void syscall_trap(struct frame *f) {
    lock();
    if (!dying(f)) {
        i64 r = sys(f);
        if (r != NORET) f->rax = (u64)r;
        kick();
    }
    unlock();
}

/* ---- start-up ---- */
extern u64 gdt[];
extern u8 isr_stubs[], kstack_top[], tramp_start[], tramp_end[];
extern void run(void) __attribute__((noreturn));
extern void idle(void), syscall_entry(void);
static u32 tss[NCPU][26] __attribute__((aligned(16)));
static u64 idt[96] __attribute__((aligned(16)));
static u8 idle_stacks[NCPU][256] __attribute__((aligned(16)));
static u64 xcr0, lapic_period;

static u64 rdmsr(u32 m) { u32 lo, hi; __asm__ volatile("rdmsr" : "=a"(lo), "=d"(hi) : "c"(m)); return lo | (u64)hi << 32; }
static void wrmsr(u32 m, u64 v) { __asm__ volatile("wrmsr" : : "c"(m), "a"((u32)v), "d"((u32)(v >> 32))); }

/* Busy-wait `us` microseconds (at most 54925) on PIT channel 2. */
static void pit_wait(u64 us) {
    u64 n = us * 1193182 / 1000000;
    outb(0x61, (inb(0x61) & ~2) | 1);     /* gate on, speaker off */
    outb(0x43, 0xB0);                     /* channel 2, mode 0 */
    outb(0x42, n & 0xFF);
    outb(0x42, n >> 8);
    while (!(inb(0x61) & 0x20)) {}
}

static void features(void) {
    u32 r[4], r7[4], x[4];
    cpuid(1, 0, r); cpuid(7, 0, r7); cpuid(0x80000001, 0, x);
    /* x86-64-v3: AVX, AVX2, BMI1, BMI2, F16C, FMA, LZCNT, MOVBE, XSAVE; plus RDRAND */
    if ((r[2] & 0x7C401000) != 0x7C401000 || (r7[1] & 0x128) != 0x128 || !(x[2] & 0x20))
        die("CPU lacks x86-64-v3 or RDRAND");
    cpuid(0xD, 0, r);
    xcr0 = r[0] & 0xE7;               /* x87 SSE AVX, and AVX-512 state if present */
    xsave_bytes = r[2];               /* for every feature XCR0 can enable */
    if (xsave_bytes > 4096) die("XSAVE area too large");
    puts("[nucleus] XCR0 "); puthex(xcr0); puts(", XSAVE area at most "); putn(xsave_bytes); puts(" bytes\n");
    for (u64 v = 0; v < 48; v++) {    /* IST1 interrupts, IST2 exceptions, IST3 NMI #DF #MC */
        u64 h = (u64)isr_stubs + 16 * v, ist = v >= 32 ? 1 : (v == 2 || v == 8 || v == 18) ? 3 : 2;
        idt[2 * v] = (h & 0xFFFF) | 0x08UL << 16 | ist << 32 | 0x8EUL << 40 | (h >> 16) << 48;
        idt[2 * v + 1] = h >> 32;
    }
}

static void cpu_init(int c) {
    struct cpu *me = &cpus[c];
    me->id = c;
    me->stack = c ? (u64)kstacks[c] + sizeof kstacks[c] : (u64)kstack_top;
    wrmsr(0xC0000101, (u64)me);       /* GS base */
    __asm__ volatile("xsetbv" : : "c"(0), "a"((u32)xcr0), "d"(0));
    wrmsr(0xC0000080, rdmsr(0xC0000080) | 1);  /* EFER.SCE */
    wrmsr(0xC0000081, 0x00100008UL << 32);    /* STAR */
    wrmsr(0xC0000082, (u64)syscall_entry);   /* LSTAR: SYSCALL stays in ring 0 */
    wrmsr(0xC0000084, 0x47700);              /* FMASK: clear IF, DF, TF, AC */
    u64 t = (u64)tss[c], e[3] = { me->stack, (u64)exstacks[c] + 4096, (u64)dfstacks[c] + 4096 };
    memcpy(&tss[c][9], e, sizeof e);  /* IST1..3 */
    gdt[4 + 2 * c] = 103 | (t & 0xFFFFFF) << 16 | 0x89UL << 40 | ((t >> 24) & 0xFF) << 56;
    gdt[5 + 2 * c] = t >> 32;
    __asm__ volatile("ltr %w0" : : "r"(0x20 + 16 * c));
    struct { u16 limit; u64 base; } __attribute__((packed)) idtr = { sizeof idt - 1, (u64)idt };
    __asm__ volatile("lidt %0" : : "m"(idtr));
    LAPIC(0xF0) = 0x100 | 47;         /* enable, spurious vector 47 */
    me->apic = LAPIC(0x20) >> 24;
    tasks[c] = (struct task){ .state = READY, .f = { .rip = (u64)idle, .cs = 8, .rflags = 0x202,
                              .rsp = (u64)idle_stacks[c] + sizeof idle_stacks[c], .ss = 0x10 } };
    *(u32 *)(xstate[c] + 24) = 0x1F80;
}

/* Other CPUs arrive here from boot.S with a CPU number below NCPU. */
void ap_main(int c) {
    cpu_init(c);
    LAPIC(0x3E0) = 3;                 /* timer: divide by 16, periodic, one time slice */
    LAPIC(0x320) = 0x20000 | TIMER_VECTOR;
    LAPIC(0x380) = (u32)lapic_period;
    lock();
    puts("[nucleus] CPU "); putn(c); puts(" up\n");
    unlock();
    run();
}

static void start_cpus(void) {
    LAPIC(0x3E0) = 3;                 /* count the LAPIC timer over 10 ms, masked */
    LAPIC(0x320) = 1 << 16;
    LAPIC(0x380) = 0xFFFFFFFF;
    pit_wait(10000);
    lapic_period = 0xFFFFFFFFUL - LAPIC(0x390);
    memcpy((void *)0x7000, tramp_start, tramp_end - tramp_start);
    u32 icr[3] = { 0xC4500, 0xC4607, 0xC4607 };  /* INIT, SIPI, SIPI to all but me */
    for (int i = 0; i < 3; i++) {
        LAPIC(0x310) = 0;
        LAPIC(0x300) = icr[i];
        while (LAPIC(0x300) & 0x1000) {}
        pit_wait(i ? 200 : 10000);
    }
    pit_wait(50000);
}

void kmain(u32 *mbi) {
    serial_init();
    puts("[nucleus] long mode, ring 0, single address space\n");
    features();
    cpu_init(0);
    mem_init(mbi);
    rtc_init();
    for (u32 i = 0; i < ((mbi[0] & 8) ? mbi[5] : 0); i++) {
        u32 *m = (u32 *)(u64)mbi[6] + 4 * i;
        load((const u8 *)(u64)m[0], m[2] ? (const char *)(u64)m[2] : "program");
    }
    if (!live_procs) die("no program to run");
    u8 pic[] = {0x11, 0x20, 4, 1, 0xFE};  /* remap the master PIC to 32; only IRQ 0 */
    for (int i = 0; i < 5; i++) outb(i ? 0x21 : 0x20, pic[i]);
    outb(0xA1, 0xFF);
    outb(0x43, 0x34);                 /* PIT channel 0, rate generator, ~1 kHz */
    outb(0x40, 1193 & 0xFF);
    outb(0x40, 1193 >> 8);
    start_cpus();
    run();
}
