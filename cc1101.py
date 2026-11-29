"""Small CC1101 driver over /dev/spidev0.0, pure Python (no spidev module needed)."""
import ctypes, fcntl, os, time

_MSG1 = 0x40206B00


class _X(ctypes.Structure):
    _fields_ = [("tx", ctypes.c_uint64), ("rx", ctypes.c_uint64), ("len", ctypes.c_uint32),
                ("speed", ctypes.c_uint32), ("delay", ctypes.c_uint16), ("bits", ctypes.c_uint8),
                ("cs_change", ctypes.c_uint8), ("txn", ctypes.c_uint8), ("rxn", ctypes.c_uint8),
                ("wd", ctypes.c_uint8), ("pad", ctypes.c_uint8)]


class CC1101:
    def __init__(self, dev="/dev/spidev0.0", speed=1000000):
        self.fd = os.open(dev, os.O_RDWR)
        self.speed = speed

    def x(self, data):
        tx = ctypes.create_string_buffer(bytes(data), len(data))
        rx = ctypes.create_string_buffer(len(data))
        fcntl.ioctl(self.fd, _MSG1, _X(ctypes.addressof(tx), ctypes.addressof(rx), len(data),
                                       self.speed, 0, 8, 0, 0, 0, 0, 0))
        return rx.raw

    def strobe(self, s):
        return self.x([s])[0]

    def w(self, reg, val):
        self.x([reg, val])

    def r(self, reg):
        return self.x([reg | 0x80, 0])[1]

    def status(self, reg):
        return self.x([reg | 0xC0, 0])[1]

    def reset(self):
        self.strobe(0x30)
        time.sleep(0.05)
        if self.status(0x31) not in (0x04, 0x14, 0x17):
            raise RuntimeError("no CC1101 answered")

    def idle(self):
        self.strobe(0x36)

    def rssi_dbm(self):
        v = self.status(0x34)
        return (v - 256 if v >= 128 else v) / 2 - 74

    def setup_ook(self, baud_e, baud_m):
        """433.92 MHz, OOK, no sync word, endless packet. Bits are clocked at the given rate."""
        for reg, val in (
            (0x02, 0x2E), (0x03, 0x47),
            (0x06, 0xFF), (0x07, 0x00), (0x08, 0x02),
            (0x0B, 0x06), (0x0C, 0x00),
            (0x0D, 0x10), (0x0E, 0xB0), (0x0F, 0x71),          # 433.92 MHz on a 26 MHz crystal
            (0x10, 0x50 | baud_e), (0x11, baud_m),             # 325 kHz filter, bit rate
            (0x12, 0x30), (0x13, 0x00), (0x14, 0xF8),          # OOK, no sync, no preamble
            (0x17, 0x30), (0x18, 0x18),
            (0x19, 0x14), (0x1A, 0x6C),
            (0x1B, 0x03), (0x1C, 0x00), (0x1D, 0x91),
            (0x21, 0xB6), (0x22, 0x11),
            (0x23, 0xE9), (0x24, 0x2A), (0x25, 0x00), (0x26, 0x1F),
            (0x2C, 0x81), (0x2D, 0x35), (0x2E, 0x09),
        ):
            self.w(reg, val)
