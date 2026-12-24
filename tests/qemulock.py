"""The machine-wide QEMU lock (tests/qlock.sh) and free host ports, for the Python rigs.

  hold()        take the lock (flock on RATTLE_QEMU_LOCK, default /tmp/rattle-os-qemu.lock) for
                the rest of this process, unless an ancestor holds it (RATTLE_QEMU_LOCKED=1); sets
                RATTLE_QEMU_LOCKED=1 so children don't take it again. Call it before starting QEMU
                and before any timer that should count only while the lock is held.
  pass_fds()    the lock's fd as a tuple for subprocess.Popen(pass_fds=...) (ours, or fd 9 when
                tests/qlock.sh holds it for us), so that a QEMU that outlives its rig (the rig
                killed) keeps the lock until QEMU too has exited.
  tcp_listener(port=0)  a listening TCP socket on 127.0.0.1 at a free port: (socket, port)
  closed_port() a TCP socket bound to a free port on 127.0.0.1 but not listening (connections to
                it are refused while it is held): (socket, port)
"""
import fcntl, os, socket, sys

LOCK = os.environ.get("RATTLE_QEMU_LOCK", "/tmp/rattle-os-qemu.lock")
_fd = None


def hold():
    global _fd
    if _fd is not None or os.environ.get("RATTLE_QEMU_LOCKED"):
        return
    fd = os.open(LOCK, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o666)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        sys.stderr.write("qemulock: waiting for %s (%s)\n" % (LOCK, " ".join(sys.argv)))
        sys.stderr.flush()
        fcntl.flock(fd, fcntl.LOCK_EX)
    _fd = fd
    os.environ["RATTLE_QEMU_LOCKED"] = "1"


def pass_fds():
    if _fd is not None:
        return (_fd,)
    if os.environ.get("RATTLE_QEMU_LOCKED"):   # held by tests/qlock.sh above us, on fd 9
        try:
            os.fstat(9)
            return (9,)
        except OSError:
            pass
    return ()


def tcp_listener(port=0):
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    s.bind(("127.0.0.1", port))
    s.listen(8)
    return s, s.getsockname()[1]


def closed_port():
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.bind(("127.0.0.1", 0))
    return s, s.getsockname()[1]
