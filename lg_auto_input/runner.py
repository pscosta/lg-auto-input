"""Run regression tests locally using a C11 compiler and temporary files."""

import shutil
import subprocess
import tempfile
from pathlib import Path

from .policy import CALLS, fragments, jal

SOURCES = Path(__file__).resolve().parents[1] / "simulation"


def fixture():
    """Lay out only the generated code and calls. All other bytes are zero."""
    image = bytearray(1802024)
    code = fragments()
    for addr, (_, destination) in CALLS.items():
        code[addr] = jal(addr, destination)
    for addr, routine in code.items():
        offset = addr - 0x200000
        image[offset : offset + len(routine)] = routine
    return image


def simulate(runtime=None, previous=None):
    cc = shutil.which("cc") or shutil.which("clang") or shutil.which("gcc")
    if not cc:
        raise ValueError(
            "Install a C11 compiler such as Clang or GCC to run simulations"
        )
    with tempfile.TemporaryDirectory(prefix="input-tests-") as directory:
        folder = Path(directory)

        def run(test, args=(), flags=()):
            exe = folder / (test + ".exe")
            subprocess.run(
                [
                    cc,
                    "-std=c11",
                    "-O2",
                    "-Wall",
                    *flags,
                    str(SOURCES / (test + ".c")),
                    "-o",
                    str(exe),
                ],
                check=True,
            )
            subprocess.run([str(exe), *map(str, args)], cwd=folder, check=True)

        flags = []
        if runtime is None:
            print("Generated routines with simulated UI helpers", flush=True)
            runtime = fixture()
            flags.append("-DMODEL_UI")
        else:
            print("Private application with simulated hardware", flush=True)
        target = folder / "current"
        target.write_bytes(runtime)
        run("simulate", [target], flags)
        run("reconnect", [target], flags)
        if previous is not None:
            old = folder / "previous"
            old.write_bytes(previous)
            run("compare_inputs", [old, target])

        for update in (False, True):
            for reverse in (False, True):
                flags = ["-DUPGRADE"] if update else []
                if reverse:
                    flags.append("-DTEST_REVERSE")
                print(
                    "RAM test,",
                    1 if update else 3,
                    "sector(s),",
                    "reverse" if reverse else "forward",
                    flush=True,
                )
                run("flash_test", flags=flags)
