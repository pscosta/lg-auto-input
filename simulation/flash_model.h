/* Sector transitions on the in-memory array in flash_test.c.
   All transport functions are stubs. The default failure path attempts
   to restore the simulated source in reverse sector order. */
static int report_failures = 1;
static int touched[3];
static int equal_bytes(const byte *p, int n, byte value) {
    for (int i = 0; i < n; i++)
        if (p[i] != value)
            return 0;
    return 1;
}
static int read_status(void *s) {
    byte q[] = {5}, r = 0;
    if (transaction(s, q, 1, &r, 1) || (r & 0xfc) != 0x8c)
        return -1;
    return r;
}
static int idle(void *s) {
    for (int i = 0; i < 120; i++) {
        int r = read_status(s);
        if (r < 0)
            return -1;
        if (!(r & 1))
            return r;
        delay_us(i < 4 ? 2500 : 15000);
    }
    return -1;
}
static int disarm(void *s) {
    int r = idle(s);
    if (r == 0x8c)
        return 0;
    if (r != 0x8e)
        return -1;
    byte q[] = {4};
    return transaction(s, q, 1, NULL, 0) || idle(s) != 0x8c;
}
static int issue(void *s, const byte *cmd, int size) {
    if (size < 4 || size > 132)
        return -1;
    unsigned p = ((unsigned)cmd[1] << 16) | (cmd[2] << 8) | cmd[3];
    if (!allowed(p & ~4095u))
        return -1;
#ifdef UPGRADE
    if ((p & ~4095u) != 0x22000)
        return -1;
#endif
    if (cmd[0] == 0x20) {
        if ((p & 4095) || size != 4)
            return -1;
    } else if (cmd[0] == 2) {
        if (size == 4 || (p & 255u) + (unsigned)(size - 4) > 256)
            return -1;
    } else
        return -1;
    byte enable[] = {6};
    if (idle(s) != 0x8c || transaction(s, enable, 1, NULL, 0) || read_status(s) != 0x8e)
        return -1;
    int err = transaction(s, cmd, size, NULL, 0);
    delay_us(cmd[0] == 0x20 ? 45000 : 1800);
    int status = idle(s);
    return err || status != 0x8c;
}
static int compare_range(void *s, unsigned base, const byte *image, unsigned size, unsigned step) {
    if (size > SIZE || base > SIZE - size || step > 256 || step == 0 || size % step)
        return -1;
    byte buf[256];
    for (unsigned i = base; i < base + size; i += step) {
        memset(buf, 0x55, step);
        if (readpage(s, i, buf, step) || memcmp(image + i, buf, step)) {
            if (report_failures)
                printf("Read-back mismatch or error at 0x%06x\n", i);
            return -1;
        }
    }
    return 0;
}
static int compare_all_three(void *s, const byte *image) {
    if (idle(s) != 0x8c)
        return -1;
    for (int j = 0; j < 3; j++) {
        if (compare_range(s, areas[j], image, 4096, 256) ||
            compare_range(s, areas[j], image, 4096, 128))
            return -1;
    }
    return 0;
}
static int write_one(void *s, unsigned base, const byte *image, unsigned width) {
    if (!allowed(base) || (width != 128 && width != 64 && width != 32 && width != 16))
        return -1;
    byte command[132] = {0x20, (byte)(base >> 16), (byte)(base >> 8), (byte)base};
    if (issue(s, command, 4))
        return -1;
    byte buf[256];
    for (unsigned a = base; a < base + 4096; a += 256) {
        memset(buf, 0, sizeof buf);
        if (readpage(s, a, buf, 256) || !equal_bytes(buf, 256, 255))
            return -1;
    }
    command[0] = 2;
    for (unsigned a = base; a < base + 4096; a += width) {
        if (!equal_bytes(image + a, (int)width, 255)) {
            command[1] = (byte)(a >> 16);
            command[2] = (byte)(a >> 8);
            command[3] = (byte)a;
            memcpy(command + 4, image + a, width);
            if (issue(s, command, (int)width + 4))
                return -1;
        }
        if (compare_range(s, a, image, width, width))
            return -1;
    }
    return compare_range(s, base, image, 4096, 256);
}
static int revert(void *s, const byte *source, unsigned width) {
    if (disarm(s) || hardware(s))
        return -1;
    for (int j = 2; j >= 0; j--) {
        unsigned a = areas[j];
        if (!touched[j])
            continue;
        if (compare_range(s, a, source, 4096, 256) == 0)
            continue;
        if (report_failures)
            printf("Restoring original sector 0x%05x\n", a);
        if (write_one(s, a, source, width))
            return -1;
    }
    return compare_all_three(s, source);
}
/* 0 complete, 1 not started, 2 reverted and verified, 3 recovery pending. */
static int program_three(void *s, const byte *source, const byte *target, unsigned width) {
    memset(touched, 0, sizeof touched);
    if (width != 128 && width != 64 && width != 32 && width != 16)
        return 1;
    if (hardware(s) || compare_all_three(s, source) || !link_stable())
        return 1;
    for (int j = 0; j < 3; j++) {
        unsigned a = areas[j];
        if (!memcmp(source + a, target + a, 4096))
            continue;
        if (report_failures)
            printf("Updating sector at 0x%05x\n", a);
        if (!link_stable() || hardware(s))
            goto recover;
        touched[j] = 1;
        if (write_one(s, a, target, width))
            goto recover;
        if (report_failures)
            printf("Sector 0x%05x verified.\n", a);
    }
    if (!compare_all_three(s, target) && !disarm(s))
        return 0;
recover:
    if (report_failures)
        puts("Update interrupted, rolling back before exiting service mode.");
    for (int i = 0; i < 3; i++) {
        delay_us(500000);
        if (!revert(s, source, width))
            return 2;
        if (width > 16)
            width /= 2;
    }
    return 3;
}
