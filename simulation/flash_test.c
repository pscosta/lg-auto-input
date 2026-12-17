/* RAM-only chip simulator with transaction failures or data faults. */
#include <stdio.h>
#include <string.h>
#include <assert.h>
#include <stdint.h>
typedef unsigned char byte;
#ifdef NDEBUG
#error These tests require assertions.
#endif
static const unsigned areas[3] = {0x22000, 0x44000, 0x45000};
static int allowed(unsigned a) { return a == areas[0] || a == areas[1] || a == areas[2]; }
#define SIZE 1048576u
static byte original[SIZE], firmware[SIZE], chip[SIZE];
static int calls, inject, after, wel, busy, write_count, erase_count, bad_byte, damage;
static int link_stable(void) { return 1; }
static int hardware(void *unused) { return 0; }
static void delay_us(int n) {}
static int problem(void) { return ++calls == inject; }
static int readpage(void *s, unsigned a, byte *b, unsigned n) {
    if (problem())
        return -1;
    assert(a + n <= SIZE && n <= 256 && !busy);
    memcpy(b, chip + a, n);
    return 0;
}
static int transaction(void *s, const byte *cmd, int len, byte *read, int count) {
    int fail = problem();
    if (fail && !after)
        return -1;
    if (cmd[0] == 5) {
        assert(len == 1 && count == 1);
        read[0] = 0x8c | (wel ? 2 : 0) | (busy ? 1 : 0);
        if (busy)
            busy--;
    } else if (cmd[0] == 6 || cmd[0] == 4) {
        assert(len == 1 && !count && !busy);
        wel = cmd[0] == 6;
    } else {
        assert(wel && !busy && !count && len >= 4);
        unsigned a = cmd[1] * 65536u + cmd[2] * 256u + cmd[3];
        assert((a >= 0x22000 && a < 0x23000) || (a >= 0x44000 && a < 0x46000));
        if (cmd[0] == 0x20) {
            assert(!(a % 4096) && len == 4);
            memset(chip + a, 255, 4096);
            erase_count++;
            busy = 3;
        } else {
            assert(cmd[0] == 2 && len <= 132 && len > 4 && (a & 255) + len - 4 <= 256);
            for (int j = 4; j < len; j++)
                chip[a + j - 4] &= cmd[j];
            if (++write_count == bad_byte) {
                chip[a + 1] ^= 1;
                damage++;
            }
            busy = 1;
        }
        wel = 0;
    }
    return fail ? -1 : 0;
}
#include "flash_model.h"
static void init(const byte *src) {
    memcpy(chip, src, SIZE);
    calls = wel = busy = write_count = erase_count = inject = after = bad_byte = 0;
}
int main(void) {
#ifdef UPGRADE
    const int changed = 1;
#else
    const int changed = 3;
#endif
    int errors = 0,
        tests = 0; // Deterministic fixtures exercise every page without reading any files.
    for (unsigned i = 0; i < SIZE; i++)
        original[i] = firmware[i] = (byte)(i * 13u + 7u);
    for (int j = 0; j < changed; j++)
        for (unsigned i = areas[j]; i < areas[j] + 4096; i++)
            firmware[i] ^= 0x55;
    report_failures = 0;
#ifdef TEST_REVERSE
    // Reverse the fixture pair to test rollback in either direction.
    memcpy(chip, original, SIZE);
    memcpy(original, firmware, SIZE);
    memcpy(firmware, chip, SIZE);
#endif
    for (int width = 16; width <= 128; width *= 2) {
        init(original);
        assert(!program_three(NULL, original, firmware, width));
        assert(!memcmp(chip, firmware, SIZE) && !wel && !busy && erase_count == changed);
        int n = calls, nwrite = write_count;
        printf("Transfer %d bytes, %d commands, %d page writes.\n", width, n, nwrite);
        init(firmware);
        assert(!program_three(NULL, firmware, original, width));
        assert(!memcmp(chip, original, SIZE) && !wel && !busy);
        if (width != 128)
            continue;
        for (int i = 1; i <= n; i++)
            for (int stage = 0; stage < 2; stage++) {
                init(original);
                inject = i;
                after = stage;
                int rc = program_three(NULL, original, firmware, width);
                if ((rc != 1 && rc != 2) || memcmp(chip, original, SIZE) || busy || wel) {
                    if (errors++ < 8)
                        printf("Recovery failure at %d stage %d rc %d\n", i, stage, rc);
                }
                tests++;
            }
        for (int i = 1; i <= nwrite; i++) {
            init(original);
            bad_byte = i;
            int rc = program_three(NULL, original, firmware, width);
            if (rc != 2 || memcmp(chip, original, SIZE) || busy || wel)
                errors++;
            tests++;
        }
    }
    init(original);
    chip[0x44020] ^= 1;
    assert(program_three(NULL, original, firmware, 128) == 1 && erase_count == 0);
    init(original);
    assert(write_one(NULL, 0, firmware, 128) && !erase_count);
    init(original);
    assert(write_one(NULL, 0xc5000, firmware, 128) && !erase_count);
    printf("Simulated %d failures including %d stored byte errors. Unrecovered faults %d.\n", tests,
           damage, errors);
    return errors != 0;
}
