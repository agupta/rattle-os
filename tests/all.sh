#!/bin/sh
# Every test of `make test`. Exit statuses: 132 SIGILL, 133 SIGTRAP, 139 SIGSEGV.
r=0
t() { sh tests/run.sh "$@" || r=1; }
t hello 0 'hello from build/hello.elf' build/hello.elf
t startup 0 'startup ok;unimplemented syscall 999;unimplemented syscall 158' build/startup.elf
t memory 0 'memory ok' build/memory.elf
t threads 0 'counter 18000, lock waits that slept;threads ok' build/threads.elf
t preempt 0 'turns forced by the timer' build/preempt.elf
t fault_ud 132 'about to abort;vector 6 (#UD);killed' build/fault_ud.elf
t fault_null 139 'vector 14 (#PF) error 0x0000000000000000;cr2 0x0000000000000000' build/fault_null.elf
t fault_int3 133 'vector 3 (#BP)' build/fault_int3.elf
t multi 0 'hello from;memory ok;threads ok;preempt: 60 turns' \
    build/hello.elf build/memory.elf build/threads.elf build/preempt.elf
t multi_fault 139 'threads ok;(build/threads.elf) exited with status 0;(build/hello.elf) exited with status 0' \
    build/fault_null.elf build/threads.elf build/hello.elf
[ $r = 0 ] && echo "all tests passed" || echo "some tests FAILED"
exit $r
