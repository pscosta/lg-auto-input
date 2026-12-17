# From HDMI to automatic input selection

## How the Mac reached the monitor

The HDMI cable carries a low-speed Display Data Channel (DDC) alongside the video signal. The Mac used IOAVService to communicate with the display over this I²C path. Normal DDC/CI queries provided the selected input and firmware code. The MStar controller on this unit also exposed a separate in-system programming protocol over the same wires. That protocol provided access to the controller's SPI flash.

```mermaid
flowchart LR
    Mac[Mac] -->|HDMI video| RX[Video receiver]
    Mac <-->|HDMI DDC| Bus[I²C]
    Bus <-->|DDC/CI| Controls[Monitor controls]
    Bus <-->|MStar programming protocol| Scaler[Scaler controller]
    Scaler <--> Flash[SPI flash]
```

Two independent 1 MiB reads agreed. The application was unpacked and examined in Ghidra with an AEON processor module. The input event handler already had a path for routing a selected source without a confirmation menu. The extension reuses that path after validating the connector. LG's original code handles routing and persistence.

The archived implementation starts with a file. Its [Python builder](../lg_auto_input/build.py) and [C interpreter](../simulation/simulate.c) have no DDC transport.

## Input selection

The UI task at `0x24811B` normally runs every 50 ms. Its cable detector at `0x24733A` samples connector presence. The board table maps IDs 0, 1 and 4 to HDMI 1, HDMI 2 and DisplayPort. The first poll establishes a baseline. Subsequent rising edges can trigger a change.

The [new routines](../lg_auto_input/policy.py) keep a set of tried inputs and a settling counter in unused bits of the previous GPIO sample. They preserve the existing split-screen and factory-mode paths. The selector checks the board's connector descriptor before passing a change to the original routing logic.

| Event | Decision |
| --- | --- |
| A different cable appears after settling | Ask the original UI to route that connector. |
| An established source reports loss for 49 polls | Check the current signal again. Pick the first connected, untried alternative if loss persists. |
| A newly selected source is still attached | Allow five extra periods of 49 polls for signal acquisition. Ignore competing arrivals during settling. |
| A source is removed during acquisition | Drop the extra allowance and use the ordinary loss threshold. |
| Video stays stable for 91 polls | Clear the settling counter and the set of tried ports. |
| No candidates remain | Stop searching and let the normal standby logic run. |

At the nominal poll rate, the ordinary loss threshold is 2.45 seconds. The extended acquisition window spans up to 294 consecutive loss polls, or 14.7 seconds at that rate. The UI can pause or reset its timer, so elapsed time varies. The two HDMI inputs share a video path. Cable detection alone cannot indicate which computer is producing useful video.

## What changed in flash

The bootloader copies a `0x3800`-byte header to `0x200000` and inflates the raw DEFLATE payload to `0x203800`. The two new routines fit in unused header space. The builder redirects two existing calls without moving the surrounding compressed data.

| Flash sector | Revision 2 content |
| --- | --- |
| `0x22000` | Two routines, a build marker and six checksum bytes |
| `0x44000` | Call at `0x2479AF` redirected to `0x202800` for event handling |
| `0x45000` | Call at `0x2482B1` redirected to `0x2022B1` for connector validation |

The [DEFLATE parser](../lg_auto_input/deflate_map.py) finds the four literal bytes of each call, rules out dependent back-references and requires the replacement to occupy the same number of bits. It cross-checks its decoded output with zlib. The builder also checks the first 448 KiB of stock executable code against a SHA-256 digest and verifies the relevant layout and instructions.

Six bytes of padding balance the CRC16 and CRC32 values so the original integrity fields can remain in place. The decoded output must exactly match the expected edits. Relative to the original image, 459 bytes change across three 4 KiB sectors. The bootloader and standby firmware remain untouched.

## References

The [flashrom MStar DDC programmer](https://github.com/flashrom/flashrom/blob/main/programmers/mstarddc_spi.c) documents the transport. The [Ghidra AEON module](https://github.com/JonathanNakandala/ghidra-aeon) provided processor support.

A [related LG service schematic, pages 35–36](https://research.encompass.com/ZEN/sm/27UD59B.pdf#page=35) shows a [TI TS3DV642 multiplexer](https://www.ti.com/product/TS3DV642) in the HDMI path. The schematic provides context for the firmware observations. The physical board in this unit was never opened.
