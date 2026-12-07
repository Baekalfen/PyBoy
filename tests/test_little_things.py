import json
from pathlib import Path

import pytest

from pyboy import PyBoy

from .rom_test_utils import _boot_to_cartridge, assert_image_matches


OVERWRITE_RESULTS = False
LITTLE_THINGS_RESULTS = "tests/test_results/little_things.json"


@pytest.mark.parametrize("cgb", [False, True], ids=["DMG", "CGB"])
def test_firstwhite(little_things_dir, cgb):
    root = Path(little_things_dir)
    rom = root / "firstwhite.gb"
    reference = root / "firstwhite-dmg-cgb.png"
    assert rom.is_file(), f"Firstwhite ROM not found: {rom}"
    mode = "CGB" if cgb else "DMG"
    pyboy = PyBoy(str(rom), window="null", cgb=cgb, sound_emulated=False)
    pyboy.set_emulation_speed(0)
    failure = None
    try:
        _boot_to_cartridge(pyboy)
        pyboy.tick(30, True, False)
        assert_image_matches(pyboy.screen.image, reference, cgb, cgb_compatibility=cgb)
    except AssertionError as error:
        failure = error
    finally:
        pyboy.stop(save=False)
    case = f"firstwhite.gb [{mode}]"
    result = "passed" if failure is None else "failed"
    json_path = Path(LITTLE_THINGS_RESULTS)
    if OVERWRITE_RESULTS:
        if json_path.exists():
            with open(json_path, "r") as f:
                results = json.load(f)
        else:
            results = {}
        results[case] = result
        with open(json_path, "w") as f:
            json.dump(results, f, indent=2)
    else:
        assert json_path.exists(), f"Test results don't exist: {json_path}"
        with open(json_path, "r") as f:
            results = json.load(f)
        assert case in results, f"No stored result for {case}"
        assert result == results[case], f"Result changed for {case}: {results[case]} -> {result}"
    if failure is not None:
        pytest.xfail(f"{mode}: {failure}")


@pytest.mark.parametrize("cgb", [False, True], ids=["DMG", "CGB"])
def test_tellinglys(little_things_dir, cgb):
    root = Path(little_things_dir)
    rom = root / "tellinglys.gb"
    assert rom.is_file(), f"Telling LYs ROM not found: {rom}"
    mode = "CGB" if cgb else "DMG"
    pyboy = PyBoy(str(rom), window="null", cgb=cgb, sound_emulated=False)
    pyboy.set_emulation_speed(0)
    failure = None
    try:
        _boot_to_cartridge(pyboy)
        for button in ("up", "down", "left", "right", "a", "b", "select", "start"):
            pyboy.button(button)
            pyboy.tick(1, True, False)
            pyboy.button_release(button)
            pyboy.tick(1, False, False)
        pyboy.tick(300, True, False)
        reference = root / f"tellinglys-{'cgb' if cgb else 'dmg'}.png"
        assert_image_matches(pyboy.screen.image, reference, cgb, cgb_compatibility=cgb)
    except AssertionError as error:
        failure = error
    finally:
        pyboy.stop(save=False)
    case = f"tellinglys.gb [{mode}]"
    result = "passed" if failure is None else "failed"
    json_path = Path(LITTLE_THINGS_RESULTS)
    if OVERWRITE_RESULTS:
        if json_path.exists():
            with open(json_path, "r") as f:
                results = json.load(f)
        else:
            results = {}
        results[case] = result
        with open(json_path, "w") as f:
            json.dump(results, f, indent=2)
    else:
        assert json_path.exists(), f"Test results don't exist: {json_path}"
        with open(json_path, "r") as f:
            results = json.load(f)
        assert case in results, f"No stored result for {case}"
        assert result == results[case], f"Result changed for {case}: {results[case]} -> {result}"
    if failure is not None:
        pytest.xfail(f"{mode}: {failure}")
