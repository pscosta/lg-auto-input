"""Reproduce the observed revision offline. No display or network I/O."""

import argparse
import os
import subprocess
from hashlib import sha256
from pathlib import Path

from .build import SITES, build
from .bundle import verify
from .checks import require
from .runner import simulate

ROOT = Path(__file__).resolve().parents[1]
SIZE = 1 << 20


def read_image(path):
    require(
        path.is_file() and path.stat().st_size == SIZE, "Expected a 1 MiB regular file"
    )
    with path.open("rb") as stream:
        data = stream.read(SIZE + 1)
    require(len(data) == SIZE, "Image size changed")
    return data


def check_digest(path, data, manifest):
    require(
        manifest.is_file() and manifest.stat().st_size <= 65536,
        "Expected a small SHA256SUMS file",
    )
    entries = []
    for line in manifest.read_text(encoding="utf-8").splitlines():
        if line[64:66] in ("  ", " *") and line[66:] == path.name:
            entries.append(line[:64].lower())
    require(
        entries == [sha256(data).hexdigest()],
        "Expected one matching original in SHA256SUMS",
    )


def export(path, data):
    parent = path.parent.resolve(strict=True)
    require(path.suffix == ".private", "Choose a .private filename")
    require(
        ROOT not in (parent, *parent.parents)
        and not any((p / ".git").exists() for p in (parent, *parent.parents)),
        "Choose a folder outside version control",
    )
    target = parent / path.name
    flags = (
        os.O_CREAT
        | os.O_WRONLY
        | os.O_EXCL
        | getattr(os, "O_NOFOLLOW", 0)
        | getattr(os, "O_BINARY", 0)
    )
    fd = os.open(target, flags, 0o600)
    try:
        with os.fdopen(fd, "wb") as stream:
            require(stream.write(data) == len(data), "Incomplete file")
        require(read_image(target) == data, "Export verification failed")
    except BaseException:
        target.unlink()
        raise


def reproduce(args):
    orig = read_image(args.original)
    if args.output:
        require(
            args.manifest, "Export requires the original backup's trusted --manifest"
        )
    if args.manifest:
        check_digest(args.original, orig, args.manifest)
    data, runtime = build(orig)
    print("Validated both images and their 13 checksums each.")
    print("Revision 2 changes 459 bytes in sectors", ", ".join(hex(a) for a in SITES))
    if args.readback:
        require(read_image(args.readback) == data, "Readback differs from revision 2")
        print("All 1,048,576 bytes match the supplied readback.")
    previous = None
    if args.previous:
        prior = read_image(args.previous)
        previous = verify(prior)
        require(
            prior[:0x22000] == data[:0x22000]
            and prior[0x23000:] == data[0x23000:]
            and sum(a != b for a, b in zip(prior, data)) == 311,
            "Unexpected revision 1 difference",
        )
        print("Revision 1 differs by 311 bytes in sector 0x22000.")
    if args.emulate or args.previous:
        simulate(runtime, previous)
    if args.output:
        export(args.output, data)
        print("Wrote and verified a private local image.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("simulate", help="Run synthetic tests without firmware")
    check = commands.add_parser(
        "verify", help="Rebuild revision 2 in memory from a private stock backup"
    )
    check.add_argument("original", type=Path)
    check.add_argument(
        "--readback",
        type=Path,
        help="Compare the entire result with an existing readback",
    )
    check.add_argument(
        "--emulate",
        action="store_true",
        help="Exercise the real input path with modeled hardware",
    )
    check.add_argument(
        "--previous", type=Path, help="Also emulate against a revision 1 readback"
    )
    check.add_argument(
        "--manifest", type=Path, help="Check the original against a trusted SHA256SUMS"
    )
    check.add_argument(
        "--output",
        type=Path,
        help="Write a new .private file outside Git, requires --manifest",
    )
    args = parser.parse_args()
    try:
        if args.action == "simulate":
            simulate()
        else:
            reproduce(args)
    except (ValueError, OSError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"Failed. {error}\n")


if __name__ == "__main__":
    main()
