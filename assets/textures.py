"""All textures of the kitchen, drawn by this script. Surfaces repeat; the pictures of the used plates do not.

Every surface has a colour map (a multiplier around 1, kept as mean 0.8 so it can go up), a normal map and a roughness map."""
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

MEAN = .8                                                              # mean of every colour map; materials divide by it


def noise(n, lo, hi, seed, stretch=1.):
    """Repeating noise with waves between lo and hi per tile, mean 0, deviation 1. stretch > 1 draws it out along x."""
    r = np.random.default_rng(seed); f = np.fft.fft2(r.standard_normal((n, n))); k = np.hypot(np.fft.fftfreq(n)[:, None] * n, np.fft.fftfreq(n)[None] * n * stretch)
    a = np.fft.ifft2(f * ((k >= lo) & (k <= hi)) / np.maximum(k, 1)).real; return (a - a.mean()) / a.std()


def save(a, path, q=90):
    a = np.asarray(a); Image.fromarray((np.clip(a, 0, 1) * 255 + .5).astype(np.uint8)).save(path, **({"quality": q, "subsampling": 0} if str(path).endswith("jpg") else {}))


def normal(h, depth):
    """OpenGL normal map of a repeating height map; depth is the slope scale."""
    dx = (np.roll(h, -1, 1) - np.roll(h, 1, 1)) * depth; dy = (np.roll(h, 1, 0) - np.roll(h, -1, 0)) * depth; n = np.dstack([-dx, -dy, np.ones_like(h)]); return n / np.linalg.norm(n, axis=2, keepdims=True) * .5 + .5


def boards(n, rows, seed, tone, light):
    """Wood: rows of boards along x, each with its own grain and tone."""
    r = np.random.default_rng(seed); grain = noise(n, 2, 60, seed, 14.) * .6 + noise(n, 30, 250, seed + 1, 18.) * .5; k = np.arange(n) * rows // n; rgb = np.zeros((n, n, 3)); h = np.zeros((n, n)); edge = (np.arange(n) * rows / n) % 1
    for i in range(rows):
        g = np.roll(grain, int(r.integers(n)), 1)[k == i]; cut = int(r.integers(n)); x = np.arange(n); t = light * (1 + r.normal(0, .07) + np.where((x - cut) % n < n // 2, r.normal(0, .06), 0)); c = np.array(tone) * (t * (1 + .10 * g))[..., None]; rgb[k == i] = c; gap = np.minimum((x - cut) % n, (x - cut - n // 2) % n) < 2; rgb[np.ix_(k == i, gap)] *= .45; h[k == i] = .15 * g; h[np.ix_(k == i, gap)] = -2
    gap = (edge < rows * 1.5 / n) | (edge > 1 - rows * 1.5 / n); rgb[gap] *= .5; h[gap] = -2; return h, rgb


def surfaces(out):
    n = 1024; N = lambda lo, hi, seed, stretch=1.: noise(n, lo, hi, seed, stretch); vein = np.clip(1 - 9 * np.abs(N(1, 9, 50) + .25 * N(9, 60, 51)), 0, 1) * np.clip(N(1, 5, 52) + .3, 0, 1); white = np.array([.80, .79, .765]) * (1 + .012 * N(1, 10, 53) + .01 * N(60, 300, 54) - .16 * vein)[..., None]; t = np.arange(n) * 2 * np.pi * 64 / n; weave = np.sin(t)[:, None] * np.sin(t)[None] + .4 * N(20, 200, 55)
    sets = {"paint": (N(80, 300, 5), .02, .012 * N(2, 10, 6), .04 * N(2, 20, 7)), "metal": (N(20, 400, 10, .06), .04, .04 * N(10, 300, 11, .06), .07 * N(4, 60, 12, .1)), "wall": (N(30, 300, 16), .04, .015 * N(1, 8, 17), .03 * N(2, 20, 18)), "cloth": (weave, .25, .06 * weave + .04 * N(2, 20, 19), .02 * weave),
            "stone": (.05 * N(60, 300, 56), .02, white, .03 * N(2, 20, 57) + .05 * vein), "plank": (*boards(n, 8, 60, (.47, .35, .235), 1.), .08 * N(4, 90, 62, 10.)), "oak": (*boards(n, 5, 70, (.40, .245, .12), 1.), .08 * N(4, 90, 72, 10.))}
    for k, v in sets.items():
        h, depth, colour, rough = v if len(v) == 4 else (v[0], .06, v[1], v[2]); colour = np.clip(colour, 0, 1) if colour.ndim == 3 else np.repeat(np.clip(MEAN + colour - colour.mean(), 0, 1)[..., None], 3, 2); save(colour, out / f"{k}_c.jpg"); save(normal(h, depth), out / f"{k}_n.jpg"); save(np.repeat((.5 + np.broadcast_to(rough, (n, n)))[..., None], 3, 2), out / f"{k}_r.jpg")


def used(path, seed, base, band, sauce, crumbs, well):
    """Eating side of a used dish, seen from above: glaze, a band near the rim, cutlery marks, smears of sauce, crumbs. Radius 1 is the rim."""
    n = 1024; r = np.random.default_rng(seed); y, x = np.mgrid[0:n, 0:n] / (n / 2) - 1; q = np.hypot(x, y); c = np.ones((n, n, 3)) * base; c *= (1 - .05 * np.clip((q - well) * 12, 0, 1) * np.clip(1 - (q - well) * 6, 0, 1))[..., None]
    for a, b, k in band:
        m = np.clip((.006 - np.abs(q - (a + b) / 2) + (b - a) / 2) * 200, 0, 1)[..., None]; c = c * (1 - m) + np.array(k) * m
    marks = Image.new("L", (n, n), 0); d = ImageDraw.Draw(marks)
    for _ in range(90):
        u, v, a, l = r.normal(0, .22), r.normal(0, .22), r.normal(.6, .5), r.uniform(.05, .3); d.line([((u + 1) * n / 2, (v + 1) * n / 2), ((u + l * np.cos(a) + 1) * n / 2, (v + l * np.sin(a) + 1) * n / 2)], fill=int(r.uniform(15, 60)))
    c *= 1 - .35 * (np.asarray(marks.filter(ImageFilter.GaussianBlur(.6))) / 255)[..., None]
    for colour, size, count, spread in sauce:                          # smears: short strokes that follow one another, thinned out by noise
        im = Image.new("L", (n, n), 0); d = ImageDraw.Draw(im)
        for _ in range(count):
            u, v, a = r.normal(0, spread), r.normal(0, spread), r.uniform(0, 6.3)
            for _ in range(26):
                w = size * r.uniform(.3, 1); d.ellipse([((u - w + 1) * n / 2), ((v - w * .7 + 1) * n / 2), ((u + w + 1) * n / 2), ((v + w * .7 + 1) * n / 2)], fill=int(r.uniform(90, 230))); a += r.normal(0, .25); u += .022 * np.cos(a); v += .022 * np.sin(a)
        m = np.asarray(im.filter(ImageFilter.GaussianBlur(5))) / 255 * np.clip(.62 + .45 * noise(n, 3, 40, int(r.integers(9999)), .5) + .2 * noise(n, 40, 200, int(r.integers(9999))), 0, 1) * (q < .97); c = c * (1 - m[..., None]) + np.array(colour) * m[..., None]
    im = Image.fromarray((np.clip(c, 0, 1) * 255).astype(np.uint8)); d = ImageDraw.Draw(im)
    for _ in range(crumbs):
        u, v, w = *r.normal(0, .33, 2), r.uniform(.002, .008); k = r.uniform(.55, 1.1)
        if np.hypot(u, v) < .92:
            d.polygon([((u + w * r.uniform(.5, 1) * np.cos(t) + 1) * n / 2, (v + w * r.uniform(.5, 1) * np.sin(t) + 1) * n / 2) for t in np.linspace(0, 5.3, 6)], fill=tuple(int(255 * k * z) for z in (.62, .42, .22)))
    im.save(path, quality=90, subsampling=0)


def outside(path):
    """What the window shows: sky over a garden, out of focus."""
    n = 512; r = np.random.default_rng(12); im = Image.new("RGB", (n, n)); d = ImageDraw.Draw(im)
    for y in range(n):
        k = y / n; d.line([(0, y), (n, y)], fill=tuple(int(255 * (a + (b - a) * k)) for a, b in ((.62, .90), (.76, .93), (.92, .95))))
    for low, count, size, tone in ((330, 60, 60, (.55, .59, .52)), (390, 90, 45, (.37, .43, .33)), (470, 120, 40, (.26, .31, .22))):       # far trees, near trees, hedge
        for _ in range(count):
            x, y, w, k = r.uniform(-30, n + 30), low + r.normal(0, 26), size * r.uniform(.5, 1.2), r.uniform(.75, 1.35); d.ellipse([x - w, y - w * .8, x + w, y + w * .8 + 200], fill=tuple(int(255 * min(1, c * k)) for c in tone))
    im.filter(ImageFilter.GaussianBlur(7)).save(path, quality=90)


def build(out):
    out.mkdir(parents=True, exist_ok=True); surfaces(out); outside(out / "outside.jpg"); white, blue, red, gravy, green, milk = (.90, .895, .875), (.16, .27, .47), (.62, .13, .04), (.40, .22, .08), (.24, .33, .08), (.86, .80, .66); sage, line = (.55, .65, .57), (.33, .43, .36)
    used(out / "dinner_a.jpg", 1, white, [(.945, .965, blue), (.900, .906, blue)], [(red, .05, 5, .22), (gravy, .035, 3, .25)], 40, .63); used(out / "dinner_b.jpg", 2, white, [(.945, .965, blue), (.900, .906, blue)], [(gravy, .06, 4, .22), (green, .03, 4, .28)], 25, .63)
    used(out / "side_a.jpg", 3, sage, [(.93, .96, line)], [(milk, .05, 3, .2)], 90, .60); used(out / "side_b.jpg", 4, sage, [(.93, .96, line)], [(red, .04, 3, .25)], 60, .60); used(out / "bowl_a.jpg", 5, (.20, .33, .55), [(.95, 1.0, (.80, .75, .66))], [(milk, .08, 5, .25)], 20, .47)


if __name__ == "__main__":
    build(Path(sys.argv[1]))
