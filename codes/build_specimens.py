"""Cut the pressed plants out of open-licensed herbarium sheets. Colors of the plants are not changed."""
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage

ROOT = Path(__file__).resolve().parents[1]
SHEETS = ROOT.parents[2] / "shared/forage_reference_photos/specimens"
OUT = ROOT / "work/pages/specimen"
Image.MAX_IMAGE_PIXELS = None
# Part of the sheet to keep, then labels, rulers and color cards to leave out, as fractions of width and height.
PARTS = {
    "brizantha": [(.08, .02, .94, .975), (.60, .72, .95, 1), (.78, 0, .95, .07), (.3, 0, .68, .035)],
    "decumbens": [(.02, .01, 1, .72), (.88, .27, 1, .62), (.46, .655, 1, .72), (.80, 0, 1, .045)],
    "humidicola": [(.01, .03, .97, .80), (0, .48, .125, .83), (.46, .74, 1, 1), (.80, .69, 1, .8), (.84, 0, 1, .055)],
    "ruziziensis": [(.02, .06, .97, .92), (.68, .74, 1, 1), (.02, .04, .26, .17)],
    "maximus": [(.06, .04, .94, .96), (.60, .62, .95, 1), (.28, 0, .78, .045), (.78, 0, .95, .07)],
    "ciliaris": [(.1, .06, .985, .72), (0, .46, .12, .8), (.8, 0, 1, .1)],
    "purpureus": [(.04, .03, .94, .99), (.58, .74, .95, 1), (.78, 0, .95, .08), (.28, 0, .78, .04)],
    "clandestinus": [(.19, 0, 1, .99), (.6, .76, 1, 1), (.84, 0, 1, .06)],
    "gayana": [(.17, .03, 1, .99), (.73, .63, 1, .745), (.60, .72, 1, 1), (.72, 0, 1, .065), (0, 0, 1, .025)],
    "gayanus": [(.02, .02, .97, .99), (0, .07, .1, .43), (.73, .5, 1, .72), (.5, .715, 1, 1), (.84, 0, 1, .07)],
    "nlemfuensis": [(.07, .03, .88, .87), (.55, .78, 1, 1), (.6, 0, .9, .135), (0, .82, .22, 1)],
    "notatum": [(.03, .068, .95, .915), (.8, .05, 1, .2), (.57, .79, 1, 1)],
    "guianensis": [(.03, .04, .94, .96), (.57, .785, .95, 1), (.78, 0, .95, .08), (.28, 0, .78, .035)],
    "pubescens": [(.0, .04, 1, .73), (0, .455, .1, .8), (.80, 0, 1, .085)],
    "pintoi": [(.08, .1, .86, .8), (.54, .775, 1, 1)],
    "leucocephala": [(.02, .04, .82, .72)],
}


def cut(name):
    im = Image.open(SHEETS / f"{name}.jpg")
    im.draft("RGB", (2200, 3200))
    im = im.convert("RGB")
    im.thumbnail((1500, 2100))
    a = np.asarray(im).astype("float32") / 255
    h, w = a.shape[:2]
    small = np.asarray(im.resize((w // 12, h // 12), Image.Resampling.BOX)).astype("float32") / 255
    paper = np.stack([ndimage.gaussian_filter(ndimage.percentile_filter(small[..., i], 85, size=31), 6) for i in range(3)], -1)
    paper = np.asarray(Image.fromarray((paper * 255).astype("uint8")).resize((w, h), Image.Resampling.BICUBIC)).astype("float32") / 255
    ratio = a / np.maximum(paper, .2)
    dark = 1 - ratio.min(-1)
    alpha = np.clip((dark - .16) / .18, 0, 1)
    alpha = alpha * alpha * (3 - 2 * alpha)
    keep, *drop = PARTS[name]
    mask = np.zeros((h, w), bool)
    mask[int(keep[1] * h):int(keep[3] * h), int(keep[0] * w):int(keep[2] * w)] = True
    for x0, y0, x1, y1 in drop:
        mask[int(y0 * h):int(y1 * h), int(x0 * w):int(x1 * w)] = False
    alpha *= mask
    # Specks of dust and print are small and isolated.
    label, n = ndimage.label(ndimage.binary_dilation(alpha > .3, iterations=3))
    sizes = ndimage.sum_labels(alpha > .3, label, np.arange(n + 1))
    alpha *= (sizes > 260)[label]
    ys, xs = np.nonzero(alpha > .3)
    box = xs.min(), ys.min(), xs.max() + 1, ys.max() + 1
    rgba = Image.fromarray(np.dstack([(np.clip(ratio, 0, 1) * 255), alpha * 255]).astype("uint8"), "RGBA").crop(box)
    rgba.thumbnail((1000, 1300), Image.Resampling.LANCZOS)
    rgba.save(OUT / f"{name}.webp", quality=84, method=6)
    tiny = rgba.copy()
    tiny.thumbnail((190, 230), Image.Resampling.LANCZOS)
    tiny.save(OUT / f"{name}_s.webp", quality=84, method=6)
    return name, rgba.size, (OUT / f"{name}.webp").stat().st_size // 1000


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    with ProcessPoolExecutor(4) as pool:
        done = list(pool.map(cut, PARTS))
    print(done)
    if "preview" in sys.argv:
        page = Image.new("RGB", (8 * 300, 2 * 400), "#efe9da")
        for i, (name, *_) in enumerate(done):
            im = Image.open(OUT / f"{name}.webp")
            im.thumbnail((280, 380))
            page.paste(im, (i % 8 * 300 + 10, i // 8 * 400 + 10), im)
        page.save(sys.argv[-1])
