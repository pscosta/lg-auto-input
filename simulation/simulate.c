/* Offline AEON instruction tests. No device I/O. With MODEL_UI the
   interpreter runs the new instructions against synthetic UI helpers.
   Otherwise it also executes the original event and descriptor paths. */
#ifdef NDEBUG
#error These tests require assertions.
#endif
#include <stdio.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <assert.h>
typedef uint32_t word;
typedef unsigned char u8;
static u8 m[0x400000];
enum {
    SP = 0x3f8000,
    PREV = 0x37a05a,
    TIMER = 0x3ba938,
    STATUS = 0x37a054,
    DESC = 0x3ba93c,
    SWITCH = 0x247f5d
};
static word pc, tests, current, gpio, fresh, split, factory, osd, supported, steps;
static word sx(word n, int b) {
    word h = 1u << (b - 1);
    return ((n & ((h << 1) - 1)) ^ h) - h;
}
static word load(word p, int len) {
    word n = 0;
    assert(p < sizeof(m) - 4 && p % len == 0);
    for (int i = 0; i < len; i++)
        n |= ((word)m[p + i] << (i * 8));
    return n;
}
static void put(word p, int len, word v) {
    assert(p <= sizeof(m) - 4 && p % len == 0);
    assert((SP - 256 <= p && p + len <= SP) || (p == PREV && len == 2) ||
           (p == TIMER && len == 2) || (p == STATUS && len == 4) ||
           (DESC <= p && p + len <= DESC + 300));
    for (int i = 0; i < len; i++)
        m[p + i] = (u8)(v >> (i * 8));
}
static void fail(void) {
    fprintf(stderr, "unexpected instruction %06x bytes %02x%02x%02x%02x\n", pc, m[pc], m[pc + 1],
            m[pc + 2], m[pc + 3]);
    abort();
}
static int run(void) {
    word r[32], flag = 0;
    memset(m + SP - 256, 0xcd, 256);
    for (word i = 0; i < 32; i++)
        r[i] = i * 0x1234567;
    r[1] = SP;
    pc = 0x24811b;
    unsigned gpio_reads = 0;
    for (int j = 0; j < 1800; j++) {
        steps++;
        assert(r[0] == 0 && pc < 0x282000 && pc >= 0x200000 && r[1] >= SP - 256 && r[1] <= SP);
        if (pc == 0x2479b3) {
            assert(r[1] == SP - 104 && r[9] == pc && r[10] == SP - 16);
            for (word k = 11; k <= 15; k++)
                assert(r[k] == k * 0x1234567);
            assert(gpio_reads == 15);
        }
        if (pc == 0x2482b5) {
            assert(r[1] == SP - 52 && r[9] == pc);
        }
        if (pc == 0x2479d5 || pc == 0x2483de || pc == 0x24838a || pc == 0x248456)
            return -1;
#ifdef MODEL_UI
        /* Model the surrounding LG dispatcher in a zero-filled address space.
           Both calls and the extension routines execute in the interpreter. */
        switch (pc) {
        case 0x24811b:
            r[1] = SP - 104;
            r[10] = SP - 16;
            r[3] = SP - 14;
            pc = 0x2479af;
            continue;
        case 0x24733a: {
            word old = load(PREV, 2);
            word edges = old == 0xffff ? 0 : gpio & ~old;
            gpio_reads = 15;
            put(PREV, 2, gpio);
            put(r[3], 2, edges ? edges : gpio);
            r[3] = !!edges;
            pc = r[9];
            continue;
        }
        case 0x2479b3: {
            if (!r[3] || split)
                return -1;
            word candidates = load(SP - 14, 2), chosen = 0;
            for (word i = 0; i < 15; i++)
                if (candidates & (1u << i))
                    chosen = i;
            if (chosen == current)
                return -1;
            r[1] = SP - 52;
            put(SP - 24, 4, chosen);
            pc = 0x2482b1;
            continue;
        }
        case 0x24743b: {
            assert(r[4] == SP - 48);
            word chosen = r[3];
            assert(chosen < 15);
            r[3] = !!(supported & (1u << chosen));
            if (r[3])
                put(SP - 32, 4, chosen);
            pc = r[9];
            continue;
        }
        case 0x2482b5:
            return r[3] ? (int)load(SP - 32, 4) : -1;
        }
#endif
        switch (pc) {
        case 0x23ba16:
            assert(r[3] == gpio_reads++);
            r[3] = (gpio >> r[3]) & 1;
            pc = r[9];
            continue;
        case 0x246f79:
            r[3] = split;
            pc = r[9];
            continue;
        case 0x23830e:
            r[3] = factory;
            pc = r[9];
            continue;
        case 0x23ba26:
            r[3] = fresh;
            pc = r[9];
            continue;
        case 0x246ca5:
            assert(r[3] <= 1);
            r[3] = r[3] ? 4 : current;
            pc = r[9];
            continue;
        case 0x24c890:
            r[3] = osd;
            pc = r[9];
            continue;
        case 0x24ce67:
            r[3] = 0x1234;
            pc = r[9];
            continue;
        case 0x2764b6:
            assert(r[3] == SP - 48 && r[5] == 20 && r[4] >= DESC && r[4] + 20 <= DESC + 300);
            memcpy(m + r[3], m + r[4], r[5]);
            pc = r[9];
            continue;
        case SWITCH:
            assert(!split && r[3] == 0 && r[4] == SP - 48 && r[5] == 1);
            return (int)load(r[4] + 16, 4);
        }
        word b = m[pc], x = (b << 8) | m[pc + 1], k = 0, d, a, f, l, t, z, q;
        if (b >= 128 && b < 192) {
            d = x >> 5 & 31;
            a = x & 31;
            k = 2;
            switch (b >> 2) {
            case 0x21:
                assert(a == 9);
                pc = r[d];
                continue;
            case 0x22:
                r[d] = r[a];
                break;
            case 0x23:
                r[d] += r[a];
                break;
            case 0x24:
                k = sx(x, 10);
                break;
            case 0x26:
                r[d] = sx(x, 5);
                break;
            case 0x27:
                r[d] += sx(x, 5);
                break;
            default:
                fail();
            }
        } else if (b < 128) {
            x = (x << 8) | m[pc + 2];
            d = x >> 13 & 31;
            a = x >> 8 & 31;
            f = x >> 3 & 31;
            l = x & 7;
            t = x & 255;
            k = 3;
            switch (b >> 2) {
            case 2:
                assert(t & 1);
                r[d] = load(r[a] + (t & 254), 2);
                break;
            case 3:
                if ((t & 3) == 2)
                    r[d] = load(r[a] + (t & 252), 4);
                else if ((t & 3) == 0)
                    put(r[a] + t, 4, r[d]);
                else
                    put(r[a] + (t & 254), 2, r[d]);
                break;
            case 4:
                r[d] = load(r[a] + t, 1);
                break;
            case 6:
                put(r[a] + t, 1, r[d]);
                break;
            case 7:
                r[d] = r[a] + sx(t, 8);
                break;
            case 8:
                if (x & 1) {
                    if (flag == ((x & 3) == 1))
                        k = sx(x >> 2, 16);
                } else if ((r[d] == sx(x >> 10, 3)) == ((x & 3) == 0))
                    k = sx(x >> 2, 8);
                break;
            case 0x10:
                if (l == 3)
                    r[d] = r[a] * r[f];
                else if (l == 4)
                    r[d] = r[a] + r[f];
                else if (l == 5)
                    r[d] = r[a] - r[f];
                else
                    fail();
                break;
            case 0x11:
                if (l == 4)
                    r[d] = r[a] & r[f];
                else if (l == 5)
                    r[d] = r[a] | r[f];
                else if (l == 6)
                    r[d] = r[a] ^ r[f];
                else
                    fail();
                break;
            case 0x12:
                assert(!l);
                r[d] = flag ? r[a] : r[f];
                break;
            case 0x13:
                if (!l)
                    r[d] = r[a] << f;
                else if (l == 1)
                    r[d] = r[a] >> f;
                else if (l == 4)
                    r[d] = r[a] << (r[f] & 31);
                else
                    fail();
                break;
            case 0x14:
                r[d] = r[a] | t;
                break;
            case 0x15:
                r[d] = r[a] & t;
                break;
            case 0x17:
                switch (x & 31) {
                case 0:
                    r[d] = r[a] & 255;
                    break;
                case 4:
                    r[d] = r[a] & 65535;
                    break;
                case 1:
                    flag = r[d] == sx(x >> 5, 8);
                    break;
                case 13:
                    flag = r[d] != r[a];
                    break;
                case 27:
                    flag = r[d] > sx(x >> 5, 8);
                    break;
                default:
                    fail();
                }
                break;
            default:
                fail();
            }
        } else {
            x = x << 16 | m[pc + 2] << 8 | m[pc + 3];
            d = x >> 21 & 31;
            a = x >> 16 & 31;
            z = x & 65535;
            l = x & 7;
            k = 4;
            switch (b >> 2) {
            case 0x30:
                assert((x & 31) == 1);
                r[d] = (x >> 5 & 65535) << 16;
                break;
            case 0x31:
                r[d] = r[a] & z;
                break;
            case 0x32:
                r[d] = r[a] | z;
                break;
            case 0x34:
            case 0x35:
                q = (b >> 2) == 0x34 ? sx(a, 5) : r[a];
                if ((l == 2 && r[d] == q) || (l == 6 && r[d] != q) || (l == 5 && r[d] > q) ||
                    (l == 1 && r[d] <= q))
                    k = sx(x >> 3, 13);
                break;
            case 0x39:
                assert(!(x & 1));
                r[9] = pc + 4;
                k = sx(x >> 1, 25);
                break;
            case 0x3a:
                assert(z & 1);
                r[d] = load(r[a] + sx(z & 65534, 16), 2);
                break;
            case 0x3b:
                t = r[a] + sx(z & 65532, 16);
                if ((l & 3) == 2)
                    r[d] = load(t, 4);
                else if ((l & 3) == 3)
                    put(t + 2, 2, r[d]);
                else if ((l & 3) == 1)
                    put(t, 2, r[d]);
                else
                    fail();
                break;
            case 0x3f:
                r[d] = r[a] + sx(z, 16);
                break;
            default:
                fail();
            }
        }
        pc += k;
    }
    fail();
    return -2;
}
static void init(void) {
    memset(m + DESC, 255, 300);
    word j = 0;
    for (word i = 0; i < 15; i++)
        if (supported & (1u << i)) {
            word p = DESC + 20 * j++;
            put(p, 4, i / 4);
            put(p + 4, 4, i % 4);
            put(p + 16, 4, i);
        }
}
static int example(word prev, word status, word ticks) {
    put(PREV, 2, prev);
    put(STATUS, 4, status);
    put(TIMER, 2, ticks);
    int got = run();
    tests++;
    word rise = prev == 65535 ? 0 : gpio & ~prev, mark = prev == 65535 ? 0 : (prev >> 10) & 19;
    word choose = 0, timer = ticks, grace = prev == 65535 ? 0 : (prev >> 5) & 7;
    int stable = (status == 4 && ticks > 90), present = (gpio & (1u << current)) != 0;
    if (stable) {
        mark = grace = 0;
    }
    if (grace && present && !split && !factory)
        rise = 0;
    if (rise) {
        mark = grace = 0;
        for (int i = 0; i < 15; i++)
            if (rise & (1u << i))
                choose = 1u << i;
        if (!split && !factory)
            timer = 0;
    } else if (prev != 65535 && !split && !factory) {
        if ((status == 1 || status == 3) && ticks > 48 && ((1u << current) & 19)) {
            if (grace && present) {
                grace--;
                timer = 0;
            } else {
                grace = 0;
                mark |= 1u << current;
                if (fresh == 1 || fresh == 3) {
                    for (int i = 0; i < 5; i++)
                        if ((1u << i) & 19 & gpio & ~mark) {
                            choose = 1u << i;
                            timer = 0;
                            break;
                        }
                }
            }
        }
    }
    if (split || factory)
        mark = grace = 0;
    int want = -1;
    if (!split && choose && choose != (1u << current) && (choose & supported & 19)) {
        want = __builtin_ctz(choose);
        grace = 5;
    }
    if (want != got || load(PREV, 2) != (gpio | (mark << 10) | (grace << 5)) ||
        load(TIMER, 2) != timer) {
        fprintf(stderr,
                "Case %u error pc=%x choice %d expected %d current=%u prev=%x gpio=%x mask=%x "
                "mark=%u state=%u new=%u ticks=%u->%u expected%u\n",
                tests, pc, got, want, current, prev, gpio, load(PREV, 2), mark, status, fresh,
                ticks, load(TIMER, 2), timer);
        abort();
    }
    return got;
}
static word mask(word i) { return (i & 3) | ((i & 4) << 2); }
int main(int argc, char **argv) {
    assert(argc == 2);
    FILE *fi = fopen(argv[1], "rb");
    assert(fi);
    assert(fread(m + 0x200000, 1, 1802024, fi) == 1802024 && fgetc(fi) == EOF);
    fclose(fi);
    word inputs[] = {0, 1, 4}, times[] = {0, 48, 49, 60, 90, 91, 101, 255};
    supported = 19;
    init();
    for (word i = 0; i < 3; i++)
        for (word g = 0; g < 8; g++)
            for (word prev = 0; prev < 9; prev++)
                for (word st = 0; st < 7; st++)
                    for (word n = 0; n < 8; n++)
                        for (word flags = 0; flags < 8; flags++)
                            for (word f = 0; f < 3; f++)
                                for (word grace = 0; grace <= 5; grace++) {
                                    current = inputs[i];
                                    gpio = mask(g);
                                    fresh = f == 0 ? st : f == 1 ? 4 : 3;
                                    osd = (g + st + n + prev + flags) & 1;
                                    example(prev == 8
                                                ? 65535
                                                : (mask(prev) | (mask(flags) << 10) | (grace << 5)),
                                            st, times[n]);
                                }
    for (word i = 0; i < 3; i++)
        for (word g = 0; g < 8; g++)
            for (word prev = 0; prev < 8; prev++)
                for (word s = 0; s < 8; s++) {
                    supported = mask(s);
                    init();
                    gpio = mask(g);
                    current = inputs[i];
                    fresh = 1;
                    example(mask(prev), 1, 49);
                    split = 1;
                    example(mask(prev), 1, 60);
                    split = 0;
                }
    supported = 19;
    init();
    for (int i = 0; i < 3; i++) {
        current = inputs[i];
        gpio = 19;
        fresh = 1;
        int n = 0;
        for (int tick = 0; tick < 1200; tick++) {
            int to = example(tick ? load(PREV, 2) : 65535, 1, tick ? load(TIMER, 2) + 1 : 0);
            if (to != -1) {
                current = (word)to;
                n++;
            }
        }
        assert(n == 2);
    }
    current = 0;
    gpio = 3;
    assert(example(1, 4, 91) == 1);
    current = 1;
    gpio = 3;
    assert(example(2, 4, 91) == 0);
    current = 0;
    gpio = 3;
    fresh = 1;
    assert(example(3, 1, 49) == 1);
    fresh = 4;
    assert(example(3, 1, 49) == -1);
    assert(example(3, 4, 101) == -1);
    // Simulate HDMI 2 startup lasting up to 14 seconds with the first
    // source repeatedly reappearing during link training.
    for (int lock = 1; lock <= 280; lock++) {
        gpio = 3;
        current = 0;
        fresh = 4;
        assert(example(1, 4, 91) == 1);
        current = 1;
        for (int step = 1; step <= lock + 120; step++) {
            gpio = (step == 4 || step == 13 || step == 20) ? 2 : 3;
            fresh = (step <= lock) ? 1 : 4;
            int ticks = step <= lock ? (int)load(TIMER, 2) + 1 : step - lock;
            assert(example(load(PREV, 2), fresh, ticks) == -1);
        }
        assert(load(PREV, 2) == 3);
    }
    // Two-stage video startup in both directions. The original source
    // reconnects after 3.75 seconds of initial timing, followed by a
    // blank interval during the mode change and eventual solid video.
    for (int to = 0; to < 2; to++) {
        current = to ^ 1;
        gpio = 3;
        fresh = 4;
        assert(example(1u << current, 4, 101) == to);
        current = to;
        for (int tick = 1; tick <= 79; tick++) {
            gpio = tick == 74 ? (1u << current) : 3u;
            assert(example(load(PREV, 2), 4, tick) == -1);
        }
        assert((load(PREV, 2) & 0xe0) == (5u << 5));
        fresh = 1;
        for (int tick = 1; tick <= 65; tick++)
            assert(example(load(PREV, 2), 1, tick > 49 ? tick - 49 : tick) == -1);
        fresh = 4;
        for (int tick = 1; tick <= 100; tick++)
            assert(example(load(PREV, 2), 4, tick) == -1);
        assert(load(PREV, 2) == 3);
        // Once settled, a subsequent loss should take the ordinary path.
        fresh = 1;
        for (int tick = 1; tick <= 49; tick++)
            assert(example(load(PREV, 2), 1, tick) == (tick == 49 ? (to ^ 1) : -1));
    }
    // A source that never trains has a bounded timeout. No loops.
    gpio = 3;
    current = 0;
    fresh = 4;
    assert(example(1, 4, 80) == 1);
    current = 1;
    fresh = 1;
    for (int tick = 1; tick <= 294; tick++) {
        int got = example(load(PREV, 2), 1, load(TIMER, 2) + 1);
        assert(got == (tick < 294 ? -1 : 0));
    }
    // If the new source is unplugged, the grace period should end immediately.
    gpio = 1;
    current = 1;
    fresh = 3;
    assert(example(3 | (5 << 5), 3, 49) == 0);
    printf("Passed %u input scenarios and %u emulated instructions. Video, GPIO, OSD and mode "
           "readings modeled.\n",
           tests, steps);
    return 0;
}
