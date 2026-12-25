#!/bin/sh
# The system image (system/image) on the nucleus, booted nine times on one disk image, and once on a disk of the old log format.
# Needs build/image.elf (make build/image.elf fetches it from the build host).
# All boots on the one disk image run as one session under the machine-wide QEMU lock (tests/qlock.sh).
[ -n "$RATTLE_QEMU_LOCKED" ] || exec sh tests/qlock.sh sh "$0" "$@"
r=0
# The old log goes first, so the feed's wait sees only this boot's.
t() { rm -f "build/$1.log"; sh tests/run.sh "$@" || r=1; }
# The input is sent once the banner is on the console: bytes that reach the UART before the nucleus
# sets it up are lost (its FIFO is reset), and a fixed sleep was not always long enough on a loaded host.
w() { echo "python3 tests/qmp.py wait build/$1.log 'rattle image:' &&"; }
check() { python3 tests/imagelog.py check build/image-disk.img "$@" || r=1; }
DISK='-drive file=build/image-disk.img,format=raw,if=none,id=d0 -device virtio-blk-pci,drive=d0,disable-modern=on'
H1=b94d27b9934d3e08a52e52d7da7dabfac484efe37a5380ee9088f7ace2efcde9   # "hello world"
H2=16367aacb67a4a017c8da8ab95682ccb390863780f7114dda0a0e0c55644c7c4   # "second"
H3=b1e99324505bd32da0e1f85dcf5e19a09db0481e8a15f62c41eb320304a8e927   # "third"
H4=dc81b1d371a4072be7fcfc3e1939f5bddae8bdc168846a50a78face975b9af63   # "fourth"
rm -f build/image-disk.img && truncate -s 1M build/image-disk.img

# 1: a blank disk is an empty store; two puts and a root, each on the disk before its output
FEED="$(w image_boot1) printf 'put \"hello world\"\nput second\nset-root $H1\nhalt\n'" QARGS="$DISK" \
    t image_boot1 0 "rattle image: 0 objects, root none;$H1;$H2;ok;bye;(build/image.elf) exited with status 0" build/image.elf
check 2 $H1
# 2: the same disk: the banner counts both, get returns them, and a third put
FEED="$(w image_boot2) printf 'root\nget $H1\nget $H2\nput third\nhalt\n'" QARGS="$DISK" \
    t image_boot2 0 "rattle image: 2 objects, root $H1;hello world;second;$H3;bye" build/image.elf
check 3 $H1
# 3: all three
FEED="$(w image_boot3) printf 'get $H3\nhalt\n'" QARGS="$DISK" \
    t image_boot3 0 "rattle image: 3 objects, root $H1;third;bye" build/image.elf
# 4: the last record torn in its middle: boot recovers the store before it, and a new put persists
python3 tests/imagelog.py tear build/image-disk.img
check 2 $H1 torn
FEED="$(w image_torn) printf 'get $H3\nput fourth\nhalt\n'" QARGS="$DISK" \
    t image_torn 0 "rattle image: 2 objects, root $H1;not found;$H4;bye" build/image.elf
check 3 $H1
FEED="$(w image_torn_after) printf 'get $H4\nhalt\n'" QARGS="$DISK" \
    t image_torn_after 0 "rattle image: 3 objects, root $H1;fourth;bye" build/image.elf
# 4b (wave 15): the last record's object torn, its header whole: the scan reads only headers, then
# checks the last put's object against its header's hash, so the boot again recovers the store
# before it, and a new put persists over it
python3 tests/imagelog.py tear-object build/image-disk.img
check 2 $H1 torn
FEED="$(w image_torn_object) printf 'get $H4\nput fourth\nhalt\n'" QARGS="$DISK" \
    t image_torn_object 0 "rattle image: 2 objects, root $H1;not found;$H4;bye" build/image.elf
check 3 $H1
# 5: read-only (the program's name ends in -ro, so the disk capability lacks the write right):
# put and set-root are refused, get works, and the disk is unchanged
cp build/image.elf build/image-ro.elf
before=$(python3 tests/imagelog.py sum build/image-disk.img)
FEED="$(w image_read_only) printf 'put more\nset-root $H2\nget $H1\nhalt\n'" QARGS="$DISK" \
    t image_read_only 0 "rattle image: 3 objects, root $H1 (read-only);error: the disk is read-only here;hello world;bye" build/image-ro.elf
after=$(python3 tests/imagelog.py sum build/image-disk.img)
[ "$before" = "$after" ] && echo "PASS image_read_only: disk unchanged" || { echo "FAIL image_read_only: disk changed"; r=1; }
# 6: the shell's commands over names (wave 11): save, ls, rm through the journal; "second" is stored
# already, so its save appends only the new directory and the root
B=$(python3 -c "import hashlib; print(hashlib.sha256(b'RDIR' + bytes([5]) + b'b.txt' + bytes.fromhex('$H2')).hexdigest())")
FEED="$(w image_names) printf 'save notes.txt hello there\nsave b.txt second\nls\nrm notes.txt\nrm notes.txt\nhalt\n'" QARGS="$DISK" \
    t image_names 0 "rattle image: 3 objects, root $H1;saved notes.txt;saved b.txt;removed notes.txt;not found;bye" build/image.elf
check 7 $B
# 7: after a reboot the root directory names b.txt only
FEED="$(w image_names_after) printf 'cat b.txt\ncat notes.txt\nhalt\n'" QARGS="$DISK" \
    t image_names_after 0 "rattle image: 7 objects, root $B;second;not found;bye" build/image.elf
# 8 (wave 15): a disk whose log is in format 1 is refused, and left as it was
OLD='-drive file=build/image-old.img,format=raw,if=none,id=d0 -device virtio-blk-pci,drive=d0,disable-modern=on'
rm -f build/image-old.img && truncate -s 1M build/image-old.img && python3 tests/imagelog.py old build/image-old.img
before=$(python3 tests/imagelog.py sum build/image-old.img)
QARGS="$OLD" t image_old 1 "fatal: the disk's log is in an old format" build/image.elf
after=$(python3 tests/imagelog.py sum build/image-old.img)
[ "$before" = "$after" ] && echo "PASS image_old: disk unchanged" || { echo "FAIL image_old: disk changed"; r=1; }
exit $r
