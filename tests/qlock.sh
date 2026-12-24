#!/bin/sh
# usage: qlock.sh COMMAND...
# Runs COMMAND holding the machine-wide QEMU lock, so that QEMU runs from different worktrees on this
# machine queue instead of overlapping (memory) or racing for host resources. The lock is flock(2)
# on RATTLE_QEMU_LOCK (default /tmp/rattle-os-qemu.lock, outside every worktree), taken on fd 9,
# which COMMAND and everything it starts inherit: the lock is free again once all of them have
# exited, however they end (killed included). COMMAND starts only once the lock is held, so a
# `timeout` inside COMMAND counts from then. Nested use does not deadlock: the holder exports
# RATTLE_QEMU_LOCKED=1, and qlock.sh (and tests/run.sh, tests/qemulock.py) under it just run.
if [ -n "$RATTLE_QEMU_LOCKED" ]; then exec "$@"; fi
lock=${RATTLE_QEMU_LOCK:-/tmp/rattle-os-qemu.lock}
exec 9>>"$lock" || exit 125
if ! flock -n 9; then
    echo "qlock: waiting for $lock ($*)" >&2
    flock 9 || exit 125
fi
RATTLE_QEMU_LOCKED=1 exec "$@"
