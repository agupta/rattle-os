#!/bin/sh
# The editor (system/edit/demo) on one disk, three boots: a new file typed and saved; the saved file
# shown, changed and saved again; the second save's set-root record torn from the host (as a crash in
# its commit would leave it), and the file shown as the first save left it. Each screendump is checked
# pixel by pixel against system/edit/demo/session.py's model, and the store's log on the disk from the
# host after each boot (objects and root). Needs build/edit.elf.
# All boots on the one disk image run as one session under the machine-wide QEMU lock (tests/qlock.sh).
[ -n "$RATTLE_QEMU_LOCKED" ] || exec sh tests/qlock.sh sh "$0" "$@"
r=0
t() { sh tests/run.sh "$@" || r=1; }
S=system/edit/demo/session.py
DISK='-drive file=build/edit-disk.img,format=raw,if=none,id=d0 -device virtio-blk-pci,drive=d0,disable-modern=on'
rm -f build/edit-disk.img build/edit-*.ppm && truncate -s 1M build/edit-disk.img
for boot in 1 2 3; do
    case $boot in
        1) texts='edit: new file notes.txt;edit: ready;edit: saved root;edit: bye' ;;
        2) texts='edit: opened notes.txt;edit: ready;edit: saved root;edit: bye' ;;
        3) texts='edit: opened notes.txt;edit: ready;edit: bye' ;;
    esac
    TIMEOUT=240 QARGS="$DISK -qmp unix:build/edit$boot.qmp,server=on,wait=off" \
        FEED="python3 $S feed build/edit$boot.log build/edit$boot.qmp build/edit $boot" \
        t edit$boot 0 "display: 1024x768x32 at;$texts;(build/edit.elf) exited with status 0" build/edit.elf
    python3 $S check build/edit$boot.log build/edit $boot || r=1
    python3 $S disk build/edit-disk.img $boot || r=1
    if [ $boot = 2 ]; then python3 tests/imagelog.py tear build/edit-disk.img || r=1; fi
done
exit $r
