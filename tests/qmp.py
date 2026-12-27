#!/usr/bin/env python3
"""Drive a running QEMU from a FEED command (tests/run.sh) over QMP.

  qmp.py wait LOG TEXT [N]      wait (up to 60 s) until the serial log LOG has TEXT (N times, default 1)
  qmp.py dump SOCKET FILE       QMP screendump of the display to FILE (PPM)
  qmp.py keys SOCKET KEY...     QMP send-key, one key (press and release) at a time; KEY may
                                be a chord such as shift-h (the keys pressed in order, then
                                released)
  qmp.py mouse SOCKET           QMP input-send-event: move by (+10, +5), press and release left
  qmp.py move SOCKET DX DY      QMP input-send-event: move the mouse by (DX, DY), in steps of at
                                most 100 on each axis
  qmp.py click SOCKET           QMP input-send-event: press and release the left button
  qmp.py dclick SOCKET          QMP input-send-event: a double click (two clicks 50 ms apart)
  qmp.py hmp SOCKET CMD...      QMP human-monitor-command, each CMD a monitor line (such as
                                "mouse_move 0 0 1": the wheel turned one step), 0.3 s apart
  qmp.py wheel SOCKET DZ        QMP input-send-event: the wheel turned DZ steps (positive:
                                down, towards the end of a page), one press and release each
  qmp.py dblclick SOCKET        (wave 67) two clicks of the left button, 0.1 s apart
  qmp.py middle SOCKET          (wave 67) a click of the middle button
  qmp.py press SOCKET           QMP input-send-event: press the left button (and hold it)
  qmp.py release SOCKET         QMP input-send-event: release the left button

Writes nothing to stdout, which is the guest's console input.
"""
import json
import os
import socket
import sys
import time


def qmp(path, commands, pause=0.3):
    for _ in range(100):                     # QEMU may not have made the socket yet
        try:
            s = socket.socket(socket.AF_UNIX)
            s.connect(path)
            break
        except OSError:
            time.sleep(0.1)
    else:
        sys.exit("qmp.py: no socket " + path)
    f = s.makefile("rw")
    f.readline()                             # greeting
    for cmd in [{"execute": "qmp_capabilities"}] + commands:
        f.write(json.dumps(cmd) + "\n")
        f.flush()
        while True:
            r = json.loads(f.readline())
            if "return" in r:
                break
            if "error" in r:
                sys.exit("qmp.py: %s: %s" % (cmd["execute"], r["error"]))
        if cmd["execute"] in ("send-key", "input-send-event", "human-monitor-command"):
            # past the hold time, so keys arrive in order; and (wave 74) so the guest drains the
            # PS/2 mouse's 16-byte queue between monitor commands: QEMU drops a packet that does
            # not fit (three wheel commands make 5 packets of 4 bytes)
            time.sleep(pause)
    s.close()


what = sys.argv[1]
if what == "wait":
    for _ in range(600):
        n = int(sys.argv[4]) if len(sys.argv) > 4 else 1
        if os.path.exists(sys.argv[2]) and open(sys.argv[2], errors="replace").read().count(sys.argv[3]) >= n:
            break
        time.sleep(0.1)
    else:
        sys.exit("qmp.py: %r never appeared" % sys.argv[3])
elif what == "dump":
    qmp(sys.argv[2], [{"execute": "screendump", "arguments": {"filename": os.path.abspath(sys.argv[3])}}])
elif what == "keys":
    chord = lambda k: [{"type": "qcode", "data": c} for c in (k.split("-") if "-" in k[1:] else [k])]
    qmp(sys.argv[2], [{"execute": "send-key", "arguments": {"keys": chord(k)}} for k in sys.argv[3:]])
elif what == "mouse":
    ev = lambda *es: {"execute": "input-send-event", "arguments": {"events": list(es)}}
    qmp(sys.argv[2], [ev({"type": "rel", "data": {"axis": "x", "value": 10}},
                         {"type": "rel", "data": {"axis": "y", "value": 5}}),
                      ev({"type": "btn", "data": {"down": True, "button": "left"}}),
                      ev({"type": "btn", "data": {"down": False, "button": "left"}})])
elif what == "move":
    dx, dy, steps = int(sys.argv[3]), int(sys.argv[4]), []
    while dx or dy:
        sx, sy = max(-100, min(100, dx)), max(-100, min(100, dy))
        steps.append({"execute": "input-send-event", "arguments": {"events": [
            {"type": "rel", "data": {"axis": "x", "value": sx}}, {"type": "rel", "data": {"axis": "y", "value": sy}}]}})
        dx, dy = dx - sx, dy - sy
    qmp(sys.argv[2], steps)
elif what == "click":
    ev = lambda down: {"execute": "input-send-event", "arguments": {"events": [
        {"type": "btn", "data": {"down": down, "button": "left"}}]}}
    qmp(sys.argv[2], [ev(True), ev(False)])
elif what == "dclick":
    # A double click: two clicks 50 ms apart (far quicker than the 0.3 s between other events).
    ev = lambda down: {"execute": "input-send-event", "arguments": {"events": [
        {"type": "btn", "data": {"down": down, "button": "left"}}]}}
    qmp(sys.argv[2], [ev(True), ev(False), ev(True), ev(False)], pause=0.05)
    time.sleep(0.3)
elif what == "hmp":
    qmp(sys.argv[2], [{"execute": "human-monitor-command", "arguments": {"command-line": c}} for c in sys.argv[3:]])
    time.sleep(0.3)
elif what == "wheel":
    dz = int(sys.argv[3])
    b = "wheel-down" if dz > 0 else "wheel-up"
    ev = lambda down: {"execute": "input-send-event", "arguments": {"events": [
        {"type": "btn", "data": {"down": down, "button": b}}]}}
    qmp(sys.argv[2], [e for _ in range(abs(dz)) for e in (ev(True), ev(False))], pause=0.1)
    time.sleep(0.2)
elif what in ("dblclick", "middle"):
    # (Wave 67) two clicks of the left button 0.1 s apart; or one click of the middle button
    b = "middle" if what == "middle" else "left"
    ev = lambda down: {"execute": "input-send-event", "arguments": {"events": [
        {"type": "btn", "data": {"down": down, "button": b}}]}}
    qmp(sys.argv[2], [ev(True), ev(False)] * (2 if what == "dblclick" else 1), pause=0.1)
    time.sleep(0.2)
elif what in ("press", "release"):
    qmp(sys.argv[2], [{"execute": "input-send-event", "arguments": {"events": [
        {"type": "btn", "data": {"down": what == "press", "button": "left"}}]}}])
