"""Boots the system image on a big disk under QEMU and times it (wave 12, `lazy`).
  bigboot.py ELF DISK MEM 'LINE;LINE;...' 'TEXT;TEXT;...' [TIMEOUT]
      boots ELF as process 1 with DISK (raw, virtio) and MEM of memory (QEMU -m, e.g. 256M),
      without a display; sends each LINE on the console once the banner is out; passes if the
      nucleus halts with status 0 and every TEXT was printed. Prints the seconds from QEMU's start
      to the nucleus's first line, to the banner ("rattle image: ..."), and to the halt.
Runs under the machine-wide QEMU lock (tests/qemulock.py)."""
import os, subprocess, sys, time
sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import qemulock


def main():
    elf, disk, mem, lines, texts = sys.argv[1:6]
    timeout = float(sys.argv[6]) if len(sys.argv) > 6 else 900
    qemulock.hold()
    cmd = ["qemu-system-x86_64", "-cpu", "max", "-smp", "1", "-m", mem, "-display", "none",
           "-serial", "stdio", "-no-reboot", "-nic", "none", "-vga", "none",
           "-device", "isa-debug-exit,iobase=0xf4,iosize=4",
           "-drive", "file=%s,format=raw,if=none,id=d0" % disk,
           "-device", "virtio-blk-pci,drive=d0,disable-modern=on",
           "-kernel", "build/nucleus.elf", "-initrd", elf]
    start = time.time()
    q = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                         pass_fds=qemulock.pass_fds())
    log, first, banner, halt = b"", None, None, None
    try:
        while True:
            if time.time() - start > timeout:
                print("FAIL: timed out")
                break
            line = q.stdout.readline()
            if not line:
                break
            now = time.time() - start
            log += line
            if first is None:
                first = now
            if banner is None and b"rattle image:" in line:
                banner = now
                for l in lines.split(";"):
                    if l:
                        q.stdin.write(l.encode() + b"\n")
                q.stdin.flush()
            if line.startswith(b"[nucleus] halt"):
                halt = now
                break
    finally:
        q.kill()
        q.wait()
    text = log.decode("utf-8", "replace")
    open("build/bigboot.log", "w").write(text)
    ok = halt is not None and "[nucleus] halt: status 0" in text
    for t in texts.split(";"):
        if t and t not in text:
            print("  missing: %s" % t)
            ok = False
    def f(x):
        return "-" if x is None else "%.1f" % x
    print("%s %s: nucleus %s s, banner %s s, halt %s s (log: build/bigboot.log)" %
          ("PASS" if ok else "FAIL", os.path.basename(elf), f(first), f(banner), f(halt)))
    for l in text.splitlines():
        if l.startswith("[nucleus] memory") or l.startswith("rattle image"):
            print("  " + l)
    sys.exit(0 if ok else 1)


main()
