"""Cuts one real photo into the layers that house.js moves: house, sky, windows, trees, a fallen tree, a hole, a broken house.
Photo: "A light grey house with a dark roof", Roger Starnes Sr, Unsplash License. Run: python make_house.py"""
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

HERE = Path(__file__).parent / "photo"
rnd = np.random.default_rng(7)
LEFT, RIGHT, SMALL = 1600, 400, .75          # extra garden on both sides, and the saved size
src = Image.open(HERE / "original.jpg").convert("RGB")
W, H = src.size
A = np.asarray(src).astype(np.float32)
Y, X = np.mgrid[0:H, 0:W].astype(np.float32)


def poly(points, size=(W, H), blur=0):
    m = Image.new("L", size, 0)
    ImageDraw.Draw(m).polygon([tuple(p) for p in points], fill=255)
    return np.asarray(m.filter(ImageFilter.GaussianBlur(blur)) if blur else m).astype(np.float32) / 255


def blur(a, r):
    if a.ndim == 3:
        return np.dstack([blur(a[..., i], r) for i in range(a.shape[2])])
    top = max(float(a.max()), 1e-6)
    return np.asarray(Image.fromarray((np.clip(a / top, 0, 1) * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(r))).astype(np.float32) / 255 * top


def noise(h, w, cell, rows=4):
    out = np.zeros((h, w), np.float32)
    for k in range(rows):
        c = max(1, cell / 2 ** k)
        g = rnd.random((int(h / c) + 3, int(w / c) + 3)).astype(np.float32)
        out += np.asarray(Image.fromarray(g).resize((w, h), Image.BICUBIC)) / 2 ** (k + 1)
    return out


def step(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


# ---- sky: blue, and never inside the house
HOUSE = [(110, 1105), (395, 862), (430, 884), (700, 890), (706, 650), (1529, 676), (1592, 925), (1775, 921), (1972, 838), (2275, 1155), (2400, 1130), (2400, 1708), (0, 1708), (0, 1165), (110, 1165)]
house = poly(HOUSE)
blue = A[..., 2] - A[..., 0]
full = 92 - 26 * step(200, 900, Y)
sky = np.clip((blue / full - .22) / .62, 0, 1) * (1 - house)
flag = (X > 2115) & (X < 2262) & (Y > 640) & (Y < 1160)
sky = np.where(flag, sky * step(150, 185, A.mean(2)), sky)
sky_colour = np.dstack([np.interp(Y[:, 0], [0, 600, 900], v) for v in ([126, 150, 165], [200, 216, 222], [234, 234, 232])]).reshape(H, 1, 3)
clean = np.clip((A - sky[..., None] * sky_colour) / np.maximum(1 - sky[..., None], .12), 0, 255)
A = np.where(sky[..., None] > .97, np.array([58, 68, 74]), np.minimum(clean, A + 12))
# light left between the leaves would shine at night, so it becomes leaf colour
g = A.mean(2, keepdims=True); near = np.clip(blur((sky > .04).astype(np.float32), 2) * 3, 0, 1)[..., None] * (1 - house)[..., None] * (1 - flag)[..., None]
pale = near * step(70, 120, g) * step(60, 20, (A.max(2) - A.min(2))[..., None]); A = A * (1 - pale) + np.array([58, 64, 40]) * (.7 + g / 400) * pale
cold = near * step(-4, 18, A[..., 2:] - A[..., 1:2] * .9); A = A * (1 - cold) + np.minimum(A, np.array([66, 72, 50])) * cold


# the red pot goes behind plants, so it is not doubled at the seam
patch = A[1330:1426, 172:258].copy(); soft = poly([(8, 8), (78, 8), (78, 90), (8, 90)], (86, 96), 4)[..., None]
A[1330:1426, 84:170] = A[1330:1426, 84:170] * (1 - soft) + patch * soft

# ---- windows
glass = np.zeros((H, W), np.float32)
dark = 1 - step(70, 105, A.mean(2))
for x0, y0, x1, y1, how, strong in [(354, 1131, 432, 1198, "bars", 1), (353, 1204, 430, 1268, "bars", 1), (1142, 897, 1215, 951, "bars", .85), (1141, 957, 1213, 1014, "bars", .85),
                                    (823, 1153, 838, 1302, "dark", .9), (941, 1156, 955, 1302, "dark", .9), (1036, 1141, 1077, 1290, "dark", .95), (1155, 1143, 1234, 1224, "dark", 1), (1303, 1145, 1335, 1250, "dark", .95),
                                    (1408, 1165, 1521, 1314, "dark", 1), (1944, 1165, 2006, 1290, "dark", .7)]:
    r = np.zeros((H, W), np.float32); r[y0:y1, x0:x1] = strong
    if how == "dark":
        r *= dark
    glass = np.maximum(glass, r)
for x in (374, 392, 411):
    glass[1131:1268, x - 1:x + 2] *= .35
for x in (1160, 1179, 1197):
    glass[897:1014, x - 1:x + 2] *= .4
for y, a, b in ((1167, 354, 432), (1236, 353, 430), (926, 1142, 1215), (985, 1141, 1213)):
    glass[y - 1:y + 2, a:b] *= .35
glass = blur(glass, .8)
lamps = np.exp(-((X - 787) ** 2 + (Y - 1158) ** 2) / 90) + np.exp(-((X - 1556) ** 2 + (Y - 1166) ** 2) / 90)
glass = np.clip(glass + lamps, 0, 1)
porch = poly([(745, 1096), (1660, 1112), (1660, 1700), (700, 1700)], blur=26)
glow = blur(glass, 9) * .35 + blur(glass, 34) * 1.1 + blur(glass, 100) * 2.2 * (.35 + .65 * porch)
glow = np.clip(glow, 0, 1)

# ---- leaves that move: all trees behind the house, still near the roof
leaf = (1 - house) * (1 - step(1000, 1160, Y)) * (1 - poly([(2105, 640), (2262, 640), (2262, 1170), (2105, 1170)], blur=8))
sway = np.clip(blur(leaf, 26) * 2 - 1, 0, 1)


# ---- a wider garden
def paste(base, piece, alpha, x, y):
    h, w = alpha.shape; x, y = int(x), int(y)
    a, b, c, d = max(0, -x), max(0, -y), min(w, base.shape[1] - x), min(h, base.shape[0] - y)
    if c <= a or d <= b:
        return
    m = alpha[b:d, a:c, None] if base.ndim == 3 else alpha[b:d, a:c]
    t = base[y + b:y + d, x + a:x + c]
    t[:] = t * (1 - m) + piece[b:d, a:c] * m


def resize(a, w, h):
    if a.ndim == 3:
        return np.dstack([resize(a[..., i], w, h) for i in range(a.shape[2])])
    return np.asarray(Image.fromarray(a.astype(np.float32)).resize((int(w), int(h)), Image.LANCZOS))


TREES = poly([(0, 100), (1060, 100), (1090, 640), (690, 640), (690, 872), (395, 850), (110, 1085), (0, 1150)], blur=5) * (1 - sky)
WW = LEFT + W + RIGHT


def leaves(w, h, seed_box=(0, 620, 130, 1150), n=900, big=(50, 130)):
    """Real leaves from the photo, laid over each other in soft patches."""
    x0, y0, x1, y1 = seed_box; A = globals()["A"].copy(); c = A.max(2, keepdims=True) - A.min(2, keepdims=True); A = np.where((c < 34) & (A.mean(2, keepdims=True) > 62), np.array([44, 50, 30], np.float32), A); out = np.zeros((h, w, 3), np.float32) + np.array([40, 46, 26])
    for _ in range(n):
        s = int(rnd.integers(*big)); s = min(s, x1 - x0 - 1, y1 - y0 - 1); a, b = int(rnd.integers(x0, x1 - s)), int(rnd.integers(y0, y1 - s))
        p = A[b:b + s, a:a + s]; q = np.linspace(-1, 1, s); m = step(1, .45, np.hypot(q[None], q[:, None]) + .5 * (noise(s, s, s / 3, 2) - .4))
        if rnd.random() < .5:
            p = p[:, ::-1]
        g = p.mean(2, keepdims=True); p = np.where(g > 105, p * 105 / np.maximum(g, 1), p)
        paste(out, p, m, rnd.integers(-s // 2, w), rnd.integers(-s // 2, h))
    return out


wide = np.zeros((H, WW, 3), np.float32); wsky = np.ones((H, WW), np.float32); wleaf = np.zeros((H, WW), np.float32)
wide[:, LEFT:LEFT + W] = A
fog = np.array([112, 122, 124], np.float32)
piece, cut = A[100:1150, 0:1090], TREES[100:1150, 0:1090]


def tree_at(x, bottom, scale, flip, mist):
    w, h = int(1090 * scale), int(1050 * scale); p, m = resize(piece, w, h), np.clip(resize(cut, w, h), 0, 1)
    if flip:
        p, m = p[:, ::-1], m[:, ::-1]
    y = bottom - h; paste(wide, p * (1 - mist) + fog * mist, m, x, y); hole = wsky[max(0, y):y + h]; m = m[max(0, -y):]
    a, c = max(0, -int(x)), min(w, WW - int(x))
    hole[:, int(x) + a:int(x) + c] *= 1 - m[:, a:c]


side = np.zeros((H, WW), bool); side[:, :LEFT] = True; side[:, LEFT + W:] = True
keep, ksky = wide.copy(), wsky.copy()
for x, b, s, f, m in [(-250, 1230, .62, 0, .42), (330, 1240, .55, 1, .42), (820, 1230, .60, 0, .40), (-180, 1300, .74, 1, .2), (520, 1290, .62, 0, .22), (1010, 1230, .74, 1, .12), (900, 1290, .55, 0, .3), (LEFT + W - 80, 1260, .7, 0, .2)]:
    tree_at(x, b, s, f, m)
under = leaves(WW, 520, n=5200)
top = 960 + 150 * noise(1, WW, 260, 4)[0] + 26 * noise(1, WW, 22, 3)[0]
line = step(0, 14, Y[:, :1] + 0 - top[None])
shade = 1 - .55 * step(1050, 1380, Y[:, :1])
band = np.zeros((H, WW, 3), np.float32); band[900:1420] = under
wide = wide * (1 - line[..., None]) + band * shade[..., None] * line[..., None]; wsky *= 1 - line
wide[:, LEFT:LEFT + W], wsky[:, LEFT:LEFT + W] = A, sky
# a leafy slope that joins the tall trees of the photo to the wider garden
u = np.arange(420, dtype=np.float32)[None, ::-1]; curve = 395 + 420 * (u / 420) ** 1.2 + 90 * noise(1, 420, 110, 3) - 45
bush = leaves(420, 900, seed_box=(0, 430, 130, 1000), n=1500, big=(40, 110)); ragged = (noise(900, 420, 34, 3) - .45) * 110
m = step(0, 10, Y[300:1200, :1] + ragged - curve) * step(0, 160, 420 - u) * step(1200, 1080, Y[300:1200, :1])
wide[300:1200, LEFT - 420:LEFT] = wide[300:1200, LEFT - 420:LEFT] * (1 - m[..., None]) + bush * m[..., None]; wsky[300:1200, LEFT - 420:LEFT] *= 1 - m
# seams: the first strip next to the photo is its mirror
for u in range(118):
    k = 1 - step(60, 118, np.float32(u))
    for dst, s in ((LEFT - 1 - u, u), (LEFT + W + u, W - 1 - u)):
        wide[:, dst] = wide[:, dst] * (1 - k) + A[:, s] * k; wsky[:, dst] = wsky[:, dst] * (1 - k) + sky[:, s] * k
# grass
gy = 1392
for a, b in ((0, LEFT), (LEFT + W, WW)):
    xs = np.arange(a, b); m = np.where(xs < LEFT, LEFT - xs, 2 * W - 1 - (xs - LEFT)); m = np.clip(m, 0, W - 1).astype(int)
    e = step(gy - 14, gy + 8, Y[:, :1])[..., None]; e = e * np.ones((1, b - a, 1)); wide[:, a:b] = wide[:, a:b] * (1 - e) + A[:, m] * e; wsky[:, a:b] *= 1 - e[..., 0]
zero = lambda a: np.pad(a, ((0, 0), (LEFT, RIGHT)))
wsway = np.clip(blur((1 - np.pad(house, ((0, 0), (LEFT, RIGHT)))) * (1 - step(1000, 1160, Y[:, :1])), 26) * 2 - 1, 0, 1); wsway[:, LEFT + 2105:LEFT + 2262] = 0
wglass, wglow = zero(glass), np.clip(np.pad(glow, ((0, 0), (LEFT, RIGHT)), mode="edge"), 0, 1)


def save(name, rgb, r, g, b):
    size = (round(WW * SMALL), round(H * SMALL))
    Image.fromarray(np.clip(rgb, 0, 255).astype(np.uint8)).resize(size, Image.LANCZOS).save(HERE / f"{name}.jpg", quality=84, optimize=True, progressive=True)
    Image.fromarray((np.clip(np.dstack([r, g, b]), 0, 1) * 255).astype(np.uint8)).resize(size, Image.LANCZOS).save(HERE / f"{name}_mask.webp", quality=88, method=5)


save("house", wide, wsky, wglass, np.zeros_like(wsky))
Image.fromarray((np.dstack([wglow, wsway, zero(house * step(-20, 260, X) * step(2420, 2260, X))]) * 255).astype(np.uint8)).resize((WW // 4, H // 4), Image.LANCZOS).save(HERE / "light.webp", quality=88)


# ---- the fallen tree: the big oak of the photo, lying on the roof
def bark(length, r0, r1, seed):
    h = int(2 * r0 + 8); q = np.linspace(-1, 1, h, dtype=np.float32)[:, None]; x = np.linspace(0, 1, length, dtype=np.float32)[None]
    rad = (r0 + (r1 - r0) * x) / (h / 2) * (1 + .08 * noise(1, length, 60, 3)); v = q / rad
    lines = np.asarray(Image.fromarray(rnd.random((h, max(2, length // 26))).astype(np.float32)).resize((length, h), Image.BICUBIC)); fine = noise(h, length, 9, 3)
    c = np.array([104, 92, 78], np.float32) * ((.32 + .5 * lines + .38 * fine) * (.35 + .85 * np.sqrt(np.clip(1 - (v + .35) ** 2 / 1.9, 0, 1))))[..., None]
    return c, step(1.02, .94, np.abs(v)) * np.ones((h, length), np.float32)


def put(rgb, a, piece, alpha, x, y, angle, scale=1.):
    """Turns a piece around its centre and lays it at x, y (premultiplied picture)."""
    h, w = alpha.shape; im = Image.fromarray(np.dstack([np.clip(piece, 0, 255), np.clip(alpha, 0, 1) * 255]).astype(np.uint8), "RGBA")
    if scale != 1:
        im = im.resize((max(1, int(w * scale)), max(1, int(h * scale))), Image.LANCZOS)
    t = np.asarray(im.rotate(-angle, Image.BICUBIC, expand=True)).astype(np.float32); m = t[..., 3] / 255
    x, y = int(x - m.shape[1] / 2), int(y - m.shape[0] / 2)
    paste(rgb, t[..., :3], m, x, y); paste(a[..., None] if False else a, np.ones_like(m), m, x, y)


def limb(rgb, a, x0, y0, x1, y1, r0, r1):
    n = int(np.hypot(x1 - x0, y1 - y0)); c, m = bark(max(n, 8), r0, r1, 0); put(rgb, a, c, m, (x0 + x1) / 2, (y0 + y1) / 2, np.degrees(np.arctan2(y1 - y0, x1 - x0)))


CW, CH = 1700, 1300                                   # tree picture, from x=-500, y=300 of the photo
trgb, ta = np.zeros((CH, CW, 3), np.float32), np.zeros((CH, CW), np.float32)
ox, oy = 500, -300
p0 = (-250, 1410)
limb(trgb, ta, p0[0] + ox, p0[1] + oy, 330 + ox, 960 + oy, 40, 27); limb(trgb, ta, 325 + ox, 963 + oy, 720 + ox, 800 + oy, 27, 15)
for q in [(150, 1098, 300, 830, 13, 5), (300, 984, 430, 1130, 12, 5), (420, 925, 600, 1010, 11, 4), (520, 884, 640, 700, 10, 4), (640, 834, 900, 860, 10, 3)]:
    limb(trgb, ta, q[0] + ox, q[1] + oy, q[2] + ox, q[3] + oy, q[4], q[5])
for ang in np.linspace(95, 235, 13):                 # torn roots
    r = rnd.uniform(60, 125); limb(trgb, ta, p0[0] + ox, p0[1] + oy, p0[0] + ox + r * np.cos(np.radians(ang)), p0[1] + oy + r * .8 * np.sin(np.radians(ang)), 10, 2)
soil = np.array([84, 66, 48], np.float32) * (.35 + .9 * noise(190, 170, 16, 4))[..., None]; q = np.hypot(*np.mgrid[-1:1:190j, -1:1:170j]).astype(np.float32); put(trgb, ta, soil, step(.95, .78, q + .7 * (noise(190, 170, 40, 3) - .45)), p0[0] + ox - 28, p0[1] + oy - 8, 10)
crown = A[150:650, 215:690]; cm = (1 - sky[150:650, 215:690]); ch, cw = cm.shape
yy, xx = np.mgrid[-1:1:ch * 1j, -1:1:cw * 1j]; cm = cm * step(1.02, .72, np.hypot(xx, yy).astype(np.float32) + .75 * (noise(ch, cw, 70, 4) - .47))
for x, y, an, sc in [(360, 850, 60, .62), (640, 985, 120, .62), (560, 760, 45, .72), (800, 700, 80, .60), (830, 900, 105, .72), (690, 850, 70, .82), (930, 800, 95, .52)]:
    put(trgb, ta, crown * rnd.uniform(.75, 1.02), cm, x + ox, y + oy, an, sc)
Image.fromarray(np.dstack([np.clip(trgb, 0, 255), ta * 255]).astype(np.uint8), "RGBA").resize((int(CW * SMALL), int(CH * SMALL)), Image.LANCZOS).save(HERE / "tree.webp", quality=84, method=5)

# ---- a hole in the roof, and the broken house. Every piece is cut from the same photo.
roof = A[690:900, 1395:1535]; siding = A[1135:1345, 190:350]


def tile(a, w, h):
    t = np.concatenate([a, a[:, ::-1]], 1); t = np.concatenate([t, t[::-1]], 0)
    return np.tile(t, (h // t.shape[0] + 1, w // t.shape[1] + 1, 1))[:h, :w].copy()


def board(rgb, a, x0, y0, x1, y1, t, light=1., colour=(176, 142, 100)):
    n = max(8, int(np.hypot(x1 - x0, y1 - y0))); q = np.linspace(-1, 1, int(t) + 4, dtype=np.float32)[:, None]
    grain = np.asarray(Image.fromarray(rnd.random((int(t) + 4, max(2, n // 40))).astype(np.float32)).resize((n, int(t) + 4), Image.BICUBIC))
    c = np.array(colour, np.float32) * ((.55 + .5 * grain) * (1.08 - .38 * step(-.2, .9, q)) * light)[..., None]
    m = np.ones((int(t) + 4, n), np.float32); m[[0, -1]] = .3; e = noise(int(t) + 4, 14, 5, 1) > .28; m[:, -14:] *= e; m[:, :14] *= e[:, ::-1]
    put(rgb, a, c, m, (x0 + x1) / 2, (y0 + y1) / 2, np.degrees(np.arctan2(y1 - y0, x1 - x0)))


def sheet(rgb, a, texture, w, h, x, y, angle, light=1., rough=16, squash=1.):
    """A torn sheet of roof or wall."""
    c = tile(texture, w, h) * light; n = noise(h, w, 34, 4) - .47; yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    d = np.minimum(np.minimum(xx, w - xx), np.minimum(yy, h - yy)) + n * rough * 2.4; m = step(rough * .55, rough * .55 + 2.5, d)
    edge = step(rough * .55 + 9, rough * .55 + 3, d)[..., None]; c = c * (1 - .55 * edge) + np.array([150, 122, 88]) * .55 * edge
    if squash != 1:
        c, m = resize(c, w, h * squash), np.clip(resize(m, w, h * squash), 0, 1)
    put(rgb, a, c, m, x, y, angle)


def shadow(rgb, m, dx, dy, r, strong):
    s = np.roll(np.roll(blur(m, r), dy, 0), dx, 1); rgb *= (1 - strong * np.clip(s, 0, 1))[..., None]


# the hole: x=1360..1560, y=690..920 of the photo
hw, hh = 260, 280; hx, hy = 1330, 670
q = np.hypot(*(np.mgrid[-1:1:hh * 1j, -1:1:hw * 1j] * np.array([1.25, 1.35])[:, None, None])).astype(np.float32) + .9 * (noise(hh, hw, 60, 4) - .47)
inside, torn = step(.80, .77, q), step(.93, .90, q + .16 * (noise(hh, hw, 10, 2) - .4))
hrgb = np.array([150, 128, 98], np.float32) * (.55 + .7 * noise(hh, hw, 18, 3))[..., None]
deep = np.zeros((hh, hw, 3), np.float32) + np.array([15, 14, 14]); da = np.ones((hh, hw), np.float32)
for x in range(30, 260, 42):
    board(deep, da, x - 12, 0, x + 14, hh, 9, .62)
deep *= (1 - .55 * step(.2, .75, q))[..., None] * .8 + .2
hrgb = hrgb * (1 - inside[..., None]) + deep * inside[..., None]; ha = torn.copy()
for _ in range(16):
    t = rnd.uniform(0, 6.28); w = int(rnd.integers(18, 44)); sheet(hrgb, ha, roof, w, 15, hw / 2 + 98 * np.cos(t), hh / 2 + 108 * np.sin(t), rnd.uniform(-40, 40), rnd.uniform(.6, 1.05), 3)
board(hrgb, ha, 70, 176, 190, 150, 8, .8)
Image.fromarray(np.dstack([np.clip(hrgb, 0, 255), ha * 255]).astype(np.uint8), "RGBA").save(HERE / "hole.webp", quality=88, method=5)

# the broken house
B, bsky = wide.copy(), wsky.copy(); L = LEFT
xs = np.arange(WW, dtype=np.float32)
tear = np.interp(xs - L, [690, 720, 800, 900, 985, 1050, 1150, 1240, 1330, 1420, 1500, 1580, 1690], [905, 860, 905, 1010, 985, 1085, 1120, 1096, 1130, 1075, 1118, 1040, 1010]) + 26 * (noise(1, WW, 40, 4)[0] - .45) + 14 * (noise(1, WW, 9, 2)[0] - .4)
main = np.zeros((H, WW), np.float32); main[:, L:L + W] = poly([(698, 640), (1545, 664), (1608, 921), (1690, 921), (1690, 1130), (742, 1118), (735, 1085), (706, 900)], blur=.8)
off = main * step(2, -2, Y[:, :1] - tear[None])
# behind the missing roof: trees far away, then the dark inside with its broken frame
back, backsky = np.zeros((H, WW, 3), np.float32), np.ones((H, WW), np.float32)
far = A[740:925, 1585:1790]; farm = np.clip(1 - sky[740:925, 1585:1790], 0, 1)
for k in range(6):
    p, m = (far[:, ::-1], farm[:, ::-1]) if k % 2 else (far, farm); s = rnd.uniform(1.0, 1.35); w, h = int(205 * s), int(185 * s); p, m = resize(p, w, h), np.clip(resize(m, w, h), 0, 1) * step(0, 26, np.minimum(np.arange(w), w - np.arange(w)).astype(np.float32))[None]
    x, y = L + 640 + k * 165, 960 - h; paste(back, p * .8 + fog * .2, m, x, y); backsky[y:y + h, x:x + w] *= 1 - m
oak, om = A[330:800, 250:690], (1 - sky[330:800, 250:690])
for x, y, fl, s in ((L + 640, 610, 1, .9), (L + 820, 700, 0, .62)):
    p, m = (oak[:, ::-1], om[:, ::-1]) if fl else (oak, om); w, h = int(440 * s), int(470 * s); p, m = resize(p, w, h), np.clip(resize(m, w, h), 0, 1); yy, xx = np.mgrid[-1:1:h * 1j, -1:1:w * 1j].astype(np.float32)
    m = m * step(1.0, .8, np.hypot(xx, yy) + .7 * (noise(h, w, 60, 4) - .47)); paste(back, p * .9, m, x, y); backsky[y:y + h, x:x + w] *= 1 - m
low = step(930, 968, Y[:, :1] + 60 * (noise(1, WW, 90, 3) - .45)); u2 = np.zeros((H, WW, 3), np.float32); u2[880:1400] = under
back = back * (1 - low[..., None]) + u2 * .75 * low[..., None]; backsky *= 1 - low
room = np.zeros((H, WW, 3), np.float32) + np.array([30, 28, 27]); ra = np.zeros((H, WW), np.float32)
wall = np.interp(xs - L, [716, 730, 820, 930, 1010, 1120, 1260, 1400, 1520, 1590, 1600], [1100, 930, 960, 1030, 1000, 1040, 1010, 1060, 980, 1020, 1120]) + 40 * (noise(1, WW, 50, 4)[0] - .45)
ra = main * step(-1, 2, Y[:, :1] - wall[None]) * np.where((xs > L + 716) & (xs < L + 1600), 1, 0)[None]
plaster = np.array([120, 114, 104], np.float32) * (.30 + .55 * noise(H, WW, 120, 5))[..., None]; room = plaster
for x in range(735, 1600, 44):
    j = int(rnd.integers(-14, 14)); t = float(np.interp(x, xs - L, wall)) - rnd.uniform(-8, 70); board(room, ra, L + x, 1130, L + x + j, t, 9, rnd.uniform(.45, .75))
back = back * (1 - ra[..., None]) + room * ra[..., None]; backsky *= 1 - ra
B = B * (1 - off[..., None]) + back * off[..., None]; bsky = bsky * (1 - off) + backsky * off
da = np.zeros((H, WW), np.float32); D = B.copy()
for x0, y0, x1, y1, t in [(760, 1090, 905, 800, 13), (850, 1080, 700, 830, 12), (975, 1090, 1090, 905, 12), (1080, 1120, 1240, 1000, 11), (1235, 1120, 1320, 935, 12), (1395, 1110, 1290, 960, 11), (1490, 1110, 1585, 880, 13), (1420, 1105, 1640, 1010, 12), (760, 985, 1010, 1060, 11), (1130, 1090, 1010, 960, 10)]:
    board(D, da, L + x0, y0, L + x1, y1, t, rnd.uniform(.75, 1.05))
bsky *= 1 - np.clip(da, 0, 1)
B = D
glassb = wglass * 0
B = B * (1 - .82 * np.clip(blur(wglass, 1.5) * 1.3, 0, 1) * (1 - np.clip(off, 0, 1)))[..., None]
# the big pieces that fell on the porch and the garden
da = np.zeros((H, WW), np.float32); D = B.copy(); before = B.copy()
sheet(D, da, roof, 560, 300, L + 1290, 1205, 13, .92, 20, .62); sheet(D, da, roof, 330, 240, L + 905, 1245, -24, .85, 20, .6); sheet(D, da, siding, 260, 190, L + 1560, 1290, 28, .8, 16)
sheet(D, da, siding, 210, 150, L + 1085, 1330, -12, .74, 16)
for _ in range(120):
    x = L + rnd.normal(1170, 330); y = rnd.normal(1395, 38) + abs(rnd.normal(0, 26)); an = rnd.normal(0, 38); k = rnd.random()
    if not L + 420 < x < L + 2050 or y < 1290:
        continue
    if k < .5:
        n = rnd.uniform(40, 200); a = np.radians(an); board(D, da, x, y, x + n * np.cos(a), y + n * np.sin(a) * .5, rnd.uniform(5, 11), rnd.uniform(.6, 1.1))
    elif k < .75:
        sheet(D, da, roof, int(rnd.integers(40, 130)), int(rnd.integers(30, 70)), x, y, an, rnd.uniform(.55, 1), 8, .7)
    else:
        sheet(D, da, siding, int(rnd.integers(40, 140)), int(rnd.integers(24, 60)), x, y, an, rnd.uniform(.55, .95), 7, .8)
m = np.clip(da, 0, 1); shadow(before, m, 8, 14, 10, .75); B = before * (1 - m[..., None]) + D * m[..., None]; bsky *= 1 - m
B *= (1 - .30 * step(.25, .7, noise(H, WW, 70, 5)) * np.pad(house, ((0, 0), (LEFT, RIGHT))) * step(1400, 1330, Y[:, :1]))[..., None]   # dirt
save("ruin", B, bsky, glassb, glassb)
print("saved", [(p.name, p.stat().st_size // 1024) for p in HERE.iterdir()])
