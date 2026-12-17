/* Run the same synthetic signals through the two instruction streams.
   Call the emulator directly. No reference-policy logic is used here. */
#define main input_regression_suite
#include "simulate.c"
#undef main
enum scenario { SLOW, RECONNECT, PERMANENT_LOSS, REMOVED, STABLE_LOSS };
static int replay(enum scenario what, word destination) {
    supported = 19;
    split = factory = osd = 0;
    init();
    gpio = 3;
    fresh = 4;
    current = destination ^ 1;
    put(PREV, 2, 1u << current);
    put(TIMER, 2, 101);
    put(STATUS, 4, 4);
    assert(run() == (int)destination);
    current = destination;
    for (int tick = 1; tick <= 400; tick++) {
        int stable = 0;
        switch (what) {
        case SLOW:
            stable = tick > 120;
            break;
        case RECONNECT:
            stable = 1;
            gpio = tick == 74 ? (1u << destination) : 3u;
            break;
        case PERMANENT_LOSS:
            break;
        case REMOVED:
            gpio = 1u << (destination ^ 1);
            break;
        case STABLE_LOSS:
            stable = tick <= 130;
            break;
        }
        fresh = stable ? 4 : (what == REMOVED ? 3 : 1);
        word t = load(STATUS, 4) == fresh ? load(TIMER, 2) + 1 : 1;
        put(TIMER, 2, t > 101 ? 101 : t);
        put(STATUS, 4, fresh);
        int selected = run();
        if (selected >= 0) {
            assert(selected == (int)(destination ^ 1));
            return tick;
        }
    }
    return 0;
}
int main(int argc, char **argv) {
    assert(argc == 3);
    const char *names[] = {"6 s to first picture", "old cable reappears after 3.75 s",
                           "new cable stays silent", "new cable removed",
                           "loss after settled video"};
    const int expected[2][5] = {{49, 75, 49, 49, 179}, {0, 0, 294, 49, 179}};
    puts("Synthetic HDMI startup tests, both directions. Zero means no return within 400 polls.");
    for (int rev = 0; rev < 2; rev++) {
        memset(m, 0, sizeof m);
        FILE *fi = fopen(argv[rev + 1], "rb");
        assert(fi);
        assert(fread(m + 0x200000, 1, 1802024, fi) == 1802024 && fgetc(fi) == EOF);
        fclose(fi);
        for (int i = 0; i < 5; i++) {
            int t1 = replay((enum scenario)i, 0), t2 = replay((enum scenario)i, 1);
            printf("Revision %d, %s. Return at poll %d / %d.\n", rev + 1, names[i], t1, t2);
            assert(t1 == expected[rev][i] && t2 == expected[rev][i]);
        }
    }
    return 0;
}
