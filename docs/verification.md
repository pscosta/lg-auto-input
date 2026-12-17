# Verification

## Physical observations

On the test display, disconnecting either active HDMI cable automatically selected the remaining Mac. A new HDMI 1 connection also took over from an active HDMI 2 source. The final HDMI 1 check showed 3840 × 2160 at a nominal 60 Hz. The monitor measured 59.91 Hz.

An independently acquired 1 MiB readback matched the offline revision 2 build byte for byte. The revision 1 and revision 2 images differed at 311 bytes, all in sector `0x22000`. The original backup and readbacks remain outside the repository.

## Reproducible checks

| Test | What it exercises | Observed result |
| --- | --- | --- |
| Python unit tests | CRC vectors, invalid inputs, instruction bounds, DEFLATE, manifest and export guards | 10 passed |
| `simulate` | Generated AEON instructions with UI helpers modeled | 1,822,605 cases passed |
| `verify --emulate` with a private backup | Same scenarios through the decoded firmware's input path | 1,822,605 cases passed, 661,036,963 instructions executed |
| Reconnection sweep | Cable arrivals at polls 2 through 360, in both directions | Ignored through poll 90, accepted from poll 91 with a steadily advancing video timer |
| Memory-only storage model | Single injected failures before and after commands, plus corrupted writes | 6,808 cases, zero unrecovered failures |

The input suite checks the selected connector, saved state and timer against a separate decision model. The interpreter stops at the route request. It models signal status, GPIO, operating modes and the on-screen display. It cannot measure HDMI link training or visible panel output.

## Comparing revisions

With a private revision 1 readback, `--previous` runs identical synthetic events through both instruction streams. Times below are poll counts from the initial selection. Each case was checked in both HDMI directions.

| Simulated event | Revision 1 returns to the previous input | Revision 2 returns to the previous input |
| --- | --- | --- |
| First picture after 120 polls | Poll 49 | No return within 400 polls |
| Previous cable reappears at poll 75 during video | Poll 75 | No return within 400 polls |
| Selected source stays connected and silent | Poll 49 | Poll 294 |
| New cable removed | Poll 49 | Poll 49 |
| 130 polls of video followed by loss | Poll 179 | Poll 179 |

## Storage model

The [RAM simulator](../simulation/flash_test.c) builds deterministic 1 MiB arrays. It checks transfers of 16, 32, 64 and 128 bytes and injects faults on the 128-byte path. Each direction covers 2,262 three-sector cases and 1,142 one-sector cases. The tests verify the resulting bytes and the simulated write-enable and busy flags.

Every injected case assumes the test can continue communicating with the simulated chip. Physical power loss, loss of the DDC connection and multiple simultaneous faults are outside this model.
