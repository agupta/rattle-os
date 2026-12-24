#!/bin/sh
# usage: [SMP=n] [VGA=std|none] [QARGS=...] [FEED=cmd] [TIMEOUT=s] run.sh NAME STATUS 'TEXT;TEXT;...' PROGRAM...
# VGA: the display device (default std, the one /fb drives). QARGS: more QEMU arguments (devices). FEED: a shell command whose output
# is the serial console's input; without it the console reads nothing. TIMEOUT: seconds before QEMU is stopped (default 120).
# Boots the nucleus with the programs as modules and passes if it halts
# with STATUS (the first non-zero exit status, or 0; an extended regular
# expression) and prints every TEXT.
# Runs under the machine-wide QEMU lock (tests/qlock.sh), taken before FEED and the TIMEOUT start.
[ -n "$RATTLE_QEMU_LOCKED" ] || exec sh tests/qlock.sh sh "$0" "$@"
name=$1 status=$2 texts=$3
shift 3
mods=$(echo "$@" | tr ' ' ',')
log=build/$name.log
sh -c "${FEED:-true}" | timeout ${TIMEOUT:-120} qemu-system-x86_64 -cpu max -smp ${SMP:-1} -m 256M -display none \
    -serial stdio -no-reboot -nic none -vga ${VGA:-std} -device isa-debug-exit,iobase=0xf4,iosize=4 $QARGS \
    -kernel build/nucleus.elf -initrd "$mods" >"$log" 2>&1
ok=1
grep -qxE "\[nucleus\] halt: status ($status)" "$log" || ok=0
IFS=';'
for t in $texts; do grep -qF -- "$t" "$log" || { echo "  missing: $t"; ok=0; }; done
if [ $ok = 1 ]; then echo "PASS $name"; else echo "FAIL $name (log: $log)"; tail -n 15 "$log"; exit 1; fi
