import json
from pathlib import Path

import pytest

from conftest import download_zip
from pyboy import PyBoy

from .rom_test_utils import _boot_to_cartridge, assert_image_matches


AGE_PASS_REGISTERS = (3, 5, 8, 13, 21, 34)
OVERWRITE_RESULTS = False
AGE_RESULTS = "tests/test_results/age.json"


def _age_cases(rom):
    cases = []
    for reference in sorted(rom.parent.glob(f"{rom.stem}-*.png")):
        suffix = reference.stem[len(rom.stem) + 1 :]
        if suffix.startswith("dmgC"):
            cases.append((False, reference, False))
        elif suffix.startswith("ncm"):
            cases.append((True, reference, True))
        elif suffix.startswith("cgb"):
            cases.append((True, reference, False))
    if cases:
        return cases

    stem = rom.stem
    if "-dmgC-cgb" in stem:
        return [(False, None, False), (True, None, False)]
    if "-dmgC" in stem:
        return [(False, None, False)]
    if "-ncm" in stem:
        return [(True, None, True)]
    if "-cgb" in stem:
        return [(True, None, False)]
    raise AssertionError(f"AGE ROM has no known device mode: {rom.name}")


def pytest_generate_tests(metafunc):
    if "age_case" not in metafunc.fixturenames:
        return

    root = Path("test_roms/age-test-roms")
    download_zip(
        root,
        "https://pyboy.dk/mirror/LICENSE.age-test-roms.txt",
        "https://pyboy.dk/mirror/age-test-roms-v7.0.zip",
    )
    roms = sorted(root.rglob("*.gb"))
    if not roms:
        raise pytest.UsageError("AGE test-ROM archive is empty")

    cases = [
        (
            rom.relative_to(root).as_posix(),
            cgb,
            reference.relative_to(root).as_posix() if reference is not None else None,
            cgb_compatibility,
        )
        for rom in roms
        for cgb, reference, cgb_compatibility in _age_cases(rom)
    ]
    ids = []
    for rom_name, cgb, reference_name, _ in cases:
        case_id = f"{rom_name} [{'CGB' if cgb else 'DMG'}]"
        if reference_name is not None:
            case_id += f" ({Path(reference_name).name})"
        ids.append(case_id)
    metafunc.parametrize("age_case", cases, ids=ids)


def test_age_test_rom(age_case, age_test_roms_dir):
    rom_name, cgb, reference_name, cgb_compatibility = age_case
    root = Path(age_test_roms_dir)
    rom = root / rom_name
    reference = root / reference_name if reference_name is not None else None
    mode = "CGB" if cgb else "DMG"
    case = f"{rom_name} [{mode}]"
    if reference_name is not None:
        case += f" ({Path(reference_name).name})"
    pyboy = PyBoy(str(rom), window="null", cgb=cgb, sound_emulated=False)
    pyboy.set_emulation_speed(0)
    failure = None
    try:
        _boot_to_cartridge(pyboy)
        pyboy.tick(60, reference is not None, False)
        if reference is not None:
            assert_image_matches(pyboy.screen.image, reference, cgb, cgb_compatibility=cgb_compatibility)
        else:
            registers = pyboy.register_file
            hl = registers.HL
            result = (registers.B, registers.C, registers.D, registers.E, hl >> 8, hl & 0xFF)
            assert result == AGE_PASS_REGISTERS, f"register result {result!r}"
    except AssertionError as error:
        failure = error
    finally:
        pyboy.stop(save=False)
    json_path = Path(AGE_RESULTS)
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
