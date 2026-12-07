import json
from pathlib import Path

import pytest

from pyboy import PyBoy

from .rom_test_utils import _boot_to_cartridge, assert_image_matches, tilemap_text


OVERWRITE_RESULTS = False
SCRIBBLTESTS_RESULTS = "tests/test_results/scribbltests.json"

SCRIBBLTEST_REFERENCE_CASES = (
    ("lycscx/lycscx.gb", False, "lycscx/lycscx-cgb-dmg.png"),
    ("lycscx/lycscx.gb", True, "lycscx/lycscx-cgb-dmg.png"),
    ("lycscy/lycscy.gb", False, "lycscy/lycscy-cgb-dmg.png"),
    ("lycscy/lycscy.gb", True, "lycscy/lycscy-cgb-dmg.png"),
    ("palettely/palettely.gb", False, "palettely/palettely-dmg.png"),
    ("palettely/palettely.gb", True, "palettely/palettely-cgb.png"),
    ("scxly/scxly.gb", False, "scxly/scxly-dmg.png"),
    ("scxly/scxly.gb", True, "scxly/scxly-cgb.png"),
    ("statcount/statcount-auto.gb", False, "statcount/statcount_auto-cgb-dmg.png"),
    ("statcount/statcount-auto.gb", True, "statcount/statcount_auto-cgb-dmg.png"),
)


@pytest.mark.parametrize(
    "rom_name,cgb,reference_name",
    SCRIBBLTEST_REFERENCE_CASES,
    ids=[f"{rom_name} [{'CGB' if cgb else 'DMG'}]" for rom_name, cgb, _ in SCRIBBLTEST_REFERENCE_CASES],
)
def test_scribbltests_reference_rom(rom_name, cgb, reference_name, scribbltests_dir):
    root = Path(scribbltests_dir)
    rom = root / rom_name
    pyboy = PyBoy(str(rom), window="null", cgb=cgb, sound_emulated=False)
    pyboy.set_emulation_speed(0)
    mode = "CGB" if cgb else "DMG"
    failure = None
    try:
        _boot_to_cartridge(pyboy)
        # PyBoy reaches this ROM's final result screen after about 800 frames.
        frames = 800 if rom.name == "statcount-auto.gb" else 10
        pyboy.tick(frames, True, False)
        text = tilemap_text(pyboy).lower()
        assert "test failed" not in text, f"reported failure: {text!r}"
        if "test ok" not in text:
            assert_image_matches(pyboy.screen.image, root / reference_name, cgb, cgb_compatibility=cgb)
    except AssertionError as error:
        failure = error
    finally:
        pyboy.stop(save=False)
    case = f"{rom_name} [{mode}]"
    result = "passed" if failure is None else "failed"
    json_path = Path(SCRIBBLTESTS_RESULTS)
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
        pytest.xfail(f"{rom_name} [{mode}]: {failure}")


def test_scribbltests_statcount(scribbltests_dir):
    rom = Path(scribbltests_dir) / "statcount" / "statcount.gb"
    assert rom.is_file(), f"STATcount ROM not found: {rom}"
    pyboy = PyBoy(str(rom), window="null", cgb=False, sound_emulated=False)
    pyboy.set_emulation_speed(0)
    failure = None
    try:
        _boot_to_cartridge(pyboy)
        pyboy.tick(10, True, False)
        pyboy.button("start")
        pyboy.tick(15, True, False)
        text = tilemap_text(pyboy).lower()
        assert "ok" in text, f"STATcount did not report OK: {text!r}"
    except AssertionError as error:
        failure = error
    finally:
        pyboy.stop(save=False)
    case = "statcount/statcount.gb [DMG]"
    result = "passed" if failure is None else "failed"
    json_path = Path(SCRIBBLTESTS_RESULTS)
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
        pytest.xfail(failure)


def test_scribbltests_winpos(scribbltests_dir):
    rom = Path(scribbltests_dir) / "winpos" / "winpos.gb"
    assert rom.is_file(), f"WinPos ROM not found: {rom}"
    pyboy = PyBoy(str(rom), window="null", cgb=False, sound_emulated=False)
    pyboy.set_emulation_speed(0)
    failure = None
    try:
        _boot_to_cartridge(pyboy)
        pyboy.tick(10, True, False)
        assert pyboy.memory[0xFF4B] == 0x07
        assert pyboy.memory[0xFF4A] == 0x00
        pyboy.button("right")
        pyboy.tick(1, True, False)
        pyboy.button_release("right")
        pyboy.tick(5, False, False)
        pyboy.button("down")
        pyboy.tick(1, True, False)
        pyboy.button_release("down")
        pyboy.tick(1, False, False)
        assert pyboy.memory[0xFF4B] == 0x08
        assert pyboy.memory[0xFF4A] == 0x01
    except AssertionError as error:
        failure = error
    finally:
        pyboy.stop(save=False)
    case = "winpos/winpos.gb [DMG]"
    result = "passed" if failure is None else "failed"
    json_path = Path(SCRIBBLTESTS_RESULTS)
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
        pytest.xfail(failure)


def test_scribbltests_fairylake_smoke(scribbltests_dir):
    rom = Path(scribbltests_dir) / "fairylake" / "fairylake.gb"
    assert rom.is_file(), f"Fairylake ROM not found: {rom}"
    pyboy = PyBoy(str(rom), window="null", cgb=False, sound_emulated=False)
    pyboy.set_emulation_speed(0)
    failure = None
    try:
        _boot_to_cartridge(pyboy)
        pyboy.tick(60, True, False)
        extrema = pyboy.screen.image.convert("RGB").getextrema()
        assert any(minimum != maximum for minimum, maximum in extrema), "Fairylake rendered a uniform frame"
    except AssertionError as error:
        failure = error
    finally:
        pyboy.stop(save=False)
    case = "fairylake/fairylake.gb [DMG]"
    result = "passed" if failure is None else "failed"
    json_path = Path(SCRIBBLTESTS_RESULTS)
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
        pytest.xfail(failure)
