/* Compare an arrival after settling against a connection made during the hold.
   Both directions use exactly the same synthetic signals. Offline only. */
#define main input_regression_suite
#include "simulate.c"
#undef main
static int reconnect(word active, int when, int held, int loss) {
    supported = 19;
    factory = split = osd = 0;
    init();
    current = active ^ 1;
    put(PREV, 2, loss ? 3 : 1u << current);
    gpio = loss ? 1u << active : 3;
    fresh = loss ? 3 : 4;
    put(STATUS, 4, fresh);
    put(TIMER, 2, loss ? 49 : 101);
    assert(run() == (int)active);
    current = active;
    fresh = 4;
    for (int tick = 1; tick <= when + 120; tick++) {
        gpio = tick < when ? 1u << active : 3;
        put(TIMER, 2, held ? 1 : (tick > 101 ? 101 : tick));
        put(STATUS, 4, 4);
        int selected = run();
        if (selected >= 0) {
            assert(selected == (int)(active ^ 1));
            return tick;
        }
    }
    return 0;
}
int main(int argc, char **argv) {
    assert(argc == 2);
    FILE *f = fopen(argv[1], "rb");
    assert(f);
    assert(fread(m + 0x200000, 1, 1802024, f) == 1802024 && fgetc(f) == EOF);
    fclose(f);
    puts("Simulated cable reconnection during a stable picture. Each test uses both HDMI "
         "directions.");
    for (int loss = 0; loss < 2; loss++) {
        for (int tick = 2; tick <= 360; tick++) {
            int h1 = reconnect(0, tick, 0, loss), h2 = reconnect(1, tick, 0, loss);
            assert(h1 == h2 && h1 == (tick > 90 ? tick : 0));
        }
        printf("After %s. Polls 2 to 90 ignored, 91 to 360 accepted, both directions.\n",
               loss ? "fallback" : "cable insertion");
        for (int a = 0; a < 2; a++)
            assert(reconnect(a, 240, 1, loss) == 0);
    }
    puts("A simulated LG UI timer held at 1 keeps the filter active in both directions.");
    return 0;
}
