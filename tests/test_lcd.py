#
# License: See LICENSE.md file
# GitHub: https://github.com/Baekalfen/PyBoy
#

import io

import pytest

import numpy as np
from pyboy import PyBoy
from pyboy.core.lcd import FastLCD, FastRenderer, LCD, Renderer
from pyboy.utils import cython_compiled, INTR_LCDC, FRAME_CYCLES

color_palette = (0xFFFFFF, 0x999999, 0x555555, 0x000000)
cgb_color_palette = (
    (0xFFFFFF, 0x7BFF31, 0x0063C5, 0x000000),
    (0xFFFFFF, 0xFF8484, 0xFF8484, 0x000000),
    (0xFFFFFF, 0xFF8484, 0xFF8484, 0x000000),
)


@pytest.mark.skipif(cython_compiled, reason="This test requires access to internal registers not available in Cython")
def test_fast_mode_selects_matching_lcd_renderer(default_rom):
    pyboy = PyBoy(default_rom, window="null")
    try:
        assert type(pyboy.mb.lcd) is LCD
        assert type(pyboy.mb.lcd.renderer) is Renderer
    finally:
        pyboy.stop(save=False)

    pyboy = PyBoy(default_rom, window="null", fast_mode=True)
    try:
        assert type(pyboy.mb.lcd) is FastLCD
        assert type(pyboy.mb.lcd.renderer) is FastRenderer
    finally:
        pyboy.stop(save=False)


def test_fast_mode_render_after_skipped_frames(default_rom):
    rendered_pyboy = PyBoy(default_rom, window="null", fast_mode=True)
    skipped_pyboy = PyBoy(default_rom, window="null", fast_mode=True)
    try:
        for _ in range(31):
            rendered_pyboy.tick(1, True, False)

        skipped_pyboy.tick(30, False, False)
        skipped_pyboy.tick(1, True, False)

        np.testing.assert_array_equal(skipped_pyboy.screen.ndarray, rendered_pyboy.screen.ndarray)
    finally:
        rendered_pyboy.stop(save=False)
        skipped_pyboy.stop(save=False)


@pytest.mark.skipif(cython_compiled, reason="This test requires access to internal registers not available in Cython")
def test_cycles_when_enabling_lcd(default_rom):
    pyboy = PyBoy(default_rom, window="null")
    c = 0
    assert pyboy._cycles() == 0

    for n in range(4):  # Specific number of frames where LCDC is disabled on boot.
        pyboy.tick(1)
        print("cycles for frame:", pyboy._cycles() - c)
        assert pyboy._cycles() - c == FRAME_CYCLES
        assert not pyboy.mb.lcd._LCDC.lcd_enable
        assert pyboy.mb.lcd.LY == 0
        c = pyboy._cycles()

    pyboy.tick(1, True)  # Enable render to check blank screen
    assert np.all(pyboy.screen.ndarray == 255)
    print("cycles for frame:", pyboy._cycles() - c)
    assert pyboy.mb.lcd._LCDC.lcd_enable
    assert pyboy._cycles() - c == 17016  # Specific cycles when LCD is reenabled, and tick-frame is flushed.

    # When disabling LCD, we still do the write to set_lcdc before accounting for the 8-cycle opcode.
    # These 8 cycles are placed on the closing frame and we start on a clean slate.
    assert pyboy.mb.lcd.clock == 0
    assert pyboy.mb.lcd.clock_target == 76

    # Because the LCD should never render the first frame after enabling LCDC
    # We should always see a white (disabled) screen.
    c = pyboy._cycles()
    pyboy.tick(1, True)
    assert np.all(pyboy.screen.ndarray == 255)
    assert abs((pyboy._cycles() - c) - FRAME_CYCLES) <= 20, "Frame cycles should be within maximum possible overshoot"

    c = pyboy._cycles()
    pyboy.tick(1, True)
    assert not np.all(pyboy.screen.ndarray == 255)
    assert abs((pyboy._cycles() - c) - FRAME_CYCLES) <= 20, "Frame cycles should be within maximum possible overshoot"

    # We expect a new frame to be calulated immediately as per "cycle accurate"?
    for n in range(200):
        pyboy.mb.lcd.frame_done = False
        c = pyboy._cycles()
        pyboy.tick(1)
        print("cycles for frame:", pyboy._cycles() - c)
        assert (
            abs((pyboy._cycles() - c) - FRAME_CYCLES) <= 20
        ), "Frame cycles should be within maximum possible overshoot"

    c = pyboy._cycles()
    assert (
        c - 17016
    ) // FRAME_CYCLES == 206, "Expected 206 frames worth of cycles plus the odd cycles when turning LCD on"
    assert (c - 17016) % FRAME_CYCLES <= 20, "Expected the only remainder to be within the maximum overshoot of a frame"


@pytest.mark.skipif(cython_compiled, reason="This test requires access to internal registers not available in Cython")
def test_cycles_when_disabling_lcd(default_rom):
    pyboy = PyBoy(default_rom, window="null", symbols="extras/default_rom/default_rom.sym", log_level="DEBUG")
    pyboy.tick(60, False, False)

    def hook(context):
        if context[0].memory[0xFF40] & 0x80:
            context[0].memory[0xFF40] &= 0b0111_1111  # Disable LCD
            context[1] += 1
            print("frame count", context[0].frame_count)
            # if context[1] > 1:
            #     breakpoint()
            pass
            # breakpoint()

    context = [pyboy, 0]
    pyboy.hook_register(None, "Main.inner_loop", hook, context)

    # Hook will disable in VBLANK, but continue until full frame is done.
    while not context[1]:
        c = pyboy._cycles()
        pyboy.tick(1, False, False)

    assert context[1] == 1
    assert not pyboy.mb.lcd._LCDC.lcd_enable

    cycles = pyboy._cycles() - c
    # Should actually be significantly lower than FRAME_CYCLES, as we disabled LCD early in VBLANK
    assert cycles <= FRAME_CYCLES
    # Fragile, but used as sanity check for now
    assert cycles // 456 == 146

    # Next cycle should be a full FRAME_CYCLE, as it's just a regular frame with LCD disabled
    c = pyboy._cycles()
    pyboy.tick(1, False, False)
    assert abs((pyboy._cycles() - c) - FRAME_CYCLES) <= 20, "Frame cycles should be within maximum possible overshoot"


def test_firstwhite(firstwhite_file):
    pyboy = PyBoy(firstwhite_file, window="null")
    pyboy.tick(120, True)
    for _ in range(30):
        # Because the LCD should never render the first frame after enabling LCDC
        # We should always see a white (disabled) screen.
        pyboy.tick(1, True)
        assert np.all(pyboy.screen.ndarray == 255)


@pytest.mark.skipif(cython_compiled, reason="This test requires access to internal registers not available in Cython")
def test_saveload_cycles(default_rom):
    pyboy = PyBoy(default_rom, window="null")

    print(pyboy.mb.lcd._cycles_to_frame, pyboy.mb.lcd.clock, pyboy.mb.lcd.clock_target)

    for _ in range(120):
        pyboy.tick(1, False, False)
        print(pyboy.mb.lcd._cycles_to_frame, pyboy.mb.lcd.clock, pyboy.mb.lcd.clock_target)
        assert (
            pyboy.mb.lcd._cycles_to_frame >= 0
        )  # Could be slightly negative? >= -20? (longest opcode 24, minus 4 as the minimum missing before 0)
        assert pyboy.mb.lcd.clock >= 0
        assert pyboy.mb.lcd.clock_target >= 0

    saved_state = io.BytesIO()
    pyboy.save_state(saved_state)

    pyboy.tick(10, False, False)  # Any unaccounted cycles will be offset

    # Load
    saved_state.seek(0)
    pyboy.load_state(saved_state)

    assert pyboy.mb.lcd._cycles_to_frame >= 0
    assert pyboy.mb.lcd.clock >= 0
    assert pyboy.mb.lcd.clock_target >= 0


@pytest.mark.skipif(cython_compiled, reason="This test requires access to internal registers not available in Cython")
class TestLCD:
    @pytest.mark.parametrize(
        ("cgb", "cgb_mode"),
        ((False, False), (True, True)),
    )
    def test_fast_mode_folds_mode2_into_mode3(self, cgb, cgb_mode):
        lcd = FastLCD(cgb, cgb_mode, color_palette, cgb_color_palette)
        lcd.set_lcdc(1 << 7)
        lcd.reset = False
        lcd.first_frame = False
        lcd.clock = 0
        lcd.clock_target = 1
        lcd.last_cycles = 0
        lcd.LY = 4
        lcd._STAT.set_mode(0)
        lcd.next_stat_mode = 3

        lcd.tick(1)
        assert lcd._STAT._mode == 3
        assert lcd.LY == 5
        assert lcd._cycles_to_interrupt == 252

        lcd.tick(1 + 252)
        assert lcd._STAT._mode == 0
        assert lcd.LY == 5
        assert lcd._cycles_to_interrupt == 204

        lcd.tick(1 + 252 + 204)
        assert lcd._STAT._mode == 3
        assert lcd.LY == 6
        assert lcd._cycles_to_interrupt == 252

    def test_fast_mode_uses_fixed_cycles_for_mode0_queries(self):
        lcd = FastLCD(True, True, color_palette, cgb_color_palette)
        lcd.clock = 40
        lcd.clock_target = 100
        lcd._STAT.set_mode(2)
        assert lcd.cycles_to_mode0() == 60 + 172

        lcd.LY = 144
        lcd._STAT.set_mode(1)
        assert lcd.cycles_to_mode0() == 60 + 456 * 9 + 80 + 172

    def test_fast_mode_does_not_pretrigger_vblank_stat(self):
        lcd = FastLCD(True, True, color_palette, cgb_color_palette)
        lcd.set_lcdc(1 << 7)
        lcd.reset = False
        lcd.first_frame = False
        lcd.clock = 0
        lcd.clock_target = 100
        lcd.last_cycles = 0
        lcd.LY = 143
        lcd._STAT.set_mode(0)
        lcd._STAT.value |= 0x20
        lcd.next_stat_mode = 1

        assert lcd.tick(96) == 0
        assert lcd.stat_transition == 0
        assert lcd._cycles_to_interrupt == 4

    def test_set_stat_mode(self):
        lcd = LCD(False, False, color_palette, cgb_color_palette)
        lcd._STAT._mode = 2  # Set mode 2 manually
        assert lcd._STAT._mode == 2  # Init value
        assert lcd._STAT.set_mode(2) == 0  # Already set

        lcd._STAT._mode = 0  # Set any mode that isn't 1
        assert lcd._STAT.set_mode(1) == 0  # Newly set, but no interrupt

        lcd._STAT._mode = 0  # Set any mode that isn't 1
        lcd._STAT.set(1 << (1 + 3))  # Set mode 1 as interrupting
        assert lcd._STAT.set_mode(1) == INTR_LCDC  # Newly set, now interrupting

    def test_stat_register(self):
        # The Cycle Accurate Game Boy Docs
        # "Bit 7 is unused and always returns '1'. Bits 0-2 return '0' when the LCD is off."
        # 3 LSB are read-only

        lcd = LCD(False, False, color_palette, cgb_color_palette)
        lcd.set_lcdc(0b1000_0000)  # Turn on LCD. Don't care about rest of the flags
        lcd._STAT.value &= 0b11111000  # Force LY=LYC and mode bits to 0
        lcd._STAT.set(
            0b0111_1111
        )  # Try to clear top bit, to check that it still returns 1. Try setting 3 LSB (read-only).
        assert (lcd._STAT.value & 0b1000_0000) == 0x80  # LCD on bit (read-only) will not be affected
        assert (lcd._STAT.value & 0b0000_0111) == 0b000

        assert (lcd._STAT.value & 0b11) == 0b00  # Check that we can read out screen mode
        lcd._STAT.set_mode(2)
        assert (lcd._STAT.value & 0b11) == 0b10  # Check that we can read out screen mode

        # lcd._STAT.set(0b0111_1111) # Clear top bit, to check that it still returns 1

    def test_check_lyc(self):
        lcd = LCD(False, False, color_palette, cgb_color_palette)

        lcd.LYC = 0
        lcd.LY = 0
        assert not lcd._STAT.value & 0b100  # LYC flag not set
        assert lcd._STAT.update_LYC(lcd.LYC, lcd.LY) == 0  # Interrupts not enabled
        assert lcd._STAT.value & 0b100  # LYC flag set

        lcd.LYC = 0
        lcd.LY = 1
        assert lcd._STAT.update_LYC(lcd.LYC, lcd.LY) == 0  # LYC!=LY, and no interrupts enabled
        assert not lcd._STAT.value & 0b100  # LYC flag automatically cleared

        lcd.LYC = 0
        lcd.LY = 0
        lcd._STAT.set(0b0100_0000)  # Enable LYC==LY interrupt
        assert not (lcd._STAT.value & 0b100)  # LYC flag not set
        assert lcd._STAT.update_LYC(lcd.LYC, lcd.LY) == INTR_LCDC  # Trigger on seting LYC flag
        assert lcd._STAT.update_LYC(lcd.LYC, lcd.LY) == 0  # The interrupt line is already asserted
        assert lcd._STAT.value & 0b100  # LYC flag set

    def test_frame_cycles_disabled(self):
        lcd = LCD(False, False, color_palette, cgb_color_palette)
        assert not lcd._LCDC.lcd_enable

        assert lcd.clock == 0
        assert lcd.clock_target == FRAME_CYCLES
        assert lcd._cycles_to_interrupt == 0
        assert lcd._cycles_to_frame == FRAME_CYCLES

        lcd.tick(FRAME_CYCLES - 1)
        assert lcd.clock == FRAME_CYCLES - 1
        assert lcd.clock_target == FRAME_CYCLES
        assert lcd._cycles_to_interrupt == 1
        assert lcd._cycles_to_frame == 1

        lcd.tick(FRAME_CYCLES)
        assert lcd.clock == 0
        assert lcd.clock_target == FRAME_CYCLES
        assert lcd._cycles_to_interrupt == FRAME_CYCLES
        assert lcd._cycles_to_frame == FRAME_CYCLES

    def test_frame_cycles_toggle_on(self):
        lcd = LCD(False, False, color_palette, cgb_color_palette)
        assert not lcd._LCDC.lcd_enable

        lcd.set_lcdc(1 << 7)  # Enable LCD
        lcd.tick(FRAME_CYCLES - 1000)
        assert lcd._LCDC.lcd_enable

        # Whatever clock for outstanding blank frame is flushed
        assert lcd.clock == 0
        assert lcd.frame_done
        assert lcd.first_frame

        lcd.tick(FRAME_CYCLES - 1000 + 1)  # Tick 1 cycles to update stat mode, clock target, _cycles_to_...
        assert lcd._STAT._mode == 0  # LCD startup begins in mode 0
        assert lcd.clock_target == 76
        assert lcd._cycles_to_interrupt == 76 - 1
        assert lcd._cycles_to_frame == FRAME_CYCLES - 1

    def test_frame_cycles_enabled(self):
        lcd = LCD(False, False, color_palette, cgb_color_palette)
        lcd.set_lcdc(1 << 7)  # Enable LCD
        assert lcd._LCDC.lcd_enable

        pre_ticks = 1
        lcd.tick(pre_ticks)  # Need to tick to update registers

        assert lcd.clock == 0
        assert lcd.clock_target == 76  # LCD startup mode 0
        assert lcd._cycles_to_interrupt == 76
        assert lcd._cycles_to_frame == FRAME_CYCLES
        assert lcd.frame_done  # When initially enable the LCD, we flush the frame
        lcd.frame_done = False  # frame_done is reset from MB

        for i, cycle in enumerate(range(pre_ticks, FRAME_CYCLES - 1 + pre_ticks)):
            lcd.tick(cycle)  # Progresses cycles to new absolute cycles. NOT RELATIVE!
            assert lcd._cycles_to_frame == FRAME_CYCLES - i
            assert not lcd.frame_done

        # We should now be in a state of 1 cycle left, and frame not done!
        lcd.tick(FRAME_CYCLES + pre_ticks)
        assert lcd.clock == 0
        assert lcd.clock_target == 80  # STAT mode 2
        assert lcd._cycles_to_interrupt == 80
        assert lcd._cycles_to_frame == FRAME_CYCLES
        assert lcd.frame_done  # We just exactly close the frame

    def test_frame_cycles_enabled_overshoot(self):
        lcd = LCD(False, False, color_palette, cgb_color_palette)
        lcd.set_lcdc(1 << 7)  # Enable LCD
        assert lcd._LCDC.lcd_enable

        # The maximum possible overshoot. Longest opcode is 24 cycles, minus 4, as the smallest missing cycles
        lcd.tick(FRAME_CYCLES + 20)

    def test_frame_cycles_toggle_off(self):
        lcd = LCD(False, False, color_palette, cgb_color_palette)
        assert not lcd._LCDC.lcd_enable

        lcd.tick(FRAME_CYCLES - 1000)
        lcd.set_lcdc(1 << 7)  # Enable LCD
        assert lcd._LCDC.lcd_enable

        # 1. Run until part of VBLANK
        # 2. Disabled LCD
        # 3. Clock gets reset
        # 4. Reenable LCD
        # 5. The cycles between LY 144 and 153 from the first frame are lost

        # Enable should start immediately

        # Disable in VBLANK, but continue until full frame is done.

        # Check one blank frame after enabling, but it should be progressing and increase LCD registers (cycles, LY, LYC)
        # https://forums.nesdev.org/viewtopic.php?f=20&t=18023

    def test_frame_cycles_double_speed(self):
        lcd = LCD(True, True, color_palette, cgb_color_palette)
        lcd.set_lcdc(1 << 7)  # Enable LCD
        assert lcd._LCDC.lcd_enable

        lcd.speed_shift = 1  # Emulation CGB double speed mode. Now we need twice as many cycles on .tick() as before.

        pre_ticks = 2
        lcd.tick(pre_ticks)  # Need to tick to update registers

        assert lcd.clock == 0
        # NOTE: CGB double speed: clock_target is internal and shows normal timings
        assert lcd.clock_target == 76  # LCD startup mode 0
        # NOTE: CGB double speed: _cycles_to_interrupt is external and shows double timings
        assert lcd._cycles_to_interrupt == 76 * 2
        assert lcd._cycles_to_frame == FRAME_CYCLES * 2
        assert lcd.frame_done  # When initially enable the LCD, we flush the frame
        lcd.frame_done = False  # frame_done is reset from MB

        for i, cycle in enumerate(
            range(pre_ticks, FRAME_CYCLES * 2 - 2 + pre_ticks, 2)
        ):  # Resolution not less than 2 cycles! Real hardware shows no less than 4...
            lcd.tick(cycle)  # Progresses cycles to new absolute cycles. NOT RELATIVE!
            assert lcd._cycles_to_frame == FRAME_CYCLES * 2 - i * 2
            assert not lcd.frame_done

        # We should now be in a state of 1 cycle left, and frame not done!
        lcd.tick(FRAME_CYCLES * 2 + pre_ticks)
        assert lcd.clock == 0
        # NOTE: CGB double speed: clock_target is internal and shows normal timings
        assert lcd.clock_target == 80  # STAT mode 2
        # NOTE: CGB double speed: _cycles_to_interrupt is external and shows double timings
        assert lcd._cycles_to_interrupt == 80 * 2
        assert lcd._cycles_to_frame == FRAME_CYCLES * 2
        assert lcd.frame_done  # We just exactly close the frame

    def test_frame_cycles_modes(self):
        lcd = LCD(False, False, color_palette, cgb_color_palette)
        lcd.set_lcdc(1 << 7)  # Enable LCD
        assert lcd._LCDC.lcd_enable

        pre_ticks = 1
        lcd.tick(pre_ticks)  # Need to tick to update registers
        lcd.frame_done = False  # frame_done is reset from MB

        for cycle in range(pre_ticks + 1, FRAME_CYCLES + pre_ticks + 1):
            lcd.tick(cycle)
        assert lcd.frame_done

        # Check steady-state mode timing after the startup frame.
        lcd.frame_done = False
        start = FRAME_CYCLES + pre_ticks

        for i, cycle in enumerate(range(start, start + FRAME_CYCLES - 1)):
            lcd.tick(cycle)  # Progresses cycles to new absolute cycles. NOT RELATIVE!
            assert lcd.clock == i
            assert lcd._cycles_to_frame == FRAME_CYCLES - i
            assert not lcd.frame_done

            ly = lcd.clock // 456
            if ly == 153:
                # On DMG, LY reads 0 for the whole last VBlank line: the 4-dot
                # clock granularity places the LY=153 drop at the line boundary
                expected_ly = 0
            else:
                expected_ly = ly + int(ly < 143 and lcd.clock % 456 >= 452)
            assert lcd.LY == expected_ly
            if ly < 144:
                ly_remainder = lcd.clock % 456
                if ly_remainder < 80:
                    assert lcd._STAT._mode == 2
                    assert lcd.cycles_to_mode0() == 456 - 204 - ly_remainder
                elif ly_remainder < 80 + 172:
                    assert lcd._STAT._mode == 3
                    assert lcd.cycles_to_mode0() == 456 - 204 - ly_remainder
                elif ly_remainder < 80 + 172 + 204:
                    assert lcd._STAT._mode == 0  # HBLANK
                    assert lcd.cycles_to_mode0() == 0
                else:
                    assert None, "Invalid STAT mode for LY and clock"
            else:
                ly_remainder = lcd.clock % 456
                assert lcd._STAT._mode == 1  # VBLANK
                # LY reads 0 for the whole last VBlank line on DMG, so the
                # remaining VBlank lines are counted from the internal line
                # number instead of the LY register.
                assert lcd.cycles_to_mode0() == 456 * (153 - ly + 1) + (456 - 204 - ly_remainder)

    def test_cycles_to_mode0_skips_sprite_scan_when_result_is_fixed(self, monkeypatch):
        lcd = LCD(False, False, color_palette, cgb_color_palette)

        def unexpected_sprite_scan(_ly):
            pytest.fail("Mode 0 and mode 3 deadlines do not depend on sprite timing")

        monkeypatch.setattr(lcd, "_mode3_timing_adjustment", unexpected_sprite_scan)
        lcd._STAT.set_mode(0)
        assert lcd.cycles_to_mode0() == 0
        lcd._STAT.set_mode(3)
        assert lcd.cycles_to_mode0() == FRAME_CYCLES


@pytest.mark.skipif(cython_compiled, reason="This test requires access to internal registers not available in Cython")
class TestRenderer:
    def test_colorcode_example(self):
        renderer = Renderer(None, False)

        # Color of the first pixel is 0b10
        # | Color of the second pixel is 0b01
        # v v
        # 1 0 0 1 0 0 0 1 <- byte1
        # 0 1 1 1 1 1 0 0 <- byte2
        b1_l = 0b0001
        b1_h = 0b1001
        b2_l = 0b1100
        b2_h = 0b0111
        assert renderer.colorcode_table[(b2_l << 4) | b1_l] == 0x01_00_02_02
        assert renderer.colorcode_table[(b2_h << 4) | b1_h] == 0x03_02_02_01

    def test_colorcode_table(self):
        def legacy_color_code(byte1, byte2, offset):
            """Convert 2 bytes into color code at a given offset.

            The colors are 2 bit and are found like this:

            Color of the first pixel is 0b10
            | Color of the second pixel is 0b01
            v v
            1 0 0 1 0 0 0 1 <- byte1
            0 1 1 1 1 1 0 0 <- byte2
            """
            return (((byte2 >> (offset)) & 0b1) << 1) + ((byte1 >> (offset)) & 0b1)

        renderer = Renderer(None, False)

        for byte1 in range(0x100):
            for byte2 in range(0x100):
                colorcode_low = renderer.colorcode_table[(byte1 & 0xF) | ((byte2 & 0xF) << 4)]
                colorcode_high = renderer.colorcode_table[((byte1 >> 4) & 0xF) | (byte2 & 0xF0)]
                for offset in range(4):
                    assert (colorcode_low >> (3 - offset) * 8) & 0xFF == legacy_color_code(byte1, byte2, offset)
                    assert (colorcode_high >> (3 - offset) * 8) & 0xFF == legacy_color_code(byte1, byte2, offset + 4)


@pytest.mark.parametrize("cgb, expect_stat_irq", [(False, True), (True, False)])
def test_dmg_stat_write_quirk(default_rom, cgb, expect_stat_irq):
    # On DMG hardware, writing STAT raises a STAT interrupt during HBlank, VBlank or LY=LYC, even when the
    # written value enables no interrupt source. CGB hardware doesn't do this.
    # [gbmicrotest/stat_write_glitch_*, Pan Docs "Spurious STAT interrupts"]
    pyboy = PyBoy(default_rom, window="null", cgb=cgb)
    try:
        pyboy.tick(10, False, False)
        assert pyboy.memory[0xFF40] & 0x80  # LCD on
        pyboy.memory[0xFF41] = 0  # No STAT interrupt sources enabled
        pyboy.memory[0xFF45] = pyboy.memory[0xFF44]  # LYC = LY sets the coincidence flag
        assert pyboy.memory[0xFF41] & 0b100
        pyboy.memory[0xFF0F] = 0
        pyboy.memory[0xFF41] = 0
        assert bool(pyboy.memory[0xFF0F] & INTR_LCDC) == expect_stat_irq
    finally:
        pyboy.stop(save=False)


@pytest.mark.parametrize("old_stat, new_stat", [(0x20, 0x20), (0x20, 0x78), (0x78, 0x20), (0x78, 0x78)])
def test_dmg_stat_write_quirk_keeps_mode2_source(tmp_path, old_stat, new_stat):
    # The DMG STAT write quirk only adds interrupt sources for a moment. It must not drop a mode 2 source that is
    # already enabled, or the STAT line falls and rises again and raises an interrupt real hardware never raises.
    # [gambatte/miscmstatirq/m2statwirq_trigger_*]
    # fmt: off
    code = bytes(
        [
            0xF3,  # DI
            0x3E, 0x02, 0xE0, 0xFF,  # IE = STAT
            0x3E, 0xFF, 0xE0, 0x45,  # LYC = 255, so LY never matches
            0x3E, 0x20, 0xE0, 0x41,  # STAT = mode 2 source only, so HALT wakes up at the start of mode 2
            0x06, old_stat, 0x0E, new_stat,  # B = old_stat, C = new_stat
            0xAF, 0xE0, 0x0F,  # IF = 0
            0x76, 0x00,  # HALT: IME is off, so it just wakes up
            0xE0, 0x0F,  # IF = 0
            0x78, 0xE0, 0x41,  # STAT = old_stat, in mode 2
            0x79, 0xE0, 0x41,  # STAT = new_stat, in mode 2
            0xF0, 0x41, 0xE0, 0x81,  # [FF81] = STAT
            0xF0, 0x0F, 0xE0, 0x80,  # [FF80] = IF
            0x18, 0xFE,  # JR to itself
        ]
    )
    # fmt: on
    rom = bytearray(0x8000)
    rom[0x100:0x104] = bytes([0x00, 0xC3, 0x50, 0x01])  # NOP; JP 0x150
    rom[0x150 : 0x150 + len(code)] = code
    rom[0x14D] = -sum(rom[0x134:0x14D]) - 25 & 0xFF  # Header checksum
    rom_path = tmp_path / "stat_mode2.gb"
    rom_path.write_bytes(rom)

    pyboy = PyBoy(str(rom_path), window="null", cgb=False)
    try:
        pyboy.tick(400, False, False)
        assert pyboy.memory[0xFF81] & 0b11 == 2  # Still in mode 2 after the write
        assert not pyboy.memory[0xFF80] & INTR_LCDC
    finally:
        pyboy.stop(save=False)
