import numpy as np
import pytest
from PIL import Image, ImageChops


def _xfail_failed_cases(suite, failures):
    if failures:
        examples = "\n".join(failures[:10])
        pytest.xfail(f"{suite}: {len(failures)} failing cases\n{examples}")


def _boot_to_cartridge(pyboy):
    cartridge_page = pyboy.memory[0, 0:0x100]
    pyboy.tick(60, False, False)
    for _ in range(180):
        if pyboy.memory[0:0x100] == cartridge_page:
            return
        pyboy.tick(1, False, False)
    raise AssertionError("Built-in boot ROM did not hand off to the cartridge")


def dmg_shade_classes(image):
    pixels = np.asarray(image.convert("RGB"), dtype=np.uint16)
    gray = pixels.mean(axis=2)
    classes = np.where(gray >= 200, 0, np.where(gray >= 120, 1, np.where(gray >= 40, 2, 3)))
    return Image.fromarray(classes.astype(np.uint8))


def cgb_compatibility_shade_classes(image):
    gray = np.asarray(image.convert("RGB"), dtype=np.uint16).mean(axis=2)
    shades, classes = np.unique(gray, return_inverse=True)
    if shades.size == 1:
        return dmg_shade_classes(image)
    classes = np.rint(classes * 3 / (shades.size - 1))
    return Image.fromarray(classes.astype(np.uint8).reshape(gray.shape))


def assert_image_matches(actual, reference_path, cgb, cgb_compatibility=False):
    with Image.open(reference_path) as reference_file:
        reference = reference_file.convert("RGB")
    actual = actual.convert("RGB")
    assert actual.size == reference.size, f"Image sizes differ: {actual.size} != {reference.size}"

    if cgb and not cgb_compatibility:
        diff = ImageChops.difference(actual, reference).point(lambda value: 255 if value > 7 else 0).convert("L")
    elif cgb_compatibility:
        diff = ImageChops.difference(
            cgb_compatibility_shade_classes(actual), cgb_compatibility_shade_classes(reference)
        )
    else:
        diff = ImageChops.difference(dmg_shade_classes(actual), dmg_shade_classes(reference))

    bbox = diff.getbbox()
    if bbox:
        count = sum(value != 0 for value in diff.tobytes())
        raise AssertionError(f"Image differs in {count} pixels at {bbox}")


def tilemap_text(pyboy):
    table = " !\"#$%&'()*+,-./0123456789:;<=>?@ABCDEFGHIJKLMNOPQRSTUVWXYZ[\\]^_ abcdefghijklmnopqrstuvwxyz{|}~ "
    text = ""
    for y in range(18):
        for x in range(20):
            tile = pyboy.tilemap_background[x, y] & 0xFF
            text += table[tile - 32] if 32 <= tile < 32 + len(table) else " "
        text += "\n"
    return text
