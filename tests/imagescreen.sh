#!/bin/sh
# The system image (system/image) on the display: keys typed over QMP, the screen dumped and checked
# pixel by pixel against tests/imagecheck.py's model (which also checks that the serial console showed
# the same text), then a reboot on the same disk that shows the object again. Then the serial-only
# runs of tests/image.sh again with no display (-vga none), where the image must behave as before.
# Needs build/image.elf (make build/image.elf fetches it from the build host).
# All boots on the one disk image run as one session under the machine-wide QEMU lock (tests/qlock.sh).
[ -n "$RATTLE_QEMU_LOCKED" ] || exec sh tests/qlock.sh sh "$0" "$@"
r=0
t() { sh tests/run.sh "$@" || r=1; }
DISK='-drive file=build/image-disk.img,format=raw,if=none,id=d0 -device virtio-blk-pci,drive=d0,disable-modern=on'
HELLO=2cf24dba5fb0a30e26e83b2ac5b9e29e1b161e5c1fa7425e73043362938b9824   # "hello"
hex() { echo "$1" | sed 's/./& /g'; }   # one key per hex digit
rm -f build/image-disk.img && truncate -s 1M build/image-disk.img

# 1: a blank disk; `put hello` and `get` typed on the keyboard; the screen dumped; `halt`
KEYS1="p u t spc h e l l o ret g e t spc $(hex $HELLO) ret"
rm -f build/imagescreen1.ppm
QARGS="$DISK -qmp unix:build/imagescreen1.qmp,server=on,wait=off" FEED="python3 tests/qmp.py wait build/imagescreen1.log 'rattle image: 0 objects' \
    && python3 tests/qmp.py keys build/imagescreen1.qmp $KEYS1 && python3 tests/qmp.py wait build/imagescreen1.log hello 2 \
    && sleep 1 && python3 tests/qmp.py dump build/imagescreen1.qmp build/imagescreen1.ppm \
    && python3 tests/qmp.py keys build/imagescreen1.qmp h a l t ret" \
    t imagescreen1 0 "rattle image: 0 objects, root none;put hello;$HELLO;get $HELLO;bye;(build/image.elf) exited with status 0" build/image.elf
python3 tests/imagecheck.py imagescreen1 build/imagescreen1.ppm build/imagescreen1.log $KEYS1 || r=1
python3 tests/imagelog.py check build/image-disk.img 1 none || r=1

# 2: the same disk: the banner counts the object; `root` typed on the serial console and `get` on
# the keyboard, both shown on the screen in the order they came
KEYS2="g e t spc $(hex $HELLO) ret"
rm -f build/imagescreen2.ppm
QARGS="$DISK -qmp unix:build/imagescreen2.qmp,server=on,wait=off" FEED="python3 tests/qmp.py wait build/imagescreen2.log 'rattle image: 1 objects' \
    && printf 'root\n' && python3 tests/qmp.py wait build/imagescreen2.log 'no root' \
    && python3 tests/qmp.py keys build/imagescreen2.qmp $KEYS2 && python3 tests/qmp.py wait build/imagescreen2.log hello \
    && sleep 1 && python3 tests/qmp.py dump build/imagescreen2.qmp build/imagescreen2.ppm \
    && python3 tests/qmp.py keys build/imagescreen2.qmp h a l t ret" \
    t imagescreen2 0 "rattle image: 1 objects, root none;no root;get $HELLO;hello;bye;(build/image.elf) exited with status 0" build/image.elf
python3 tests/imagecheck.py imagescreen2 build/imagescreen2.ppm build/imagescreen2.log object=hello 'serial=root\n' $KEYS2 || r=1
python3 tests/imagelog.py check build/image-disk.img 1 none || r=1

# 3: tests/image.sh with no display: no /fb, so no screen and no keyboard
VGA=none sh tests/image.sh || r=1
exit $r
