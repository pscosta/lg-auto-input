"""Small AEON R2 routines for the input event in this exact LG image.
The instruction addresses, port IDs, offsets and call conventions are board specific.
"""

from .checks import require

POLL = 0x202800
GATE = 0x2022B1
CALLS = {0x2479AF: (0x24733A, POLL), 0x2482B1: (0x23830E, GATE)}
SENSE = 0x13  # bits 0, 1, 4
HOLD = 48  # LG tUiPath polls (nominally 50 milliseconds each)
RESET = 90  # clear settling state only after sustained video, about 4.55 seconds
GRACE = 5  # additional 49-poll periods when acquiring a new picture


def jal(pc, target):
    delta = target - pc
    require(-0x1000000 <= delta < 0x1000000, "Call outside the AEON displacement range")
    return (0xE4000000 | ((delta & 0x1FFFFFF) << 1)).to_bytes(4, "big")


class Routine:
    def __init__(self, base):
        self.base = base
        self.buf = bytearray()
        self.labels = {}
        self.fix = []

    def pc(self):
        return self.base + len(self.buf)

    def mark(self, label):
        require(label not in self.labels, "Duplicate label")
        self.labels[label] = self.pc()

    def put(self, n, i):
        self.buf += i.to_bytes(n, "big")

    def alu(self, op, d, a, b):
        self.put(3, op | (d << 13) | (a << 8) | (b << 3))

    def i3(self, op, d, a, i):
        self.put(3, op | (d << 13) | (a << 8) | (i & 255))

    def i4(self, op, d, a, i):
        self.put(4, op | (d << 21) | (a << 16) | (i & 65535))

    def mov(self, d, a):
        self.put(2, 0x8800 | (d << 5) | a)

    def val(self, d, v):
        self.i3(0x500000, d, 0, v)

    def hi(self, d, v):
        self.put(4, 0xC0000001 | (d << 21) | (v << 5))

    def call(self, n):
        self.buf += jal(self.pc(), n)

    def save(self, regs):
        require(len(regs) * 4 <= 124, "Stack frame too large")
        self.i3(0x1C0000, 1, 1, -len(regs) * 4)
        for i, k in enumerate(regs):
            self.i3(0x0C0000, k, 1, i * 4)

    def restore(self, regs):
        for i, k in reversed(list(enumerate(regs))):
            self.i3(0x0C0002, k, 1, i * 4)
        self.i3(0x1C0000, 1, 1, len(regs) * 4)
        self.put(2, 0x8529)

    def branch(self, op, r, v, label):
        require(-16 <= v <= 15, "Comparison immediate does not fit")
        self.fix.append((self.pc(), label))
        self.i4(op, r, v & 31, 0)

    def eq(self, r, v, label):
        self.branch(0xD0000002, r, v, label)

    def ne(self, r, v, label):
        self.branch(0xD0000006, r, v, label)

    def goto(self, label):
        self.eq(0, 0, label)

    def finish(self):
        for addr, label in self.fix:
            delta = self.labels[label] - addr
            require(-4096 <= delta <= 4095, "Branch outside range")
            n = addr - self.base
            code = int.from_bytes(self.buf[n : n + 4], "big")
            self.buf[n : n + 4] = (code | ((delta & 8191) << 3)).to_bytes(4, "big")
        return bytes(self.buf)


def decision():
    # r1 on entry still points to the LG event handler's stack frame.
    # Preserve the original decision for factory use, PBP, and unsupported IDs.
    a = Routine(GATE)
    regs = [9, 10]
    a.save(regs)
    a.call(0x23830E)
    a.ne(3, 0, "return")
    a.call(0x246F79)
    a.ne(3, 0, "default")
    a.i3(0x0C0002, 3, 1, 0x1C + 8)  # chosen connector ID
    a.eq(3, 0, "lookup")
    a.eq(3, 1, "lookup")
    a.ne(3, 4, "default")
    a.mark("lookup")
    a.i3(0x1C0000, 4, 1, 4 + 8)  # caller already reserved a 20-byte descriptor
    a.call(0x24743B)  # require a real entry in this board's table
    a.eq(3, 0, "return")
    # Only begin the settling allowance when the stock UI has accepted a
    # different, real input. Never touch the factory-mode flag.
    a.hi(6, 0x38)
    a.i4(0xE8000001, 7, 6, 0xA05A)
    a.i4(0xC4000000, 7, 7, 0xFF1F)
    a.i3(0x500000, 7, 7, GRACE << 5)
    a.i4(0xEC000003, 7, 6, 0xA058)
    a.hi(6, 0x3C)
    a.i4(0xEC000001, 0, 6, 0xA938)
    a.goto("return")
    a.mark("default")
    a.val(3, 0)
    a.mark("return")
    a.restore(regs)
    return a


def events():
    # Preserve the original 15-input cable detector. Only that detector uses
    # 0x37a05a. Its implemented GPIO bits are 0,1,4,8,9. The three unused
    # bits 10,11,14 retain the already-tried inputs across no-signal polls.
    # Bits 5,6,7 count the remaining periods for an accepted new connector.
    a = Routine(POLL)
    regs = [9, 10, 11, 12, 13, 14, 15]
    a.save(regs)
    a.mov(10, 3)
    a.hi(13, 0x38)
    a.hi(14, 0x3C)
    a.i4(0xE8000001, 11, 13, 0xA05A)  # original mask, including initial 0xffff
    a.call(0x24733A)
    a.mov(12, 3)
    a.i4(0xE8000001, 15, 13, 0xA05A)  # new GPIO mask
    a.call(0x246F79)
    a.ne(3, 0, "return")  # no automatic search in PBP
    a.call(0x23830E)
    a.ne(3, 0, "return")  # preserve factory operation
    a.i4(0xC8000000, 7, 0, 65535)
    a.alu(0x440006, 7, 11, 7)
    a.eq(7, 0, "return")  # first baseline
    a.i4(0xC4000000, 11, 11, 0x4CE0)  # tried set and remaining allowance
    a.i4(0xEC000002, 6, 13, 0xA054)  # last LG state
    a.i4(0xE8000001, 7, 14, 0xA938)
    a.ne(6, 4, "arrivals")
    a.val(5, RESET)
    a.branch(0xD4000001, 7, 5, "arrivals")
    # A stable picture ends settling. A new cable can now take priority.
    a.eq(12, 0, "return")
    a.goto("edge")
    a.mark("arrivals")
    a.eq(12, 0, "status")
    a.i3(0x540000, 5, 11, 0xE0)
    a.eq(5, 0, "edge")
    # While the chosen cable is still connected, ignore a second arrival
    # as the two HDMI endpoints renegotiate. A physical removal wins.
    a.val(3, 0)
    a.call(0x246CA5)
    a.val(7, 1)
    a.alu(0x4C0004, 7, 7, 3)
    a.alu(0x440004, 7, 7, 15)
    a.eq(7, 0, "edge")
    a.val(12, 0)
    a.i3(0x0C0001, 15, 10, 0)
    a.i4(0xEC000002, 6, 13, 0xA054)
    a.i4(0xE8000001, 7, 14, 0xA938)
    a.mark("status")
    a.eq(6, 1, "lost")
    a.ne(6, 3, "retain")
    a.mark("lost")
    a.val(5, HOLD)
    a.branch(0xD4000001, 7, 5, "retain")
    a.val(3, 0)
    a.call(0x246CA5)
    a.eq(3, 0, "known")
    a.eq(3, 1, "known")
    a.ne(3, 4, "retain")
    a.mark("known")
    a.val(7, 1)
    a.alu(0x4C0004, 7, 7, 3)
    a.i3(0x540000, 5, 11, 0xE0)
    a.eq(5, 0, "scan")
    a.alu(0x440004, 5, 15, 7)
    a.eq(5, 0, "scan")
    a.i3(0x1C0000, 11, 11, -32)
    a.i4(0xEC000001, 0, 14, 0xA938)
    a.goto("retain")
    a.mark("scan")
    a.alu(0x4C0001, 11, 11, 10)
    a.alu(0x440005, 11, 11, 7)
    a.val(5, SENSE)
    a.alu(0x440006, 5, 5, 11)
    a.alu(0x440004, 5, 5, 15)
    a.eq(5, 0, "save_tried")  # no untried connected input, allow stock standby
    a.call(0x23BA26)  # fresh status check immediately before proposing a change
    a.eq(3, 1, "switch")
    a.ne(3, 3, "save_tried")
    a.mark("switch")
    a.val(5, SENSE)
    a.alu(0x440006, 5, 5, 11)
    a.alu(0x440004, 5, 5, 15)
    a.alu(0x400005, 7, 0, 5)
    a.alu(0x440004, 7, 7, 5)  # first candidate
    a.i3(0x0C0001, 7, 10, 0)
    a.val(12, 1)
    a.i4(0xEC000001, 0, 14, 0xA938)  # give the new receiver time
    a.mark("save_tried")
    a.alu(0x4C0000, 11, 11, 10)
    a.mark("retain")
    a.alu(0x440005, 7, 11, 15)
    a.i4(0xEC000003, 7, 13, 0xA058)
    a.goto("return")
    a.mark("edge")
    a.i4(0xEC000001, 0, 14, 0xA938)  # a newly attached cable starts a fresh search
    a.mark("return")
    a.mov(3, 12)
    a.restore(regs)
    return a


def fragments():
    return {f.base: f.finish() for f in (decision(), events())}
