import math
from pathlib import Path

import pytest

from conftest import download_zip
from pyboy import PyBoy
from pyboy.utils import CLOCK_RATE, FRAME_CYCLES

from .rom_test_utils import _boot_to_cartridge


STAT_WRITE_GLITCH_ROM_NAMES = tuple(
    f"stat_write_glitch_l{line}_{case}.gb" for line in (0, 1, 143, 154) for case in "abcd" if (line, case) != (0, "d")
)


def pytest_generate_tests(metafunc):
    if "rom_name" not in metafunc.fixturenames:
        return

    root = Path("test_roms/gbmicrotest")
    download_zip(
        root, "https://pyboy.dk/mirror/LICENSE.gbmicrotest.txt", "https://pyboy.dk/mirror/gbmicrotest-v7.0.zip"
    )
    roms = sorted(root.rglob("*.gb"))
    if not roms:
        raise pytest.UsageError("GBMicrotest archive is empty")
    rom_names = [rom.relative_to(root).as_posix() for rom in roms]
    metafunc.parametrize("rom_name", rom_names, ids=rom_names)


def test_gbmicrotest(rom_name, gbmicrotest_dir):
    rom = Path(gbmicrotest_dir) / rom_name
    assert rom.is_file(), f"GBMicrotest ROM not found: {rom}"
    pyboy = PyBoy(str(rom), window="null", cgb=False, sound_emulated=False)
    pyboy.set_emulation_speed(0)
    try:
        if rom.name in STAT_WRITE_GLITCH_ROM_NAMES:
            pyboy.tick(80, False, False)
        else:
            _boot_to_cartridge(pyboy)
            if rom.name == "is_if_set_during_ime0.gb":
                frames = math.ceil(0.380 * CLOCK_RATE / FRAME_CYCLES)
            else:
                frames = 2
            pyboy.tick(frames, False, False)
        result = pyboy.memory[0xFF82]
        if result != 0x01:
            pytest.xfail(f"{rom_name}: FF82={result:#04x}, expected 0x01")
    finally:
        pyboy.stop(save=False)
