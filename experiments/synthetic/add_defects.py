#!/usr/bin/env python3
"""Make defective copies of the synthetic certificates, like real phone photos and scans.

For each clean synth_*.png from generate.py, writes copies with one defect each and adds a
ground-truth row per copy (same answers, the defect in `notes`):

    blur        out of focus (Gaussian blur)
    rotation    photo taken at an angle (2-12 degrees, sometimes 90 degrees), dark table around it
    shadow      hand or phone shadow over part of the page (Augraphy ShadowCast)
    glare       bright reflection washing out part of the text
    low_res     small, heavily compressed image (downscaled + JPEG quality 25)
    stamp       red round stamp printed over the values
    folded      page was folded: creases, a shaded side, halves slightly shifted

    python experiments/synthetic/add_defects.py                    # every defect on every document
    python experiments/synthetic/add_defects.py --per-doc 2 --seed 7
    python experiments/synthetic/add_defects.py --defects blur,glare

Copies are named synth_<n>_<type>_<lang>__<defect>.jpg. A re-run first removes the copies
of the previous run. The truth stays "readable: yes": the defects are strong but a person
can still read every value; check a few files by eye after changing the strength.
"""
from __future__ import annotations

import argparse
import hashlib
import random
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from generate import GROUND_TRUTH, PREFIX, SCANS, Fonts, append_gt_rows, drop_gt_rows, read_gt

DEFECTS = ["blur", "rotation", "shadow", "glare", "low_res", "stamp", "folded"]


def _augraphy():
    try:
        import augraphy.augmentations as aug
    except ImportError as exc:
        raise SystemExit("Augraphy is needed for the shadow defect: pip install augraphy "
                         "(or leave those out with --defects)") from exc
    return aug


def _via_augraphy(img: Image.Image, augmentation) -> Image.Image:
    out = augmentation(np.array(img.convert("RGB"))[:, :, ::-1])   # Augraphy works on BGR arrays
    return Image.fromarray(np.ascontiguousarray(out[:, :, ::-1]))


def blur(img, rng, fonts):
    return img.filter(ImageFilter.GaussianBlur(radius=rng.uniform(1.8, 3.2)))


def rotation(img, rng, fonts):
    angle = 90 * rng.choice([1, -1]) if rng.random() < 0.2 else rng.uniform(2, 12) * rng.choice([1, -1])
    table = tuple(rng.randint(30, 80) for _ in range(3))
    return img.rotate(angle, expand=True, resample=Image.BICUBIC, fillcolor=table)


def shadow(img, rng, fonts):
    aug = _augraphy()
    return _via_augraphy(img, aug.ShadowCast(shadow_opacity_range=(0.4, 0.7), shadow_iterations_range=(1, 1)))


def glare(img, rng, fonts):
    """A bright reflection that washes out part of the page (lamp or window on glossy paper)."""
    w, h = img.size
    yy, xx = np.mgrid[0:h, 0:w]
    cx, cy = rng.uniform(0.25, 0.75) * w, rng.uniform(0.15, 0.5) * h
    sx, sy = rng.uniform(0.2, 0.32) * w, rng.uniform(0.06, 0.12) * h
    strength = rng.uniform(0.9, 0.98)
    alpha = strength * np.exp(-(((xx - cx) / sx) ** 2 + ((yy - cy) / sy) ** 2) / 2)[..., None]
    out = np.asarray(img, dtype=np.float32) * (1 - alpha) + 255 * alpha
    return Image.fromarray(out.clip(0, 255).astype(np.uint8))


def low_res(img, rng, fonts):
    w, h = img.size
    scale = rng.uniform(0.35, 0.5)
    return img.resize((int(w * scale), int(h * scale)), Image.BILINEAR)   # saved at JPEG quality 25


def stamp(img, rng, fonts):
    """A red round stamp over the values (upper half of the page, where the dates are)."""
    w, h = img.size
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    r = int(w * rng.uniform(0.12, 0.16))
    cx, cy = int(w * rng.uniform(0.35, 0.7)), int(h * rng.uniform(0.2, 0.4))
    red = (190, 30, 40, rng.randint(140, 190))
    d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=red, width=max(4, r // 18))
    d.ellipse([cx - r + r // 6, cy - r + r // 6, cx + r - r // 6, cy + r - r // 6], outline=red, width=max(2, r // 40))
    font = fonts.get("bold", max(16, r // 4))
    for text, dy in (("GEPRÜFT", -r // 5), ("CHECKED", r // 5)):
        d.text((cx - d.textlength(text, font=font) / 2, cy + dy - r // 8), text, font=font, fill=red)
    layer = layer.rotate(rng.uniform(-25, 25), center=(cx, cy), resample=Image.BICUBIC)
    return Image.alpha_composite(img.convert("RGBA"), layer).convert("RGB")


def folded(img, rng, fonts):
    """The page was folded in thirds or halves: creases with a shaded side and a slight shift."""
    a = np.asarray(img, dtype=np.float32).copy()
    h, w = a.shape[:2]
    for _ in range(rng.choice([1, 2])):
        vertical = rng.random() < 0.4
        n = w if vertical else h
        pos = int(n * rng.uniform(0.3, 0.7))
        dist = np.arange(n, dtype=np.float32) - pos
        # the side away from the light is a bit darker, darkest right at the crease
        shade = np.where(dist > 0, 1 - rng.uniform(0.04, 0.1) * np.exp(-dist / (n * 0.25)), 1.0)
        shade *= 1 - 0.35 * np.exp(-(dist / 2.5) ** 2)            # the crease line itself
        shade *= 1 + 0.06 * np.exp(-((dist + 5) / 3) ** 2)         # highlight next to it
        a *= shade[None, :, None] if vertical else shade[:, None, None]
        shift = rng.randint(1, 3)                                 # the halves no longer line up exactly
        if vertical:
            a[:, pos:] = np.roll(a[:, pos:], shift, axis=0)
        else:
            a[pos:] = np.roll(a[pos:], shift, axis=1)
    return Image.fromarray(a.clip(0, 255).astype(np.uint8))


APPLY = {"blur": blur, "rotation": rotation, "shadow": shadow, "glare": glare, "low_res": low_res,
         "stamp": stamp, "folded": folded}


def seed_for(file: str, defect: str, seed: int) -> int:
    return int(hashlib.sha256(f"{seed}:{file}:{defect}".encode()).hexdigest()[:8], 16)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--seed", type=int, default=2026)
    ap.add_argument("--defects", default=",".join(DEFECTS), help="comma-separated, from: " + ", ".join(DEFECTS))
    ap.add_argument("--per-doc", type=int, default=0,
                    help="defects per document, picked at random (default 0 = every defect on every document)")
    ap.add_argument("--font", help="regular TrueType font (for the stamp text)")
    ap.add_argument("--bold-font", help="bold TrueType font (for the stamp text)")
    args = ap.parse_args()

    chosen = [d.strip() for d in args.defects.split(",") if d.strip()]
    unknown = [d for d in chosen if d not in APPLY]
    if unknown:
        raise SystemExit(f"unknown defect(s): {', '.join(unknown)}. Choose from: {', '.join(DEFECTS)}")
    fonts = Fonts(args.font, args.bold_font, None)

    for p in SCANS.glob(f"{PREFIX}*__*"):
        p.unlink()
    drop_gt_rows(lambda file: file.startswith(PREFIX) and "__" in file)
    clean = {r["file"]: r for r in read_gt() if r["file"].startswith(PREFIX)}
    if not clean:
        raise SystemExit("No synthetic documents in ground_truth.csv. Run generate.py first.")

    rng = random.Random(args.seed)
    added = []
    for file, truth in sorted(clean.items()):
        src = SCANS / file
        if not src.exists():
            print(f"warning: {file} is in ground_truth.csv but not in scans/, skipped")
            continue
        img = Image.open(src).convert("RGB")
        picks = rng.sample(chosen, min(args.per_doc, len(chosen))) if args.per_doc else chosen
        for defect in picks:
            s = seed_for(file, defect, args.seed)
            random.seed(s)
            np.random.seed(s % 2**32)         # Augraphy draws from both generators
            out = APPLY[defect](img, random.Random(s), fonts)
            name = f"{Path(file).stem}__{defect}.jpg"
            out.convert("RGB").save(SCANS / name, quality=25 if defect == "low_res" else 88)
            note = f"defect={defect}" + (f"; {truth['notes']}" if truth.get("notes") else "")
            added.append({**truth, "file": name, "notes": note})
        print(f"{file}: {', '.join(picks)}")

    append_gt_rows(added)
    counts = {d: sum(r["notes"].startswith(f"defect={d};") or r["notes"] == f"defect={d}" for r in added)
              for d in chosen}
    print(f"\nWrote {len(added)} defective copies to {SCANS} and added them to {GROUND_TRUTH.name}: "
          + ", ".join(f"{d} {n}" for d, n in counts.items()))


if __name__ == "__main__":
    sys.exit(main())
