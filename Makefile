CFLAGS := -O2 -fno-strict-aliasing -ffreestanding -fno-pic -fno-stack-protector -nostdlib -Wall -Wextra
# Stand-ins for Rattle output: static PIE, no libc, red zone on, x86-64-v3.
TCFLAGS := -O2 -march=x86-64-v3 -ffreestanding -fno-builtin -fno-tree-loop-distribute-patterns \
           -fno-stack-protector -fcf-protection=none -nostdlib -static-pie -fpie -Wall -Wextra
# SCREEN: where the display (/fb, docs/STAGE5.md) is shown; none by default, so
# `make run` works headless. For example `make run SCREEN=gtk` for a window, or
# `make run SCREEN=vnc=:1` for VNC on port 5901. Keyboard and mouse input then
# go to /kbd and /mouse while the window or VNC client has focus.
SCREEN ?= none
# Headless runs stop after 120 s; with a window (or VNC) `make run` lasts until the guest halts or the
# window is closed.
QEMU_TIMEOUT := $(if $(filter none,$(SCREEN)),timeout 120,)
QEMU := $(QEMU_TIMEOUT) qemu-system-x86_64 -cpu max -m 256M -display $(SCREEN) -serial stdio -no-reboot \
        -device isa-debug-exit,iobase=0xf4,iosize=4
# The devices of docs/STAGE3.md: legacy virtio-blk on DISK and legacy virtio-net
# on QEMU user networking (guest 10.0.2.15, gateway 10.0.2.2). romfile= skips
# the network boot ROM, which the nucleus does not need.
# -vga std is the display of docs/STAGE5.md (the PS/2 keyboard and mouse are always there).
DISK ?= build/disk.img
DISK_BYTES ?= 64M
DEVICES := -drive file=$(DISK),format=raw,if=none,id=d0 -device virtio-blk-pci,drive=d0,disable-modern=on \
           -netdev user,id=n0 -device virtio-net-pci,netdev=n0,disable-modern=on,romfile= -vga std

# INIT can be any static-PIE x86-64 Linux-ABI ELF, such as one Rattle emits.
INIT ?= build/stand-in.elf
TESTS := hello startup memory threads preempt fault_ud fault_null fault_int3 fault_threads \
         bigbss mmap2g oom survivor shoot shoot_unmap console spin disk disk2 net fb kbd kbd_nofb mouse wheel hold clock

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

build/disk2.elf: tests/disk.c tests/sys.h
	gcc $(TCFLAGS) -o $@ $<

build/kbd_nofb.elf: tests/kbd.c tests/sys.h
	gcc $(TCFLAGS) -o $@ $<

build/wheel.elf: tests/mouse.c tests/sys.h
	gcc $(TCFLAGS) -DBYTES=17 -o $@ $<

# The system image, built and verified on the build host (tools/rbuild).
build/image.elf: $(shell find system -name "*.rt" -o -name "*.antt" -o -name BUILD.bazel)
	mkdir -p build
	timeout 1700 tools/rbuild build //image
	timeout 300 tools/rbuild fetch //image:image $@

$(DISK):
	mkdir -p build
	truncate -s $(DISK_BYTES) $@

# The console is this terminal: what you type goes to fd 0. QARGS: more QEMU arguments (say a QMP socket).
# QEMU runs under the machine-wide lock of tests/qlock.sh (it waits while a test's QEMU runs, and
# the 120 s start once it holds the lock).
run: build/nucleus.elf $(INIT) $(DISK)
	sh tests/qlock.sh $(QEMU) $(DEVICES) $(QARGS) -kernel build/nucleus.elf -initrd $(INIT); test $$? -eq 1

# The whole system by hand: the desktop (system/desktop) in a window, on a disk that already holds
# the browser's fonts, with QEMU's user network. F1 terminal, F2 text browser, F3 editor, F4 files,
# F5 graphical browser. Its disk (build/desktop-disk.img) is kept between runs; delete it to start
# again. Needs only build/desktop.elf, so a prebuilt one works without the Rattle toolchain.
# A window by default (QEMU's gtk display); SCREEN=vnc=:1 or SCREEN=none (serial console only) otherwise.
build/desktop-disk.img: tools/mkdisk.py
	mkdir -p build
	python3 tools/mkdisk.py $@

# The latest released build/desktop.elf, for running the system without the toolchain.
PREBUILT_URL ?= https://github.com/agupta/rattle-os/releases/latest/download
prebuilt:
	mkdir -p build
	curl -fL --retry 3 -o build/desktop.elf.part $(PREBUILT_URL)/desktop.elf
	curl -fL --retry 3 -o build/desktop.elf.sha256 $(PREBUILT_URL)/desktop.elf.sha256
	test "$$(sha256sum < build/desktop.elf.part | cut -d' ' -f1)" = "$$(cut -d' ' -f1 build/desktop.elf.sha256)"
	mv build/desktop.elf.part build/desktop.elf

desktop: build/nucleus.elf build/desktop.elf build/desktop-disk.img
	sh tests/qlock.sh qemu-system-x86_64 -cpu max -m 256M -display $(if $(filter file,$(origin SCREEN)),gtk,$(SCREEN)) \
	    -serial stdio -no-reboot -vga std $(QARGS) \
	    -drive file=build/desktop-disk.img,format=raw,if=none,id=d0 -device virtio-blk-pci,drive=d0,disable-modern=on \
	    -netdev user,id=n0 -device virtio-net-pci,netdev=n0,disable-modern=on,romfile= \
	    -kernel build/nucleus.elf -initrd build/desktop.elf

test: build/nucleus.elf $(TESTS:%=build/%.elf) build/image.elf
	sh tests/all.sh

clean:
	rm -rf build
.PHONY: run desktop prebuilt test clean

# netd (system/netd) is built and verified on the Rattle host; tests/netd.py drives it with raw frames.
build/netd.elf: $(shell find system/netd system/net -type f)
	mkdir -p build
	timeout 1800 tools/rbuild build //netd/... //net
	timeout 300 tools/rbuild fetch //netd:netd $@
test: build/netd.elf

# The gfx and term demos (system/gfx/demo, system/term/demo), built and verified on the Rattle host.
build/gfxdemo.elf: $(shell find system/gfx -type f)
	mkdir -p build
	timeout 1800 tools/rbuild build //gfx/...
	timeout 300 tools/rbuild fetch //gfx/demo:demo $@
build/term.elf: $(shell find system/term system/gfx system/shell system/store -type f)
	mkdir -p build
	timeout 1800 tools/rbuild build //term/... //gfx/... //shell/...
	timeout 300 tools/rbuild fetch //term/demo:demo $@
test: build/gfxdemo.elf build/term.elf
# The doc demo (system/doc/demo): a document laid out and drawn on /fb, checked by screendump.
build/docdemo.elf: $(shell find system/doc system/gfx -type f)
	mkdir -p build
	timeout 1800 tools/rbuild build //doc/... //gfx
	timeout 300 tools/rbuild fetch //doc/demo:demo $@
test: build/docdemo.elf
# The PNG demo (system/png/demo): PNG files from /disk on /fb, checked by screendump.
build/pngdemo.elf: $(shell find system/png system/flate system/gfx -type f)
	mkdir -p build
	timeout 1800 tools/rbuild build //png/... //flate/...
	timeout 300 tools/rbuild fetch //png/demo:demo $@
test: build/pngdemo.elf
# The JPEG demo (system/jpeg/demo): JPEG files from /disk on /fb, checked by screendump.
build/jpegdemo.elf: $(shell find system/jpeg system/gfx -type f -not -path '*/__pycache__/*')
	mkdir -p build
	timeout 1800 tools/rbuild build //jpeg/...
	timeout 300 tools/rbuild fetch //jpeg/demo:demo $@
test: build/jpegdemo.elf
# The IP host (system/stack and its demo): tests/stack.py serves HTTP to it on the host.
build/stack.elf: $(shell find system/stack system/net system/tcp system/chan -type f)
	mkdir -p build
	timeout 1800 tools/rbuild build //stack/... //net //tcp
	timeout 300 tools/rbuild fetch //stack/demo:demo $@
test: build/stack.elf
# The browser (system/browse/demo): /fb, /kbd and /mouse, driven over QMP by its session script.
build/browse.elf: $(shell find system/browse system/doc system/gfx system/term system/store system/chan -type f)
	mkdir -p build
	timeout 1800 tools/rbuild build //browse/...
	timeout 300 tools/rbuild fetch //browse/demo:demo $@
test: build/browse.elf
# The desk (system/desk/demo): three windows on /fb, /kbd and /mouse, driven over QMP by its session script.
build/desk.elf: $(shell find system/desk system/browse/src system/gfx system/term system/chan -type f)
	mkdir -p build
	timeout 1800 tools/rbuild build //desk/... //browse:browse
	timeout 300 tools/rbuild fetch //desk/demo:demo $@
test: build/desk.elf
# The editor (system/edit/demo): notes.txt of the store on /disk, on /fb and /kbd; tests/editdemo.sh.
build/edit.elf: $(shell find system/edit system/names system/image system/imagelib system/store system/shell system/gfx system/term system/chan system/cap -type f)
	mkdir -p build
	timeout 1800 tools/rbuild build //edit/... //names //imagelib:image
	timeout 300 tools/rbuild fetch //edit/demo:demo $@
test: build/edit.elf
# One URL to bytes (system/fetch and its demo): tests/fetch.py serves HTTP and answers DNS on the host.
build/fetch.elf: $(shell find system/fetch system/jar system/flate system/brotli system/stack system/wire system/net system/tcp system/chan -type f)
	mkdir -p build
	timeout 1800 tools/rbuild build //fetch/... //stack //wire
	timeout 300 tools/rbuild fetch //fetch/demo:demo $@
test: build/fetch.elf
# Wave 66: persistent connections (fetch::pool) and the modern fetch: tests/keep.py serves HTTP/1.1
# with keep-alive, br bodies, 103 Early Hints, a smuggling attempt and conflicting lengths.
build/keep.elf: $(shell find system/fetch system/jar system/flate system/brotli system/stack system/wire system/net system/tcp system/chan -type f)
	mkdir -p build
	timeout 1800 tools/rbuild build //fetch/... //stack //wire
	timeout 300 tools/rbuild fetch //fetch/keep:keep $@
test: build/keep.elf
# Wave 68: TLS sessions kept between fetches (fetch::spool::SecurePool); tests/keep.py runs it after
# keep.elf, against TLS servers that count handshakes.
build/tlskeep.elf: $(shell find system/fetch system/jar system/flate system/brotli system/stack system/wire system/net system/tcp system/chan system/trust system/tls system/x509 system/rsa system/p256 system/p384 system/crypto -type f)
	mkdir -p build
	timeout 1800 tools/rbuild build //fetch/... //stack //wire
	timeout 300 tools/rbuild fetch //fetch/tlskeep:tlskeep $@
test: build/tlskeep.elf
# The browser on the network (system/browse/web): /fb, /kbd, /mouse, /net and /disk.
# `make run INIT=build/web.elf SCREEN=gtk` to use it by hand; tests/web.py drives it over QMP.
build/web.elf: $(shell find system/browse system/jar system/nav system/profile system/names system/html system/css system/dom system/script system/float system/fetch system/flate system/brotli system/png system/jpeg system/gif system/stack system/wire system/doc system/gfx system/term system/store system/chan system/net system/tcp system/trust system/tls system/x509 system/rsa system/p256 system/p384 system/crypto system/roots -type f)
	mkdir -p build
	timeout 1800 tools/rbuild build //browse/... //nav/...
	timeout 300 tools/rbuild fetch //browse/web:web $@
test: build/web.elf
# Wave 52: the graphical browser (system/browse/gweb): the same session with the page drawn by
# render. `make run INIT=build/gweb.elf SCREEN=gtk` by hand (fonts come from the store on the disk);
# tests/gweb.py drives it over QMP and compares its screens with render_demo's (on Linux).
build/gweb.elf: $(shell find system -name "*.rt" -o -name "*.antt" -o -name BUILD.bazel)
	mkdir -p build
	timeout 1800 tools/rbuild build //browse/gweb:gweb
	timeout 300 tools/rbuild fetch //browse/gweb:gweb $@
test: build/gweb.elf
build/render_demo: $(shell find system/render system/boxes system/css system/dom system/html system/font system/png system/jpeg system/gif system/gfx -type f)
	mkdir -p build
	timeout 1800 tools/rbuild build //render/demo:render_demo
	timeout 300 tools/rbuild fetch //render/demo:render_demo $@
test: build/render_demo
# Wave 29: dom's demo on Linux, which tests/web.py and tests/desktop.py give refdom.js its tree with.
build/domdemo: $(shell find system/dom system/script system/html system/doc system/float -type f)
	mkdir -p build
	timeout 1800 tools/rbuild build //dom/demo:demo
	timeout 300 tools/rbuild fetch //dom/demo:demo $@
test: build/domdemo
# https fetches (system/fetch's Secure, system/trust): tests/https.py runs TLS servers on the host.
build/https.elf: $(shell find system/fetch system/jar system/flate system/brotli system/trust system/tls system/x509 system/rsa system/p256 system/p384 system/crypto system/stack system/wire system/net system/tcp system/chan -type f)
	mkdir -p build
	timeout 1800 tools/rbuild build //fetch/... //trust
	timeout 300 tools/rbuild fetch //fetch/https:https $@
test: build/https.elf
# The system as one program (system/desktop): the desk with the persistent shell in terminal windows
# and the browser in browser windows, on /fb, /kbd, /mouse, /net and /disk.
# `make run INIT=build/desktop.elf SCREEN=gtk` to use it by hand; tests/desktop.py drives it over QMP.
build/desktop.elf: $(shell find system -name "*.rt" -o -name "*.antt" -o -name BUILD.bazel)
	mkdir -p build
	timeout 1800 tools/rbuild build //desktop //imagelib:image
	timeout 300 tools/rbuild fetch //desktop:desktop $@
test: build/desktop.elf
