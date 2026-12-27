#!/bin/sh
# Every test of `make test`. Exit statuses: 132 SIGILL, 133 SIGTRAP, 139 SIGSEGV.
# Every QEMU runs under the machine-wide lock (tests/qlock.sh): tests/run.sh takes it itself; a
# Python rig runs as `sh tests/qlock.sh timeout N python3 ...`, so its timeout starts once it holds it.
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
# (programs on different CPUs print at once, so a line's separate writes can interleave: match one write;
# preempt.c writes "preempt: ", "60" and " turns (forced by the timer on one CPU) in " apart)
SMP=4 t smp4_multi 0 'CPU 3 up;hello from;memory ok;threads ok; turns (forced by the timer on one CPU) in ' \
    build/hello.elf build/memory.elf build/threads.elf build/preempt.elf
SMP=4 t smp4_fault_threads 139 'CPU 1 up;spinners running;stopping;(build/memory.elf) exited with status 0;(build/threads.elf) exited with status 0' \
    build/fault_threads.elf build/memory.elf build/threads.elf
SMP=4 t smp4_faults '13[239]' 'CPU 1 up;vector 6 (#UD);vector 3 (#BP);(build/startup.elf) exited with status 0' \
    build/fault_ud.elf build/fault_int3.elf build/fault_null.elf build/startup.elf
# devices (docs/STAGE3.md)
DEVS_DISK='-drive file=build/disk.img,format=raw,if=none,id=d0 -device virtio-blk-pci,drive=d0,disable-modern=on'
DEVS_NET='-netdev user,id=n0 -device virtio-net-pci,netdev=n0,disable-modern=on,romfile='
# before NAME A B: in build/NAME.log, the first line with A comes before the first with B
before() {
    a=$(grep -nF -- "$2" build/$1.log | head -1 | cut -d: -f1) b=$(grep -nF -- "$3" build/$1.log | head -1 | cut -d: -f1)
    [ -n "$a" ] && [ -n "$b" ] && [ "$a" -lt "$b" ] && echo "PASS $1: '$2' before '$3'" || { echo "FAIL $1: '$2' not before '$3'"; r=1; }
}
# console input arrives some seconds after the reader starts; meanwhile it sleeps and another program
# runs alone (spin.c fails if it loses the CPU); no devices are attached, so the paths are absent.
# The input is sent only once a program's first line is on the console (bytes that reach the UART
# before the nucleus sets it up are lost, and a fixed sleep from QEMU's start was not always long
# enough on a loaded host); the old log goes first, so the wait sees only this boot's.
rm -f build/console.log build/clock.log
FEED='python3 tests/qmp.py wait build/console.log "console: reading" && sleep 5; printf "hello world\n"; sleep 1; printf "xyz12\n"' \
    t console 0 'console: reading;spin ok;console ok' build/console.elf build/spin.elf
before console 'spin ok' 'console: line after'
before console '(build/spin.elf) exited with status 0' 'console: line after'
# wall-clock time and /random (docs/STAGE5.md, trust): the host feeds its time, the guest compares
FEED='python3 tests/qmp.py wait build/clock.log "clock: reading" && date +%s' t clock 0 'clock: reading;clock: realtime within 5 s of the host;random ok;clock ok' build/clock.elf
rm -f build/disk.img && truncate -s 2098688 build/disk.img
SMP=4 QARGS="$DEVS_DISK" t smp4_disk 0 'virtio-blk: 2098688 bytes, flush;disk: pattern ok;disk: end ok;disk: two threads ok;disk ok' build/disk.elf
python3 tests/diskimg.py 1 || r=1
SMP=4 QARGS="$DEVS_DISK" t smp4_disk_boot2 0 'disk2: found BOOT1-MARK;disk2 ok' build/disk2.elf
python3 tests/diskimg.py 2 || r=1
SMP=2 QARGS="$DEVS_NET" t smp2_net 0 'virtio-net;net: mac 52:54:00:12:34:56;net: 10.0.2.2 is at 52:55:0a:00:02:02;net ok' build/net.elf
# the display and keyboard (docs/STAGE5.md): the host takes a screendump over QMP once the
# program has drawn, then lets it finish; keys are pressed over QMP once it is reading
fb() {  # fb NAME [SMP]
    rm -f build/$1.ppm
    VGA=std SMP=${2:-1} QARGS="-qmp unix:build/$1.qmp,server=on,wait=off" FEED="python3 tests/qmp.py wait build/$1.log 'fb: drawn' \
        && python3 tests/qmp.py dump build/$1.qmp build/$1.ppm; printf '\n'" \
        t $1 0 'display: 1024x768x32 at;fb: drawn;fb ok' build/fb.elf
    python3 tests/fbcheck.py $1 build/$1.ppm || r=1
}
kbd() {  # kbd NAME VGA [SMP] PROGRAM TEXT
    VGA=$2 SMP=$3 QARGS="-qmp unix:build/$1.qmp,server=on,wait=off" FEED="python3 tests/qmp.py wait build/$1.log 'kbd: reading' \
        && python3 tests/qmp.py keys build/$1.qmp a b ret" t $1 0 "$5;kbd: 1e 9e 30 b0 1c 9c;kbd ok" $4
}
fb fb
fb smp4_fb 4
kbd kbd std 1 build/kbd.elf 'kbd: reading'
kbd kbd_nofb none 1 build/kbd_nofb.elf 'kbd: no display'
kbd smp4_kbd std 4 build/kbd.elf 'CPU 3 up'
# the gfx demo (system/gfx/demo) draws on /fb and exits; hold.c keeps the machine up until the
# host has taken the screendump, which gfx's own model (check.py) then checks pixel by pixel
rm -f build/gfxdemo.ppm
QARGS="-qmp unix:build/gfxdemo.qmp,server=on,wait=off" FEED="python3 tests/qmp.py wait build/gfxdemo.log 'demo: drawn on /fb' \
    && python3 tests/qmp.py dump build/gfxdemo.qmp build/gfxdemo.ppm; printf '\n'" \
    t gfxdemo 0 'display: 1024x768x32 at;demo: drawn on /fb;hold ok' build/gfxdemo.elf build/hold.elf
python3 system/gfx/demo/check.py build/gfxdemo.ppm >build/gfxdemo.check 2>&1 \
    && echo "PASS gfxdemo: $(tail -1 build/gfxdemo.check)" || { echo "FAIL gfxdemo: $(tail -1 build/gfxdemo.check)"; r=1; }
# the PNG demo (system/png/demo): PNG files on a disk of their own, decoded and drawn on /fb; the
# screendump is checked against check.py's model, every pixel
python3 system/png/demo/check.py disk build/pngdemo.img >/dev/null || r=1
rm -f build/pngdemo.ppm
QARGS="-drive file=build/pngdemo.img,format=raw,if=none,id=d1 -device virtio-blk-pci,drive=d1,disable-modern=on \
    -qmp unix:build/pngdemo.qmp,server=on,wait=off" FEED="python3 tests/qmp.py wait build/pngdemo.log 'png: drawn on /fb' \
    && python3 tests/qmp.py dump build/pngdemo.qmp build/pngdemo.ppm; printf '\n'" \
    t pngdemo 0 'display: 1024x768x32 at;png: drawn on /fb;hold ok' build/pngdemo.elf build/hold.elf
python3 system/png/demo/check.py check build/pngdemo.ppm || r=1
# the JPEG demo (system/jpeg/demo): JPEG files written by Pillow on a disk of their own, decoded
# and drawn on /fb; the screendump is checked against check.py's model (gen/jpegspec.py), every pixel
python3 -I system/jpeg/demo/check.py disk build/jpegdemo.img >/dev/null || r=1
rm -f build/jpegdemo.ppm
QARGS="-drive file=build/jpegdemo.img,format=raw,if=none,id=d1 -device virtio-blk-pci,drive=d1,disable-modern=on \
    -qmp unix:build/jpegdemo.qmp,server=on,wait=off" FEED="python3 tests/qmp.py wait build/jpegdemo.log 'jpeg: drawn on /fb' \
    && python3 tests/qmp.py dump build/jpegdemo.qmp build/jpegdemo.ppm; printf '\n'" \
    t jpegdemo 0 'display: 1024x768x32 at;jpeg: drawn on /fb;hold ok' build/jpegdemo.elf build/hold.elf
python3 -I system/jpeg/demo/check.py check build/jpegdemo.ppm || r=1
# the terminal (system/term/demo): keys typed over QMP (a shifted quote, capitals and !, a
# backspace), the screen dumped after `help` and checked against tests/termcheck.py's model;
# then `halt` ends the program
TERM_KEYS='p u t spc shift-apostrophe shift-h e l l p backspace o comma spc shift-w o r l d shift-1 shift-apostrophe ret h e l p ret'
rm -f build/term.ppm
QARGS="-qmp unix:build/term.qmp,server=on,wait=off" FEED="python3 tests/qmp.py wait build/term.log 'term: ready' \
    && python3 tests/qmp.py keys build/term.qmp $TERM_KEYS && python3 tests/qmp.py wait build/term.log 'commands: put' \
    && sleep 1 && python3 tests/qmp.py dump build/term.qmp build/term.ppm && python3 tests/qmp.py keys build/term.qmp h a l t ret" \
    t term 0 'term: ready;put "Hellp;dffd6021bb2bd5b0af676290809ec3a53191dd81c7f70a4b28688a362182986f;commands: put "TEXT";$ halt;bye' build/term.elf
python3 tests/termcheck.py term build/term.ppm $TERM_KEYS || r=1
# the doc demo (system/doc/demo) draws a laid-out document on /fb; the screendump is checked
# against its Python model, every pixel, and the log must name the first link on the screen
rm -f build/docdemo.ppm
VGA=std QARGS="-qmp unix:build/docdemo.qmp,server=on,wait=off" FEED="python3 tests/qmp.py wait build/docdemo.log 'doc: drawn' \
    && python3 tests/qmp.py dump build/docdemo.qmp build/docdemo.ppm; printf '\n'" \
    t docdemo 0 'display: 1024x768x32 at;doc: first link doc://format;doc: drawn;doc ok' build/docdemo.elf
python3 system/doc/demo/check.py build/docdemo.ppm build/docdemo.log || r=1
# the browser (system/browse/demo): a session of keys, pointer moves and a click over QMP that
# scrolls, selects and follows links, goes back and loads a typed store: address; three
# screendumps are checked against session.py's model, every pixel, and the log's loads and frames
rm -f build/browse-a.ppm build/browse-b.ppm build/browse-c.ppm
TIMEOUT=180 QARGS="-qmp unix:build/browse.qmp,server=on,wait=off" \
    FEED="python3 system/browse/demo/session.py feed build/browse.log build/browse.qmp build/browse" \
    t browse 0 'display: 1024x768x32 at;browse: ready;browse: load about:help ok;browse: bye' build/browse.elf
python3 system/browse/demo/session.py check build/browse.log build/browse || r=1
# the desk (system/desk/demo): keys, Alt-Tab, clicks, a title-bar drag and a close, a corner resize, F11 and a double click over QMP; seven screendumps
# are checked against session.py's model, every pixel (the clock against the times the log shows),
# and the log's frames
rm -f build/desk-a.ppm build/desk-b.ppm build/desk-c.ppm build/desk-d.ppm build/desk-e.ppm build/desk-f.ppm build/desk-g.ppm
TIMEOUT=240 QARGS="-qmp unix:build/desk.qmp,server=on,wait=off" \
    FEED="python3 system/desk/demo/session.py feed build/desk.log build/desk.qmp build/desk" \
    t desk 0 'display: 1024x768x32 at;desk: ready;desk: bye' build/desk.elf
python3 system/desk/demo/session.py check build/desk.log build/desk || r=1
# the editor (system/edit/demo): three boots on one disk, a save, a reload, a torn save (tests/editdemo.sh)
sh tests/editdemo.sh || r=1
# a move right 10 and down 5 (PS/2 counts up as positive), a left press, a release
QARGS="-qmp unix:build/mouse.qmp,server=on,wait=off" FEED="python3 tests/qmp.py wait build/mouse.log 'mouse: reading' \
    && python3 tests/qmp.py mouse build/mouse.qmp" t mouse 0 'mouse: 28 0a fb 09 00 00 08 00 00;mouse ok' build/mouse.elf
# (wave 67) the wheel: the same move, then through the monitor the wheel turned one step up and one
# down (mouse_move dx dy dz); each turn is a packet, its wheel byte (0xC0 | dz bits 0-2 | sign in bit
# 4: d7 is -1, up; c1 is +1, down), then the release's packet; old readers drop the wheel bytes
QARGS="-qmp unix:build/wheel.qmp,server=on,wait=off" FEED="python3 tests/qmp.py wait build/wheel.log 'mouse: reading' \
    && python3 tests/qmp.py hmp build/wheel.qmp 'mouse_move 10 5' 'mouse_move 0 0 1' 'mouse_move 0 0 -1'" \
    t wheel 0 'mouse: 28 0a fb 08 00 00 d7 08 00 00 08 00 00 c1 08 00 00;mouse ok' build/wheel.elf
# netd answers ARP and ping on a UDP-backed card; the script stops QEMU itself
sh tests/qlock.sh timeout 200 python3 tests/netd.py || r=1
# the IP host fetches three pages over HTTP from the host, then again with frames dropped
sh tests/qlock.sh timeout 280 python3 tests/stack.py || r=1
sh tests/qlock.sh timeout 280 python3 tests/stack.py --lossy || r=1
# URLs fetched by address and by name (DNS answered by the script), then again with frames dropped
sh tests/qlock.sh timeout 290 python3 tests/fetch.py || r=1
sh tests/qlock.sh timeout 290 python3 tests/fetch.py --lossy || r=1
# persistent connections and the modern fetch (wave 66): keep-alive, br, 103, smuggling, retry;
# then (wave 68) TLS sessions kept: handshakes counted, stray data, close_notify, the clock set
sh tests/qlock.sh timeout 1300 python3 tests/keep.py || r=1
# the browser on the network (system/browse/web): a session over QMP against linked .doc pages served
# by the script (DNS answered by it too), screendumps checked against its model, the requests logged
sh tests/qlock.sh timeout 600 python3 tests/web.py || r=1   # wave 47: 600 (three more pages)
# (wave 62) dom's tree construction against the Python reference builder (on Linux, no QEMU)
timeout 600 python3 tests/domtree.py || r=1
# forms (wave 17): typing into a page's forms over QMP, GET and POST to the script's /echo, an https
# page's form to http: refused; the server's requests checked byte for byte
sh tests/qlock.sh timeout 600 python3 tests/forms.py || r=1
# cookies (wave 18): a login form's POST sets cookies on a 303, the redirect and a later page carry
# them; a Secure cookie is not sent over http, a cookie for another domain is refused
sh tests/qlock.sh timeout 600 python3 tests/cookies.py || r=1
# the HTTP client (wave 40): a page's fetch and XMLHttpRequest with methods, body types and
# headers; chunked, gzip and cut responses; redirects; the cache; requests checked byte for byte
sh tests/qlock.sh timeout 900 python3 tests/http.py || r=1
# what the browser remembers (wave 36): two boots on one disk, the profile saved at quit and loaded
# again: the persistent cookie sent, about:history and about:bookmarks and the address completion
# pixel-checked; then a profile file that does not decode (started empty, kept until a save)
sh tests/qlock.sh timeout 600 python3 tests/persist.py || r=1
sh tests/qlock.sh timeout 600 python3 tests/persist.py --corrupt || r=1
# https: fetch::Secure against TLS servers on the host (RSA and P-256 chains made on the spot;
# wrong host, expired, untrusted root), redirects across http and https
sh tests/qlock.sh timeout 1600 python3 tests/https.py || r=1
# the system image, five boots on one disk (tests/image.sh)
sh tests/image.sh || r=1
# the system image on the display: keys over QMP, screendumps checked against a model, a reboot that
# shows the object again; then tests/image.sh again with no display (tests/imagescreen.sh)
sh tests/imagescreen.sh || r=1
# the system as one program (system/desktop): a terminal on the persistent store and browsers on the
# network in windows, over QMP; screendumps checked against a model; a reboot shows the object again
sh tests/qlock.sh timeout 900 python3 tests/desktop.py || r=1
# two desktop browser windows share one profile (wave 36): history and cookies across windows, the
# profile saved by the main thread when a window closes and loaded at the next boot
sh tests/qlock.sh timeout 900 python3 tests/deskpersist.py || r=1
# wave 52: the graphical browser (system/browse/gweb) over QMP, its screens compared with
# render_demo's (on Linux) and a model of its chrome; then its window in the desktop (F5)
sh tests/qlock.sh timeout 1800 python3 tests/gweb.py || r=1
[ $r = 0 ] && echo "all tests passed" || echo "some tests FAILED"
exit $r
