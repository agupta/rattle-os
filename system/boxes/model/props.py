"""Checks wave 65's flex theorems on the model's random pages (no binary needed).

    python3 props.py [FIRST_SEED [COUNT]]

For every flex container laid out: each item's used main size between its min and max main size
(`minmax`, proved: fx_resolve's clause `clamped`); the items in `order` order (`order`); on each
line, consecutive items' margin boxes do not overlap on the main axis (`overlap`), in reverse
directions mirrored; the lines' cross positions do not overlap (`lines`); and the line's outer sizes
and gaps sum to the inner main size when the line flexes (free space not 0, the flex factors
summing to at least 1) and no item is clamped (each strictly between its min and max, or inflexible
at its base size) (`sum`). Prints the counts and exits 1 on a violation.
"""
import sys

import model


def main():
    first = int(sys.argv[1]) if len(sys.argv) > 1 else 2000000
    count = int(sys.argv[2]) if len(sys.argv) > 2 else 200
    model.PROPS = {k: 0 for n in ('minmax', 'order', 'overlap', 'lines', 'sum') for k in (n, 'bad_' + n)}
    for seed in range(first, first + count):
        model.layout_full(model.random_page(seed), 800, 1000, model.Style(1))
    print(' '.join('%s=%d' % kv for kv in sorted(model.PROPS.items())))
    sys.exit(1 if any(v for k, v in model.PROPS.items() if k.startswith('bad_')) else 0)


if __name__ == '__main__':
    main()
