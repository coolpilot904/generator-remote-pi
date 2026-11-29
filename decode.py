"""Find repeated EV1527 style frames in a capture made by listen.py."""
import sys, collections, statistics

US = 1e6 / 19986
raw = open(sys.argv[1] if len(sys.argv) > 1 else "capture.bin", "rb").read()
bits = []
for b in raw:
    for i in range(7, -1, -1):
        bits.append((b >> i) & 1)
runs = []
for b in bits:
    if runs and runs[-1][0] == b:
        runs[-1][1] += 1
    else:
        runs.append([b, 1])
GAP = int(4000 / US)                                   # a low longer than 4 ms ends a frame
frames, cur, pos, when = [], [], 0, {}
for lv, n in runs:
    pos += n
    if lv == 0 and n >= GAP:
        if cur:
            frames.append((cur, n, pos))
        cur = []
    else:
        cur.append((lv, n))
codes = collections.Counter(); shorts, longs, gaps = [], [], []
for f, gap, at in frames:
    if len(f) != 49 or f[0][0] != 1:
        continue
    code = 0
    for i in range(24):
        hi, lo = f[2 * i][1], f[2 * i + 1][1]
        code = (code << 1) | (1 if hi > lo else 0)
        (longs if hi > lo else shorts).append(hi); (shorts if hi > lo else longs).append(lo)
    codes[code] += 1; gaps.append(gap); when.setdefault(code, [at, at])[1] = at
print(f"{len(bits)} samples, {len(frames)} bursts, {sum(codes.values())} look like 24 bit frames")
hist = collections.Counter(len(f) for f, _, _ in frames)
print("burst sizes (runs: how many):", sorted(hist.items(), key=lambda kv: -kv[1])[:8])
for code, n in codes.most_common(6):
    print(f"  code {code:06X}  id {code >> 4:05X}  button bits {code & 15:04b}  seen {n} times, from {when[code][0]*US/1e6:.1f} s to {when[code][1]*US/1e6:.1f} s")
if shorts:
    print(f"short {statistics.median(shorts)*US:.0f} us, long {statistics.median(longs)*US:.0f} us, "
          f"gap {statistics.median(gaps)*US:.0f} us")
