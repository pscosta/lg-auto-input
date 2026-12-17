# LG Auto Input

Automatic source selection for one LG Ultra HD monitor with the `27UD58P` firmware family and firmware code `03.04` reported over DDC/CI.

The monitor runs the selection logic itself. Once installed, it needs no app, driver, background service or extra hardware on the connected computers. In physical tests with two Macs, disconnecting the active HDMI cable switched the picture to the other Mac in either direction without opening the input menu.

This repository contains the offline patch builder, a small AEON R2 interpreter and tests. It has no hardware access. The original and modified firmware, device backups, recovery tools and live programmer stay private.

## Run the tests

Use Python 3.9 or later and a C11 compiler such as Clang or GCC. The Python code uses only the standard library. Run these commands from the repository root with no monitor connected if you like.

```sh
python3 -m unittest discover -s tests -v
python3 -m lg_auto_input simulate
```

The simulator executes the generated routines with a model of the surrounding LG user interface. It checks 1,822,605 input scenarios, replays reconnections in both directions and exercises 6,808 storage faults in memory.

## How switching works

- A new cable event can select a different eligible input using LG's existing routing code.
- Sustained signal loss starts a search through connected HDMI 1, HDMI 2 and DisplayPort inputs. Each candidate gets one attempt per search.
- A settling interval gives the selected source time to establish video. A stable picture clears the search history.
- Once the search is exhausted, LG's normal standby behavior takes over.

Cable presence and valid video are separate signals. A computer waking on an already connected cable can leave the presence signal unchanged. The policy runs while the main firmware is awake. Physical tests used macOS over HDMI. Linux, Windows and DisplayPort compatibility remain unverified.

[Read how HDMI carried the update and how the patch works](docs/design.md) · [See the test methods and results](docs/verification.md)

## Reproduce the build privately

The builder targets one observed application layout. A matching monitor label or version number alone cannot establish compatibility. Keep all device files outside version control. Start with a trusted, complete 1 MiB stock backup from the original unit.

```sh
python3 -m lg_auto_input verify /path/to/original.bin
```

By default, the builder reconstructs revision 2 in memory, checks its decoded application and validates all 13 checksums. If you have the original backup manifest and an independent readback, you can also check the source digest, compare every byte and exercise the real input path with modeled hardware.

```sh
python3 -m lg_auto_input verify /path/to/original.bin \
  --manifest /path/to/SHA256SUMS \
  --readback /path/to/verified.readback --emulate
```

Add `--previous /path/to/revision-1/verified.readback` to compare startup behavior across both revisions. For offline analysis, `--output /path/to/rebuilt.private` requires the trusted manifest and a new filename outside Git. Keep this output with the original unit's backup. A complete image can contain unit-specific data.

No command in this project installs firmware. Writing incompatible firmware or interrupting a physical update can leave a display unusable.
