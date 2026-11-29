"""Listen on 433.92 MHz for a few seconds and save what was heard. Receives only."""
import sys, time, json
from cc1101 import CC1101

secs = float(sys.argv[1]) if len(sys.argv) > 1 else 6
out = sys.argv[2] if len(sys.argv) > 2 else "capture.bin"
c = CC1101()
c.reset()
c.setup_ook(9, 147)            # 19986 bits a second: one sample every 50 microseconds
c.strobe(0x3A)                 # flush RX
c.strobe(0x34)                 # RX
time.sleep(0.01)
buf = bytearray(); rssi = []; over = 0; fh = open(out, "wb"); total = 0
t0 = time.monotonic(); nxt = 0
while time.monotonic() - t0 < secs:
    n = c.status(0x3B)
    if n & 0x80:
        over += 1; c.idle(); c.strobe(0x3A); c.strobe(0x34); continue
    if n > 1:
        d = c.x([0xFF] + [0] * (n - 1))[1:]; fh.write(d); fh.flush(); total += len(d)
    if time.monotonic() - t0 >= nxt:
        rssi.append(round(c.rssi_dbm(), 1)); nxt += 0.05
    time.sleep(0.002)
c.idle()
fh.close()
json.dump(rssi, open(out + ".rssi", "w"))
print(f"{total} bytes in {secs:.0f} s ({total*8/secs:.0f} bits/s), overflows {over}")
print(f"signal strength dBm: min {min(rssi)} max {max(rssi)} avg {sum(rssi)/len(rssi):.1f}")
