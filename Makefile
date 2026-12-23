CFLAGS := -O2 -fno-strict-aliasing -ffreestanding -fno-pic -fno-stack-protector -nostdlib -Wall -Wextra
# Stand-ins for Rattle output: static PIE, no libc, red zone on, x86-64-v3.
TCFLAGS := -O2 -march=x86-64-v3 -ffreestanding -fno-builtin -fno-tree-loop-distribute-patterns \
           -fno-stack-protector -fcf-protection=none -nostdlib -static-pie -fpie -Wall -Wextra
QEMU := timeout 120 qemu-system-x86_64 -cpu max -m 256M -display none -serial stdio -no-reboot \
        -device isa-debug-exit,iobase=0xf4,iosize=4

# INIT can be any static-PIE x86-64 Linux-ABI ELF, such as one Rattle emits.
INIT ?= build/stand-in.elf
TESTS := hello startup memory threads preempt fault_ud fault_null fault_int3 fault_threads \
         bigbss mmap2g oom survivor shoot shoot_unmap

build/nucleus.elf: nucleus/boot.S nucleus/kernel.c nucleus/link.ld
	mkdir -p build
	gcc $(CFLAGS) -mno-red-zone -mgeneral-regs-only -c nucleus/kernel.c -o build/kernel.o
	gcc -c nucleus/boot.S -o build/boot.o
	ld -n -T nucleus/link.ld -o build/nucleus64.elf build/boot.o build/kernel.o
	objcopy -O elf32-i386 build/nucleus64.elf $@

# The nucleus does not relocate: a program relocates itself, as Rattle's
# start code does. These stand-ins must therefore need no relocation.
build/stand-in.elf: init/init.c
	mkdir -p build
	gcc $(TCFLAGS) -o $@ $<
	! readelf -r $@ | grep -q R_X86_64

build/%.elf: tests/%.c tests/sys.h
	mkdir -p build
	gcc $(TCFLAGS) -o $@ $<
	! readelf -r $@ | grep -q R_X86_64

build/shoot_unmap.elf: tests/shoot.c tests/sys.h
	gcc $(TCFLAGS) -o $@ $<

run: build/nucleus.elf $(INIT)
	$(QEMU) -kernel build/nucleus.elf -initrd $(INIT); test $$? -eq 1

test: build/nucleus.elf $(TESTS:%=build/%.elf)
	sh tests/all.sh

clean:
	rm -rf build
.PHONY: run test clean
