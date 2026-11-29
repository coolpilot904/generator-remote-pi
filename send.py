"""Send the remote's ON or OFF code from fob.json. THIS TRANSMITS: 'on' held 3 s cranks the generator.
usage: send.py on|off [seconds]"""
import sys, json, os, time
from cc1101 import CC1101

here = os.path.dirname(os.path.abspath(__file__))
fob = json.load(open(os.path.join(here, "fob.json")))
which = sys.argv[1]
secs = float(sys.argv[2]) if len(sys.argv) > 2 else 3.0
code = int(fob[which], 16)

bits = "1" + "0" * 31                                   # sync
for i in range(23, -1, -1):
    bits += "1110" if (code >> i) & 1 else "1000"
frame = bytes(int(bits[i:i + 8], 2) for i in range(0, 128, 8))
n = max(1, round(secs / 0.040))
data = frame * n + b"\x80\x00\x00\x00"

c = CC1101()
c.reset()
c.setup_ook(7, 0x02)                                    # 3199 bits a second: one bit = one 313 us unit
c.x([0x3E | 0x40, 0x00, 0xC0])                          # power table: off, full
c.idle(); c.strobe(0x3B)                                # flush TX
pos = 48
c.x([0x3F | 0x40] + list(data[:pos]))
c.strobe(0x35)                                          # TX
t0 = time.monotonic()
while pos < len(data):
    free = 60 - (c.status(0x3A) & 0x7F)
    if free > 8:
        chunk = data[pos:pos + free]
        c.x([0x3F | 0x40] + list(chunk)); pos += len(chunk)
    time.sleep(0.005)
while (c.status(0x3A) & 0x7F) and time.monotonic() - t0 < secs + 2:
    time.sleep(0.005)
c.idle(); c.strobe(0x3B)
print(f"sent {which} ({fob[which]}) {n} times in {time.monotonic() - t0:.2f} s")
