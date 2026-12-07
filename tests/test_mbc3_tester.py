import json
from pathlib import Path

import pytest

from pyboy import PyBoy

from .rom_test_utils import _boot_to_cartridge, assert_image_matches


OVERWRITE_RESULTS = False
MBC3_TESTER_RESULTS = "tests/test_results/mbc3_tester.json"


@pytest.mark.parametrize("cgb, name", [(False, "dmg"), (True, "cgb")], ids=["DMG", "CGB"])
def test_mbc3_bank_tester(mbc3_tester_dir, cgb, name):
    root = Path(mbc3_tester_dir)
    rom = root / "mbctest.gb"
    assert rom.is_file(), f"MBC3 tester ROM not found: {rom}"
    mode = "CGB" if cgb else "DMG"
    case = f"{rom.name} [{mode}]"
    rom_size = rom.stat().st_size
    if rom_size % 0x4000:
        failure = AssertionError(f"{rom.name} has invalid length {rom_size:#x}; expected a multiple of 0x4000 bytes")
    else:
        pyboy = PyBoy(str(rom), window="null", cgb=cgb, sound_emulated=False)
        pyboy.set_emulation_speed(0)
        failure = None
        try:
            _boot_to_cartridge(pyboy)
            # The packaged reference matches on the 41st frame after handoff.
            pyboy.tick(41, True, False)
            reference = root / f"mbc3-tester-{name}.png"
            assert_image_matches(pyboy.screen.image, reference, cgb, cgb_compatibility=cgb)
        except AssertionError as error:
            failure = error
        finally:
            pyboy.stop(save=False)
    result = "passed" if failure is None else "failed"
    json_path = Path(MBC3_TESTER_RESULTS)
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
        pytest.xfail(f"{name.upper()}: {failure}")
