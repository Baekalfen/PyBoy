#
# License: See LICENSE.md file
# GitHub: https://github.com/Baekalfen/PyBoy
#

import pytest

from pyboy import PyBoy

# GBMicrotest ROMs were checked on real DMG hardware. Each writes 0x01 to 0xFF82 on pass and 0xFF on fail.
# https://github.com/c-sp/gameboy-test-roms/blob/master/src/howto/gbmicrotest.md
STAT_WRITE_GLITCH = [f"stat_write_glitch_l{line}_{case}.gb" for line in (0, 1, 143, 154) for case in "abcd"]
STAT_WRITE_GLITCH.remove("stat_write_glitch_l0_d.gb")  # Not part of the suite
KNOWN_FAILURES = {
    # These two depend on when the VBlank interrupt flag is raised, which is a separate timing difference
    "stat_write_glitch_l143_c.gb",
    "stat_write_glitch_l154_d.gb",
}


@pytest.mark.parametrize("rom", STAT_WRITE_GLITCH)
def test_stat_write_glitch(gbmicrotest_dir, rom):
    if rom in KNOWN_FAILURES:
        pytest.xfail("VBlank interrupt flag timing")
    pyboy = PyBoy(gbmicrotest_dir + rom, window="null", cgb=False)
    pyboy.set_emulation_speed(0)
    pyboy.tick(80, False, False)  # About 66 frames of boot ROM, then the test needs 2
    result = pyboy.memory[0xFF82]
    pyboy.stop(save=False)
    assert result == 0x01, f"{rom}: 0xFF82 = {result:#04x}"
