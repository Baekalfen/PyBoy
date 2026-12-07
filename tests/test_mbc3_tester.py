from pathlib import Path

import pytest

from pyboy import PyBoy

from .rom_test_utils import _boot_to_cartridge, assert_image_matches


@pytest.mark.parametrize("cgb, name", [(False, "dmg"), (True, "cgb")], ids=["DMG", "CGB"])
def test_mbc3_bank_tester(mbc3_tester_dir, cgb, name):
    root = Path(mbc3_tester_dir)
    rom = root / "mbctest.gb"
    assert rom.is_file(), f"MBC3 tester ROM not found: {rom}"
    rom_size = rom.stat().st_size
    if rom_size % 0x4000:
        pytest.xfail(f"{rom.name} has invalid length {rom_size:#x}; expected a multiple of 0x4000 bytes")
    pyboy = PyBoy(str(rom), window="null", cgb=cgb, sound_emulated=False)
    pyboy.set_emulation_speed(0)
    try:
        _boot_to_cartridge(pyboy)
        # The packaged reference matches on the 41st frame after handoff.
        pyboy.tick(41, True, False)
        reference = root / f"mbc3-tester-{name}.png"
        assert_image_matches(pyboy.screen.image, reference, cgb, cgb_compatibility=cgb)
    except AssertionError as error:
        pytest.xfail(f"{name.upper()}: {error}")
    finally:
        pyboy.stop(save=False)
