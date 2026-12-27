"""Cross-checks the Rattle demo against the Python model, pixel for pixel.

    python3 check.py DEMO_BINARY OUT_DIR [FIRST_SEED [COUNT]]

For each seed it runs `DEMO_BINARY OUT_DIR/seed-N.ppm N` (a random page laid out and painted by
boxes) and compares the file with the model's picture of the same page. It prints the seeds that
differ, with the first differing pixel (keeping their files; the others are removed), and exits
1 if any does.
"""

import os
import subprocess
import sys

import model


def main():
    binary, out = sys.argv[1], sys.argv[2]
    first = int(sys.argv[3]) if len(sys.argv) > 3 else 1
    count = int(sys.argv[4]) if len(sys.argv) > 4 else 40
    os.makedirs(out, exist_ok=True)
    bad = 0
    frags = 0
    for seed in range(first, first + count):
        path = os.path.join(out, 'seed-%d.ppm' % seed)
        subprocess.run([binary, path, str(seed)], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        got = open(path, 'rb').read()
        want, l = model.render_seed(seed)
        frags += len(l.frags)
        if got != want:
            bad += 1
            hdr = len(b'P6\n800 1000\n255\n')
            i = next((k for k in range(min(len(got), len(want))) if got[k] != want[k]), None)
            where = '' if i is None or i < hdr else ' first at pixel (%d, %d)' % (((i - hdr) // 3) % 800, ((i - hdr) // 3) // 800)
            print('seed %d differs%s' % (seed, where))
        else:
            os.remove(path)
    print('%d pages, %d frags, %d differ' % (count, frags, bad))
    sys.exit(1 if bad else 0)


if __name__ == '__main__':
    main()
