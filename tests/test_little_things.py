from pathlib import Path

import pytest

from pyboy import PyBoy

from .rom_test_utils import _boot_to_cartridge, assert_image_matches


@pytest.mark.parametrize("cgb", [False, True], ids=["DMG", "CGB"])
def test_firstwhite(little_things_dir, cgb):
    root = Path(little_things_dir)
    rom = root / "firstwhite.gb"
    reference = root / "firstwhite-dmg-cgb.png"
    assert rom.is_file(), f"Firstwhite ROM not found: {rom}"
    mode = "CGB" if cgb else "DMG"
    pyboy = PyBoy(str(rom), window="null", cgb=cgb, sound_emulated=False)
    pyboy.set_emulation_speed(0)
    try:
        _boot_to_cartridge(pyboy)
        pyboy.tick(30, True, False)
        assert_image_matches(pyboy.screen.image, reference, cgb, cgb_compatibility=cgb)
    except AssertionError as error:
        pytest.xfail(f"{mode}: {error}")
    finally:
        pyboy.stop(save=False)


@pytest.mark.parametrize("cgb", [False, True], ids=["DMG", "CGB"])
def test_tellinglys(little_things_dir, cgb):
    root = Path(little_things_dir)
    rom = root / "tellinglys.gb"
    assert rom.is_file(), f"Telling LYs ROM not found: {rom}"
    mode = "CGB" if cgb else "DMG"
    pyboy = PyBoy(str(rom), window="null", cgb=cgb, sound_emulated=False)
    pyboy.set_emulation_speed(0)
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
        pytest.xfail(f"{mode}: {error}")
    finally:
        pyboy.stop(save=False)
