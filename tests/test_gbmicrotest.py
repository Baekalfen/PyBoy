import io
import json
import math
from pathlib import Path

import pytest

from conftest import download_zip
from pyboy import PyBoy
from pyboy.utils import CLOCK_RATE, FRAME_CYCLES

from .rom_test_utils import _boot_to_cartridge


OVERWRITE_RESULTS = False
GBMICROTEST_RESULTS = "tests/test_results/gbmicrotest.json"
saved_state = None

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
    global saved_state

    rom = Path(gbmicrotest_dir) / rom_name
    assert rom.is_file(), f"GBMicrotest ROM not found: {rom}"
    pyboy = PyBoy(str(rom), window="null", cgb=False, sound_emulated=False)
    pyboy.set_emulation_speed(0)
    try:
        cartridge_page = pyboy.memory[0, 0:0x100]
        with rom.open("rb") as rom_file:
            rom_file.seek(0x147)
            cartridge_header = rom_file.read(3)
        assert len(cartridge_header) == 3, f"ROM header is truncated: {rom}"
        if (cartridge_header[0], cartridge_header[2]) == (0x03, 0x03):
            if saved_state is None:
                pyboy.tick(59, True, False)
                saved_state = io.BytesIO()
                pyboy.save_state(saved_state)
            else:
                saved_state.seek(0)
                pyboy.load_state(saved_state)
            if rom.name in STAT_WRITE_GLITCH_ROM_NAMES:
                pyboy.tick(21, False, False)
            else:
                pyboy.tick(1, False, False)
                for _ in range(180):
                    if pyboy.memory[0:0x100] == cartridge_page:
                        break
                    pyboy.tick(1, False, False)
                else:
                    raise AssertionError("Built-in boot ROM did not hand off to the cartridge")
                if rom.name == "is_if_set_during_ime0.gb":
                    frames = math.ceil(0.380 * CLOCK_RATE / FRAME_CYCLES)
                else:
                    frames = 2
                pyboy.tick(frames, False, False)
        else:
            if rom.name in STAT_WRITE_GLITCH_ROM_NAMES:
                pyboy.tick(80, False, False)
            else:
                _boot_to_cartridge(pyboy)
                if rom.name == "is_if_set_during_ime0.gb":
                    frames = math.ceil(0.380 * CLOCK_RATE / FRAME_CYCLES)
                else:
                    frames = 2
                pyboy.tick(frames, False, False)
        register_result = pyboy.memory[0xFF82]
    finally:
        pyboy.stop(save=False)
    passed = register_result == 0x01
    json_path = Path(GBMICROTEST_RESULTS)
    result_status = "passed" if passed else "failed"
    if OVERWRITE_RESULTS:
        if json_path.exists():
            with open(json_path, "r") as f:
                results = json.load(f)
        else:
            results = {}
        results[rom_name] = result_status
        with open(json_path, "w") as f:
            json.dump(results, f, indent=2)
    else:
        assert json_path.exists(), f"Test results don't exist: {json_path}"
        with open(json_path, "r") as f:
            results = json.load(f)
        assert rom_name in results, f"No stored result for {rom_name}"
        assert (
            result_status == results[rom_name]
        ), f"Result changed for {rom_name}: {results[rom_name]} -> {result_status}"
    if not passed:
        pytest.xfail(f"{rom_name}: FF82={register_result:#04x}, expected 0x01")
