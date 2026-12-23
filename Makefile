CFLAGS := -O2 -ffreestanding -fno-pic -fno-stack-protector -nostdlib -Wall -Wextra
QEMU := qemu-system-x86_64 -cpu max -m 256M -display none -serial stdio -no-reboot \
        -device isa-debug-exit,iobase=0xf4,iosize=4

# INIT can be any static x86-64 Linux-ABI ELF, such as one Rattle emits.
INIT ?= build/stand-in.elf

build/nucleus.elf: nucleus/boot.S nucleus/kernel.c nucleus/link.ld $(INIT)
	cp $(INIT) build/init.elf
	gcc $(CFLAGS) -mno-red-zone -mgeneral-regs-only -c nucleus/kernel.c -o build/kernel.o
	gcc -c nucleus/boot.S -o build/boot.o
	ld -n -T nucleus/link.ld -o build/nucleus64.elf build/boot.o build/kernel.o
	objcopy -O elf32-i386 build/nucleus64.elf $@

build/stand-in.elf: init/init.c
	mkdir -p build
	gcc $(CFLAGS) -static -o $@ init/init.c

run: build/nucleus.elf
	$(QEMU) -kernel build/nucleus.elf; test $$? -eq 1

clean:
	rm -rf build
.PHONY: run clean
