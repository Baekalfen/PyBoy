import io
import json
import re
from pathlib import Path

import numpy as np
from PIL import Image, ImageChops
import pytest

from conftest import download_zip
from pyboy import PyBoy
from pyboy.utils import cython_compiled

from .rom_test_utils import _boot_to_cartridge, assert_image_matches


OVERWRITE_RESULTS = False
GAMBATTE_RESULTS = "tests/test_results/gambatte.json"
saved_state = {}

GAMBATTE_FONT_ROWS = {
    "0": ("........", ".#######", ".#.....#", ".#.....#", ".#.....#", ".#.....#", ".#.....#", ".#######"),
    "1": ("........", "....#...", "....#...", "....#...", "....#...", "....#...", "....#...", "....#..."),
    "2": ("........", ".#######", ".......#", ".......#", ".#######", ".#......", ".#......", ".#######"),
    "3": ("........", ".#######", ".......#", ".......#", "..######", ".......#", ".......#", ".#######"),
    "4": ("........", ".#.....#", ".#.....#", ".#.....#", ".#######", ".......#", ".......#", ".......#"),
    "5": ("........", ".#######", ".#......", ".#......", ".######.", ".......#", ".......#", ".######."),
    "6": ("........", ".#######", ".#......", ".#......", ".#######", ".#.....#", ".#.....#", ".#######"),
    "7": ("........", ".#######", ".......#", "......#.", ".....#..", "....#...", "...#....", "...#...."),
    "8": ("........", "..#####.", ".#.....#", ".#.....#", "..#####.", ".#.....#", ".#.....#", "..#####."),
    "9": ("........", ".#######", ".#.....#", ".#.....#", ".#######", ".......#", ".......#", ".#######"),
    "A": ("........", "....#...", "..#...#.", ".#.....#", ".#######", ".#.....#", ".#.....#", ".#.....#"),
    "B": ("........", ".######.", ".#.....#", ".#.....#", ".######.", ".#.....#", ".#.....#", ".######."),
    "C": ("........", "..#####.", ".#.....#", ".#......", ".#......", ".#......", ".#.....#", "..#####."),
    "D": ("........", ".######.", ".#.....#", ".#.....#", ".#.....#", ".#.....#", ".#.....#", ".######."),
    "E": ("........", ".#######", ".#......", ".#......", ".#######", ".#......", ".#......", ".#######"),
    "F": ("........", ".#######", ".#......", ".#......", ".#######", ".#......", ".#......", ".#......"),
}
GAMBATTE_FONT = {
    tuple(tuple(pixel == "#" for pixel in row) for row in rows): character
    for character, rows in GAMBATTE_FONT_ROWS.items()
}


def _gambatte_result(stem, marker):
    suffix = stem.split(marker, 1)[1]
    if suffix.startswith(("audio0", "audio1")):
        return suffix[:6]
    match = re.match(r"[0-9A-Fa-f]+", suffix)
    assert match, f"Could not read Gambatte result suffix in {stem!r}"
    return match.group(0).upper()


def _gambatte_checks(rom):
    stem = rom.stem
    checks = {False: [], True: []}

    def add(cgb, kind, expected):
        checks[cgb].append((kind, expected))

    if "dmg08_cgb04c_out" in stem:
        expected = _gambatte_result(stem, "dmg08_cgb04c_out")
        kind = "audio" if expected.startswith("audio") else "hex"
        add(False, kind, expected)
        add(True, kind, expected)
    else:
        if "dmg08_out" in stem:
            expected = _gambatte_result(stem, "dmg08_out")
            add(False, "audio" if expected.startswith("audio") else "hex", expected)
        if "cgb04c_out" in stem:
            expected = _gambatte_result(stem, "cgb04c_out")
            add(True, "audio" if expected.startswith("audio") else "hex", expected)
        elif "_out" in stem:
            expected = _gambatte_result(stem, "_out")
            add(True, "audio" if expected.startswith("audio") else "hex", expected)

    for suffix, modes in (
        ("_dmg08_cgb04c.png", (False, True)),
        ("_dmg08.png", (False,)),
        ("_cgb04c.png", (True,)),
    ):
        reference = rom.with_name(f"{stem}{suffix}")
        if reference.is_file():
            for cgb in modes:
                add(cgb, "image", reference)

    return checks


def _decode_gambatte_hex(pyboy, length):
    pixels = pyboy.screen.ndarray[:8, :, :3]
    result = []
    for index in range(length):
        tile = pixels[:, index * 8 : (index + 1) * 8]
        pattern = tuple(tuple(row) for row in (tile.mean(axis=2) < 128))
        result.append(GAMBATTE_FONT.get(pattern, "?"))
    return "".join(result)


def _assert_gambatte_image_matches(actual, reference_path, cgb):
    with Image.open(reference_path) as reference_file:
        reference = np.asarray(reference_file.convert("RGB"), dtype=np.uint16)
    actual = np.asarray(actual.convert("RGB"), dtype=np.uint16)
    assert actual.shape == reference.shape, f"Image sizes differ: {actual.shape} != {reference.shape}"

    if not cgb:
        assert_image_matches(Image.fromarray(actual.astype(np.uint8)), reference_path, False)
        return

    red, green, blue = (actual[:, :, i] >> 3 for i in range(3))
    converted = np.stack(
        (
            (red * 13 + green * 2 + blue) >> 1,
            (green * 3 + blue) << 1,
            (red * 3 + green * 2 + blue * 11) >> 1,
        ),
        axis=2,
    )
    diff = ImageChops.difference(
        Image.fromarray((converted >> 3).astype(np.uint8)),
        Image.fromarray((reference >> 3).astype(np.uint8)),
    )
    assert not diff.getbbox(), f"Gambatte CGB screenshot differs at {diff.getbbox()}"


def pytest_generate_tests(metafunc):
    if "gambatte_case" not in metafunc.fixturenames:
        return

    root = Path("test_roms/gambatte")
    download_zip(root, "https://pyboy.dk/mirror/LICENSE.gambatte.txt", "https://pyboy.dk/mirror/gambatte-v7.0.zip")
    roms = sorted(rom for rom in root.rglob("*") if rom.suffix.lower() in {".gb", ".gbc"})
    cases = []

    for rom in roms:
        for cgb, mode_checks in _gambatte_checks(rom).items():
            if mode_checks:
                cases.append((rom.relative_to(root).as_posix(), cgb, tuple(mode_checks)))

    if not cases:
        raise pytest.UsageError("No Gambatte test ROMs had an upstream result marker or reference image")
    ids = [f"{rom_name} [{'CGB' if cgb else 'DMG'}]" for rom_name, cgb, _ in cases]
    metafunc.parametrize("gambatte_case", cases, ids=ids)


@pytest.mark.skipif(not cython_compiled, reason="Too many tests for PyPy")
def test_gambatte_test_rom(gambatte_case, gambatte_dir):
    rom_name, cgb, mode_checks = gambatte_case
    rom = Path(gambatte_dir) / rom_name
    audio_test = any(kind == "audio" for kind, _ in mode_checks)
    pyboy = PyBoy(str(rom), window="null", cgb=cgb, sound_emulated=audio_test)
    pyboy.set_emulation_speed(0)
    mode = "CGB" if cgb else "DMG"
    failure = None
    try:
        cartridge_page = pyboy.memory[0, 0:0x100]
        with rom.open("rb") as rom_file:
            rom_file.seek(0x147)
            cartridge_header = rom_file.read(3)
        assert len(cartridge_header) == 3, f"ROM header is truncated: {rom}"
        if cartridge_header[0] == 0x00 and cartridge_header[2] == 0x00:
            state_key = (cgb, audio_test)
            if state_key not in saved_state:
                pyboy.tick(59, True, False)
                saved_state[state_key] = io.BytesIO()
                pyboy.save_state(saved_state[state_key])
            else:
                saved_state[state_key].seek(0)
                pyboy.load_state(saved_state[state_key])
            pyboy.tick(1, False, False)
            for _ in range(180):
                if pyboy.memory[0:0x100] == cartridge_page:
                    break
                pyboy.tick(1, False, False)
            else:
                raise AssertionError("Built-in boot ROM did not hand off to the cartridge")
        else:
            _boot_to_cartridge(pyboy)
        pyboy.tick(15, True, audio_test)
        for kind, expected in mode_checks:
            if kind == "audio":
                samples = pyboy.sound.raw_buffer[: pyboy.sound.raw_buffer_head]
                assert samples, "No audio samples were produced"
                silent = all(sample == samples[0] for sample in samples)
                assert silent == (expected == "audio0"), f"audio {expected}, silent={silent}"
            elif kind == "hex":
                actual = _decode_gambatte_hex(pyboy, len(expected))
                assert actual == expected, f"displayed result {actual!r}, expected {expected!r}"
            else:
                _assert_gambatte_image_matches(pyboy.screen.image, expected, cgb)
    except AssertionError as error:
        failure = error
    finally:
        pyboy.stop(save=False)
    case = f"{rom_name} [{mode}]"
    json_path = Path(GAMBATTE_RESULTS)
    result = "passed" if failure is None else "failed"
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
