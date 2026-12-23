#!/bin/sh
# Every test of `make test`. Exit statuses: 132 SIGILL, 133 SIGTRAP, 139 SIGSEGV.
# SMP=n runs on n CPUs (default 1).
r=0
t() { sh tests/run.sh "$@" || r=1; }
t hello 0 'hello from build/hello.elf' build/hello.elf
t startup 0 'startup ok;unimplemented syscall 999;unimplemented syscall 158' build/startup.elf
t memory 0 'memory ok' build/memory.elf
t threads 0 'counter 18000, lock waits that slept;threads ok' build/threads.elf
t preempt 0 'preempt: 60 turns' build/preempt.elf
t fault_ud 132 'about to abort;vector 6 (#UD);killed' build/fault_ud.elf
t fault_null 139 'vector 14 (#PF) error 0x0000000000000000;cr2 0x0000000000000000' build/fault_null.elf
t fault_int3 133 'vector 3 (#BP)' build/fault_int3.elf
t fault_threads 139 'spinners running, now faulting;vector 14 (#PF)' build/fault_threads.elf
t multi 0 'hello from;memory ok;threads ok;preempt: 60 turns' \
    build/hello.elf build/memory.elf build/threads.elf build/preempt.elf
t multi_fault 139 'threads ok;(build/threads.elf) exited with status 0;(build/hello.elf) exited with status 0' \
    build/fault_null.elf build/threads.elf build/hello.elf
# demand-zero paging, all at -m 256M
t bigbss 0 'bigbss ok' build/bigbss.elf
t mmap2g 0 'mmap2g ok' build/mmap2g.elf
t oom 137 'touching 1 GiB;out of memory: process 2 (build/oom.elf) killed;survivor ok;(build/survivor.elf) exited with status 0' \
    build/survivor.elf build/oom.elf
SMP=4 t smp4_shoot 0 'CPU 1 up;dropping now;shoot ok' build/shoot.elf
SMP=4 t smp4_shoot_unmap 139 'CPU 1 up;unmapping now;vector 14 (#PF)' build/shoot_unmap.elf
# the same on several CPUs
SMP=2 t smp2_threads 0 'CPU 1 up;counter 18000, lock waits that slept;threads ok' build/threads.elf
SMP=4 t smp4_multi 0 'CPU 3 up;hello from;memory ok;threads ok;preempt: 60 turns' \
    build/hello.elf build/memory.elf build/threads.elf build/preempt.elf
SMP=4 t smp4_fault_threads 139 'CPU 1 up;spinners running;stopping;(build/memory.elf) exited with status 0;(build/threads.elf) exited with status 0' \
    build/fault_threads.elf build/memory.elf build/threads.elf
SMP=4 t smp4_faults '13[239]' 'CPU 1 up;vector 6 (#UD);vector 3 (#BP);(build/startup.elf) exited with status 0' \
    build/fault_ud.elf build/fault_int3.elf build/fault_null.elf build/startup.elf
[ $r = 0 ] && echo "all tests passed" || echo "some tests FAILED"
exit $r
