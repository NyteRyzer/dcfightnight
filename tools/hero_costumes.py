"""Paints Arrowverse costumes onto the sprite-pack bodies, frame by frame.

Each base body has a pixel classifier (skin, hair, shirt, trousers...) and a
landmark finder (head box, face, chest point, shoulder, back side). A hero
recipe recolours classes and paints costume parts relative to those
landmarks, so cowls, emblems, masks, capes and quivers follow every frame of
every animation. Sprites face right in the sheets: the back is to the left.

Used by tools/import_assets.py; works on the packed sheets it writes.
"""
import colorsys
import os

import numpy as np
from PIL import Image, ImageDraw


# --- Pixel helpers -----------------------------------------------------------------------

def hsv(arr):
    """Hue (deg), saturation, value and alpha arrays for an RGBA uint8 array."""
    rgb = arr[..., :3].astype(np.float32) / 255.0
    mx = rgb.max(axis=2)
    mn = rgb.min(axis=2)
    d = mx - mn
    h = np.zeros_like(mx)
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    nz = d > 1e-6
    m = nz & (mx == r)
    h[m] = ((g - b)[m] / d[m]) % 6
    m = nz & (mx == g)
    h[m] = (b - r)[m] / d[m] + 2
    m = nz & (mx == b)
    h[m] = (r - g)[m] / d[m] + 4
    h = h * 60.0
    s = np.where(mx > 0, d / np.maximum(mx, 1e-6), 0)
    return h, s, mx, arr[..., 3]


def hue_in(h, a, b):
    return (h >= a) & (h <= b) if a <= b else (h >= a) | (h <= b)


def recolor(arr, mask, hue, sat, vmul=1.0, vadd=0.0):
    """Recolours masked pixels to a hue/saturation, keeping their shading."""
    if not np.any(mask):
        return
    _, _, v, _ = hsv(arr)
    nv = np.clip(v[mask] * vmul + vadd, 0.0, 1.0)
    hh = (hue % 360) / 60.0
    i = int(hh) % 6
    f = hh - int(hh)
    p = nv * (1 - sat)
    q = nv * (1 - sat * f)
    t = nv * (1 - sat * (1 - f))
    r, g, b = [(nv, t, p), (q, nv, p), (p, nv, t), (p, q, nv), (t, p, nv), (nv, p, q)][i]
    arr[mask, 0] = (r * 255).astype(np.uint8)
    arr[mask, 1] = (g * 255).astype(np.uint8)
    arr[mask, 2] = (b * 255).astype(np.uint8)


def fill(arr, mask, color):
    arr[mask, 0], arr[mask, 1], arr[mask, 2] = color[0], color[1], color[2]
    if len(color) > 3:
        arr[mask, 3] = color[3]


def bbox(mask):
    ys, xs = np.nonzero(mask)
    if len(xs) == 0:
        return None
    return (int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1)


def components(mask, min_size=1):
    """8-connected components: list of (size, (cx, cy), bbox)."""
    h, w = mask.shape
    seen = np.zeros_like(mask, dtype=bool)
    out = []
    for y0, x0 in zip(*np.nonzero(mask)):
        if seen[y0, x0]:
            continue
        stack = [(y0, x0)]
        seen[y0, x0] = True
        pts = []
        while stack:
            y, x = stack.pop()
            pts.append((y, x))
            for dy in (-1, 0, 1):
                for dx in (-1, 0, 1):
                    ny, nx = y + dy, x + dx
                    if 0 <= ny < h and 0 <= nx < w and mask[ny, nx] and not seen[ny, nx]:
                        seen[ny, nx] = True
                        stack.append((ny, nx))
        if len(pts) >= min_size:
            ys = [p[0] for p in pts]
            xs = [p[1] for p in pts]
            out.append((len(pts), (sum(xs) / len(xs), sum(ys) / len(ys)), (min(xs), min(ys), max(xs) + 1, max(ys) + 1), pts))
    return out


def hex_rgb(s):
    s = s.lstrip("#")
    return (int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16), 255)


class Painter:
    """Draws shapes on a frame: 'over' anywhere, 'on' only over the body,
    'under' only on empty pixels (capes, quivers, hair behind the body)."""

    def __init__(self, arr):
        self.arr = arr
        self.body = arr[..., 3] > 0

    def _apply(self, layer, mode):
        la = np.array(layer)
        m = la[..., 3] > 0
        if mode == "on":
            m &= self.body
        elif mode == "under":
            m &= ~self.body
        self.arr[m] = la[m]

    def poly(self, pts, color, mode="over", outline=None):
        h, w = self.arr.shape[:2]
        layer = Image.new("RGBA", (w, h))
        d = ImageDraw.Draw(layer)
        d.polygon([(float(x), float(y)) for x, y in pts], fill=color, outline=outline)
        self._apply(layer, mode)

    def ellipse(self, box, color, mode="over", outline=None):
        h, w = self.arr.shape[:2]
        layer = Image.new("RGBA", (w, h))
        ImageDraw.Draw(layer).ellipse(box, fill=color, outline=outline)
        self._apply(layer, mode)

    def rect(self, box, color, mode="over"):
        h, w = self.arr.shape[:2]
        layer = Image.new("RGBA", (w, h))
        ImageDraw.Draw(layer).rectangle(box, fill=color)
        self._apply(layer, mode)

    def line(self, pts, color, width=1, mode="over"):
        h, w = self.arr.shape[:2]
        layer = Image.new("RGBA", (w, h))
        ImageDraw.Draw(layer).line([(float(x), float(y)) for x, y in pts], fill=color, width=width)
        self._apply(layer, mode)


def back_cape(p, y_s, H, color, length=0.5, fold=None):
    """Cape hanging from the back of the shoulders (sprites face right)."""
    body = p.body
    rows = body[int(y_s):int(y_s) + 3, :]
    xs = np.nonzero(rows.any(axis=0))[0]
    if len(xs) == 0:
        return
    bx = float(xs.min())
    p.poly([(bx + H * 0.05, y_s), (bx - H * 0.04, y_s + H * 0.1), (bx - H * 0.12, y_s + H * length),
            (bx + H * 0.03, y_s + H * (length + 0.04)), (bx + H * 0.07, y_s + H * 0.14)], color, "under")
    if fold:
        p.line([(bx - H * 0.02, y_s + H * 0.12), (bx - H * 0.07, y_s + H * (length - 0.04))], fold, 1, "under")


BOLT = [(0.15, -1.0), (-0.45, 0.1), (0.0, 0.05), (-0.2, 1.0), (0.5, -0.15), (0.05, -0.1)]


def bolt_pts(cx, cy, r, flip=1):
    return [(cx + x * r * flip, cy + y * r) for x, y in BOLT]


# --- Classifiers and landmarks per body --------------------------------------------------

def classes_for(base, arr):
    h, s, v, a = hsv(arr)
    on = a > 0
    c = {}
    if base == "crash_dummy":
        c["body"] = on & hue_in(h, 10, 62) & (s > 0.45)
        c["marker"] = on & ((v < 0.4) | ((s < 0.45) & (v > 0.72)))
    elif base == "glades_brawler":
        c["skin"] = on & hue_in(h, 0, 32) & (s > 0.12) & (s < 0.56) & (v > 0.72)
        c["hair"] = on & hue_in(h, 48, 72) & (s > 0.3) & (v > 0.55)
        c["top"] = on & (hue_in(h, 318, 6) & (s > 0.18) & (v < 0.72) & (v > 0.14))
        c["pants"] = on & hue_in(h, 165, 205) & (s > 0.25)
        c["belt"] = on & hue_in(h, 75, 160) & (s > 0.3)
        c["shoes"] = on & (s < 0.12) & (v > 0.42)
    elif base == "scifi_soldier":
        c["dark"] = on & (v < 0.2)
        c["jacket"] = on & (hue_in(h, 340, 12) & (s > 0.45))
        c["skin"] = on & hue_in(h, 18, 40) & (s > 0.15) & (s < 0.5) & (v > 0.6)
        c["white"] = on & (s < 0.1) & (v > 0.7)
    elif base in ("char3", "char3_plain"):
        c["hair"] = on & hue_in(h, 200, 222) & (s > 0.6) & (v > 0.15)
        c["vest"] = on & hue_in(h, 235, 250) & (s > 0.8)
        c["pants"] = on & hue_in(h, 200, 222) & (s > 0.3) & (s <= 0.6) & (v > 0.2)
        c["skin"] = on & hue_in(h, 14, 36) & (s > 0.2) & (s < 0.7) & (v > 0.6)
        c["white"] = on & (s < 0.08) & (v > 0.6)
        c["boots"] = on & hue_in(h, 18, 30) & (s > 0.9) & (v < 0.7)
        c["yellow"] = on & hue_in(h, 45, 70) & (s > 0.5)
    elif base in ("renegade_nes", "renegade_sms"):
        c["black"] = on & (v < 0.12)
        c["skin"] = on & hue_in(h, 14, 40) & (s > 0.3) & (v > 0.6)
        c["white"] = on & (s < 0.05) & (v > 0.85)
        c["grey"] = on & (s < 0.05) & (v > 0.5) & (v <= 0.85)
        c["blue"] = on & hue_in(h, 200, 250) & (s > 0.6)
        c["darkred"] = on & hue_in(h, 350, 10) & (s > 0.8) & (v < 0.45)
    elif base == "cursed_spirit":
        c["body"] = on & (hue_in(h, 280, 360) | hue_in(h, 0, 8)) & (s > 0.35) & (v > 0.25)
        c["glow"] = on & (v > 0.85) & hue_in(h, 0, 70)
        c["dark"] = on & (v < 0.22)
    return c


_last_dummy = {}


def land_dummy(arr, c):
    comps = sorted(components(c["marker"], 3), key=lambda t: -t[0])[:2]
    body = arr[..., 3] > 0
    bb = bbox(body)
    if len(comps) < 2:
        # Missed targets (turned away, motion frames): reuse the last frame's
        # landmarks relative to the body's top centre.
        if not _last_dummy or bb is None:
            return None
        ox, oy = (bb[0] + bb[2]) / 2.0, bb[1]
        hx, hy = _last_dummy["head"]
        cx, cy = _last_dummy["chest"]
        r = _last_dummy["r"]
        d = _last_dummy["dist"]
        return {"head": (ox + hx, oy + hy), "chest": (ox + cx, oy + cy), "dist": d,
                "hr": (0, 0, 0, 0), "cr": (int(ox + cx - r), int(oy + cy - r), int(ox + cx + r), int(oy + cy + r)), "box": bb, "guess": True}
    a, b = comps
    head, chest = (a, b) if a[0] < b[0] * 0.8 else ((a, b) if a[1][1] < b[1][1] else (b, a))
    hx, hy = head[1]
    cx, cy = chest[1]
    dist = max(4.0, ((hx - cx) ** 2 + (hy - cy) ** 2) ** 0.5)
    if bb is not None and (bb[3] - bb[1]) > (bb[2] - bb[0]) * 0.8:
        ox, oy = (bb[0] + bb[2]) / 2.0, bb[1]
        _last_dummy.update({"head": (hx - ox, hy - oy), "chest": (cx - ox, cy - oy), "dist": dist,
                            "r": (chest[2][2] - chest[2][0]) / 2.0})
    return {"head": (hx, hy), "chest": (cx, cy), "dist": dist, "hr": head[2], "cr": chest[2], "box": bb}


def head_region(c, skin, hair_key, top_y):
    m = (c[skin] | c[hair_key]) if hair_key else c[skin]
    m = m.copy()
    if top_y is not None:
        m[int(top_y) + 1:, :] = False
    return m


def land_human(arr, c, top_key, skin="skin", hair="hair"):
    """Face = the top-most, back-most patch of skin (hands raised to head
    height sit further forward); head = face plus the hair above and behind."""
    body = arr[..., 3] > 0
    bb = bbox(body)
    if bb is None:
        return None
    tb = bbox(c[top_key]) if c[top_key].any() else None
    upright = (bb[3] - bb[1]) > (bb[2] - bb[0]) * 0.9
    band = bb[1] + (bb[3] - bb[1]) * (0.4 if upright else 1.0)
    comps = [k for k in components(c[skin], 2) if k[1][1] < band]
    face = np.zeros_like(body)
    hb = None
    if comps:
        top_y = min(k[2][1] for k in comps)
        near = [k for k in comps if k[2][1] <= top_y + (bb[3] - bb[1]) * 0.08] or comps
        fc = min(near, key=lambda k: k[1][0])
        size = max(2.0, (bb[3] - bb[1]) * 0.13)
        fx0c, fy0c = fc[2][0], fc[2][1]
        for (y, x) in fc[3]:
            if y < fy0c + size and x < fx0c + size:
                face[y, x] = True
        fb2 = bbox(face)
        fx0, fy0, fx1, fy1 = fb2 if fb2 else fc[2]
        fw, fh = fx1 - fx0, fy1 - fy0
        hb = (max(0, int(fx0 - fw * 0.6)), max(0, int(fy0 - max(2, fh * 0.9))), fx1, fy1)
    hm = np.zeros_like(body)
    if hb:
        hm[hb[1]:hb[3], hb[0]:hb[2]] = True
        hm &= (c[skin] | c[hair]) if hair else c[skin]
    return {"box": bb, "top": tb, "head": hb, "face": face, "head_mask": hm, "upright": upright}


# --- Hero recipes -------------------------------------------------------------------------

def speedster(arr, c, L, suit_hue, suit_sat, suit_v, emblem_bg, bolt_col, lens, trim):
    recolor(arr, c["body"], suit_hue, suit_sat, suit_v)
    p = Painter(arr)
    if L is None:
        return
    hx, hy = L["head"]
    cx, cy = L["chest"]
    d = L["dist"]
    suit = arr[int(cy), int(cx)].copy()
    # Hide the crash-test targets.
    for box in (L["hr"], L["cr"]):
        m = c["marker"].copy()
        m[:box[1], :] = False
        m[box[3]:, :] = False
        m[:, :box[0]] = False
        m[:, box[2]:] = False
        fill(arr, m, tuple(int(x) for x in suit[:3]))
    # Chest emblem: disc with a lightning bolt.
    r = max(3.0, (L["cr"][2] - L["cr"][0]) * 0.75)
    p.ellipse((cx - r, cy - r, cx + r, cy + r), emblem_bg, "on", outline=trim)
    p.poly(bolt_pts(cx, cy, r * 0.95), bolt_col, "on")
    # Cowl: lens toward the face, exposed jaw below it, ear wing behind.
    hr = max(3.0, d * 0.32)
    fx = 1.0
    p.ellipse((hx + hr * 0.15, hy - hr * 0.42, hx + hr * 0.75, hy - hr * 0.05), lens, "on")
    p.poly([(hx + hr * 0.1, hy + hr * 0.25), (hx + hr * 1.0, hy + hr * 0.1), (hx + hr * 0.95, hy + hr * 0.85), (hx + hr * 0.1, hy + hr * 0.75)],
           (236, 180, 140, 255), "on")
    p.poly([(hx - hr * 0.35 * fx, hy - hr * 0.1), (hx - hr * 1.05, hy - hr * 0.75), (hx - hr * 0.75, hy - hr * 0.2),
            (hx - hr * 1.2, hy - hr * 0.3), (hx - hr * 0.4, hy + hr * 0.25)], trim, "over")
    # Belt and a lightning stripe down the leg side.
    by = cy + d * 0.85
    p.rect((cx - d * 0.6, by, cx + d * 0.6, by + max(1, d * 0.09)), trim, "on")


def flash(arr, c, L):
    speedster(arr, c, L, 358, 0.92, 0.82, (250, 240, 225, 255), (255, 205, 40, 255), (250, 250, 255, 255), (255, 200, 40, 255))


def reverse_flash(arr, c, L):
    speedster(arr, c, L, 46, 1.0, 0.92, (20, 18, 22, 255), (230, 40, 30, 255), (255, 60, 40, 255), (210, 30, 25, 255))


def citizen_steel(arr, c, L):
    recolor(arr, c["body"], 210, 0.07, 0.82)
    if L is None:
        return
    p = Painter(arr)
    hx, hy = L["head"]
    cx, cy = L["chest"]
    d = L["dist"]
    steel = (150, 156, 166)
    for box in (L["hr"], L["cr"]):
        m = c["marker"].copy()
        m[:box[1], :] = False
        m[box[3]:, :] = False
        m[:, :box[0]] = False
        m[:, box[2]:] = False
        fill(arr, m, steel)
    hr = max(3.0, d * 0.32)
    # Helmet visor slit and riveted chest plate.
    p.rect((hx - hr * 0.2, hy - hr * 0.3, hx + hr * 1.0, hy - hr * 0.05), (30, 34, 44, 255), "on")
    p.rect((hx + hr * 0.4, hy - hr * 0.28, hx + hr * 0.9, hy - hr * 0.12), (120, 200, 255, 255), "on")
    r = max(3.0, d * 0.28)
    p.poly([(cx - r, cy - r * 0.8), (cx + r, cy - r * 0.8), (cx + r * 0.8, cy + r * 0.6), (cx, cy + r), (cx - r * 0.8, cy + r * 0.6)],
           (190, 196, 206, 255), "on", outline=(90, 96, 108, 255))
    p.poly([(cx, cy - r * 0.55), (cx + r * 0.18, cy - r * 0.1), (cx + r * 0.6, cy - r * 0.1), (cx + r * 0.25, cy + r * 0.2),
            (cx + r * 0.38, cy + r * 0.65), (cx, cy + r * 0.38), (cx - r * 0.38, cy + r * 0.65), (cx - r * 0.25, cy + r * 0.2),
            (cx - r * 0.6, cy - r * 0.1), (cx - r * 0.18, cy - r * 0.1)], (200, 40, 45, 255), "on")


def supergirl(arr, c, L):
    recolor(arr, c["top"], 222, 0.8, 1.9, 0.05)
    recolor(arr, c["pants"], 222, 0.75, 1.05)
    recolor(arr, c["shoes"], 355, 0.8, 0.8)
    recolor(arr, c["belt"], 45, 0.85, 1.3)
    if L is None or L["top"] is None:
        return
    p = Painter(arr)
    tx0, ty0, tx1, ty1 = L["top"]
    tw, th = tx1 - tx0, ty1 - ty0
    # Cape behind the back, from the shoulders to below the knees.
    if L["head"] is None:
        return
    bx0, by0, bx1, by1 = L["box"]
    H = by1 - by0
    if L["upright"]:
        back_cape(p, L["head"][3] + 1, H, (190, 26, 34, 255), 0.5, (140, 16, 24, 255))
    # S shield on the chest, just below the face.
    fb = bbox(L["face"]) or L["head"]
    sx, sy = (fb[0] + fb[2]) / 2.0, L["head"][3] + H * 0.08
    r = max(2.5, H * 0.045)
    p.poly([(sx - r, sy - r * 0.6), (sx + r, sy - r * 0.6), (sx + r * 1.1, sy - r * 0.15), (sx, sy + r), (sx - r * 1.1, sy - r * 0.15)],
           (215, 30, 36, 255), "on", outline=(255, 210, 50, 255))
    p.line([(sx + r * 0.4, sy - r * 0.3), (sx - r * 0.4, sy - r * 0.1), (sx + r * 0.4, sy + r * 0.15), (sx - r * 0.3, sy + r * 0.4)],
           (255, 215, 60, 255), 1, "on")


def black_canary(arr, c, L):
    recolor(arr, c["top"], 230, 0.12, 0.75)
    recolor(arr, c["pants"], 230, 0.15, 0.42)
    recolor(arr, c["shoes"], 230, 0.1, 0.35)
    recolor(arr, c["belt"], 230, 0.1, 0.5)
    if L is None or L["head"] is None:
        return
    p = Painter(arr)
    hx0, hy0, hx1, hy1 = L["head"]
    fb = bbox(L["face"])
    if fb:
        # Domino mask across the eyes, choker at the neck.
        ey = fb[1] + (fb[3] - fb[1]) * 0.3
        mask = L["face"].copy()
        mask[:int(ey), :] = False
        mask[int(ey + max(2, (fb[3] - fb[1]) * 0.22)):, :] = False
        fill(arr, mask, (18, 18, 24))
    if L["top"] is not None and L["upright"]:
        tx0, ty0, tx1, ty1 = L["top"]
        p.rect((tx0 + (tx1 - tx0) * 0.35, ty0 - 2, tx0 + (tx1 - tx0) * 0.8, ty0 - 1), (14, 14, 18, 255), "on")


def hooded_archer(arr, c, L, jacket_hue, hood_rgb, quiver=True, mask_band=True):
    recolor(arr, c["jacket"], jacket_hue, 0.62, 0.85)
    recolor(arr, c["white"], jacket_hue, 0.5, 0.45)
    if L is None or L["head"] is None:
        return
    p = Painter(arr)
    hx0, hy0, hx1, hy1 = L["head"]
    hw, hh = hx1 - hx0, hy1 - hy0
    # Hood over the hair and around the back of the head.
    fill(arr, L["head_mask"] & c["dark"], hood_rgb[:3])
    p.poly([(hx0 - 1, hy0 + hh * 0.4), (hx0 + hw * 0.3, hy0), (hx0 + hw * 0.75, hy0), (hx0 + hw * 0.2, hy1), (hx0 - 1, hy1)], hood_rgb, "under")
    fb = bbox(L["face"])
    if fb and mask_band:
        m = L["face"].copy()
        ey = fb[1] + max(1, (fb[3] - fb[1]) // 3)
        m[:ey, :] = False
        m[ey + 1:, :] = False
        fill(arr, m, (20, 40, 22))
    if quiver and L["top"] is not None and L["upright"]:
        tx0, ty0, tx1, ty1 = L["top"]
        p.rect((tx0 - 1, ty0 - 1, tx0, ty0 + (ty1 - ty0) * 0.6), (120, 72, 36, 255), "under")
        p.rect((tx0 - 1, ty0 - 3, tx0 - 1, ty0 - 2), (200, 40, 40, 255), "under")
        p.rect((tx0, ty0 - 3, tx0, ty0 - 2), (230, 230, 230, 255), "under")


def green_arrow(arr, c, L):
    hooded_archer(arr, c, L, 118, (46, 112, 50, 255))


def vigilante(arr, c, L):
    recolor(arr, c["jacket"], 215, 0.35, 0.65)
    recolor(arr, c["white"], 215, 0.15, 0.55)
    if L is None or L["head"] is None:
        return
    fill(arr, L["head_mask"], (40, 44, 56))
    fb = bbox(L["face"])
    if fb:
        p = Painter(arr)
        y = fb[1] + (fb[3] - fb[1]) * 0.35
        p.rect((fb[0], y, fb[2], y), (90, 200, 255, 255), "on")


def breacher(arr, c, L):
    """Vibe: dark hair, black jacket with blue trim, goggles."""
    recolor(arr, c["hair"], 25, 0.35, 0.45)
    recolor(arr, c["vest"], 230, 0.2, 0.32)
    recolor(arr, c["yellow"], 200, 0.8, 1.0)
    if L is None or L["head"] is None:
        return
    fb = bbox(L["face"])
    if fb:
        p = Painter(arr)
        ey = fb[1] + (fb[3] - fb[1]) * 0.28
        hx0, _, hx1, _ = L["head"]
        p.rect((hx0 + 1, ey, hx1 - 1, ey + 1), (30, 32, 40, 255), "on")
        p.rect((fb[0] + (fb[2] - fb[0]) * 0.35, ey - 1, fb[2], ey + 2), (60, 170, 255, 255), "on")


def deathstroke(arr, c, L):
    recolor(arr, c["vest"], 26, 0.95, 1.15)
    recolor(arr, c["hair"], 220, 0.1, 0.35)
    recolor(arr, c["pants"], 220, 0.12, 0.45)
    recolor(arr, c["white"], 220, 0.1, 0.25)
    recolor(arr, c["boots"], 220, 0.1, 0.3)
    recolor(arr, c["yellow"], 26, 0.95, 1.0)
    if L is None or L["head"] is None:
        return
    p = Painter(arr)
    hx0, hy0, hx1, hy1 = L["head"]
    mid = hx0 + (hx1 - hx0) * 0.55
    face = L["face"]
    back = face.copy()
    back[:, int(mid):] = False
    front = face.copy()
    front[:, :int(mid)] = False
    fill(arr, back, (230, 110, 20))
    fill(arr, front, (24, 24, 30))
    fb = bbox(front)
    if fb:
        y = fb[1] + (fb[3] - fb[1]) * 0.3
        p.rect((fb[0], y, fb[2] - 1, y), (235, 235, 240, 255), "on")
    if L["top"] is not None and L["upright"]:
        tx0, ty0, tx1, ty1 = L["top"]
        p.line([(tx0 + 2, ty0 - 6), (tx0 - 4, ty1 + 4)], (180, 186, 196, 255), 2, "under")
        p.line([(tx0 + 3, ty0 - 7), (tx0 + 1, ty0 - 3)], (60, 40, 30, 255), 3, "under")


def savage(arr, c, L):
    """Vandal Savage on the bare-chested fighter: long dark hair, beard, armour."""
    recolor(arr, c["hair"], 20, 0.45, 0.35)
    recolor(arr, c["pants"], 0, 0.55, 0.55)
    recolor(arr, c["boots"], 20, 0.4, 0.5)
    if L is None or L["head"] is None:
        return
    p = Painter(arr)
    fb = bbox(L["face"])
    if fb:
        m = L["face"].copy()
        m[:int(fb[1] + (fb[3] - fb[1]) * 0.58), :] = False
        fill(arr, m, (58, 36, 26))
    hx0, hy0, hx1, hy1 = L["head"]
    H = L["box"][3] - L["box"][1]
    if L["upright"]:
        p.poly([(hx0, hy0 + 2), (hx0 + 2, hy1), (hx0 - 1, hy1 + H * 0.12), (hx0 - 3, hy1)], (52, 34, 26, 255), "under")
    if L["top"] is not None:
        tx0, ty0, tx1, ty1 = L["top"]


def wild_dog(arr, c, L):
    recolor(arr, c["white"] & _below(L, 0.0), 80, 0.25, 0.42)
    if L is None or L["head"] is None:
        return
    fb = bbox(L["face"])
    if fb:
        fill(arr, L["face"], (236, 236, 232))
        p = Painter(arr)
        w = fb[2] - fb[0]
        hgt = fb[3] - fb[1]
        for (u, v) in [(0.55, 0.3), (0.85, 0.3), (0.7, 0.62), (0.5, 0.75), (0.85, 0.78)]:
            x, y = fb[0] + w * u, fb[1] + hgt * v
            p.rect((x, y, x, y), (30, 30, 34, 255), "on")
        p.rect((fb[0], fb[1] + hgt * 0.05, fb[0] + w * 0.18, fb[1] + hgt * 0.9), (190, 30, 30, 255), "on")


def control_freak(arr, c, L):
    recolor(arr, c["grey"], 145, 0.45, 0.9)
    recolor(arr, c["darkred"], 25, 0.5, 0.9)
    if L is None or L["top"] is None:
        return
    p = Painter(arr)
    tx0, ty0, tx1, ty1 = L["top"]
    cx, cy = tx0 + (tx1 - tx0) * 0.55, ty0 + (ty1 - ty0) * 0.4
    p.rect((cx - 2, cy - 1, cx + 2, cy + 2), (40, 40, 48, 255), "on")
    p.rect((cx - 1, cy, cx + 1, cy + 1), (120, 255, 200, 255), "on")


def martian(arr, c, L):
    recolor(arr, c["body"], 128, 0.62, 0.95)
    _, _, v, a = hsv(arr)
    flames = (a > 0) & hue_in(hsv(arr)[0], 8, 70) & (hsv(arr)[1] > 0.4)
    recolor(arr, flames, 222, 0.7, 0.85)
    bb = L["box"] if L else None
    if bb is None:
        return
    p = Painter(arr)
    x0, y0, x1, y1 = bb
    w, h = x1 - x0, y1 - y0
    cx = x0 + w * 0.5
    t, b = y0 + h * 0.22, y0 + h * 0.46
    p.line([(cx - w * 0.22, t), (cx + w * 0.18, b)], (210, 30, 30, 255), 2, "on")
    p.line([(cx + w * 0.22, t), (cx - w * 0.18, b)], (210, 30, 30, 255), 2, "on")
    p.ellipse((cx - 2, (t + b) / 2 - 2, cx + 2, (t + b) / 2 + 2), (255, 210, 60, 255), "on")
    back_cape(p, y0 + h * 0.2, h, (30, 60, 170, 255), 0.62, (20, 40, 120, 255))


def reign(arr, c, L):
    recolor(arr, c["body"], 355, 0.25, 0.55)
    bb = L["box"] if L else None
    if bb is None:
        return
    p = Painter(arr)
    x0, y0, x1, y1 = bb
    w, h = x1 - x0, y1 - y0
    cx = x0 + w * 0.5
    # Red armour trim and the Worldkiller glyph.
    p.line([(cx - w * 0.25, y0 + h * 0.24), (cx, y0 + h * 0.34), (cx + w * 0.25, y0 + h * 0.24)], (200, 20, 25, 255), 2, "on")
    p.poly([(cx, y0 + h * 0.3), (cx + 3, y0 + h * 0.36), (cx, y0 + h * 0.42), (cx - 3, y0 + h * 0.36)], (230, 30, 30, 255), "on")


def _below(L, frac):
    return True


def land_spirit(arr, c):
    return {"box": bbox(arr[..., 3] > 0)}


# hero sheet -> (base sheet, recipe, landmark kind, top class)
RECIPES = {
    "hero_flash": ("crash_dummy", flash, "dummy", None),
    "hero_reverse": ("crash_dummy", reverse_flash, "dummy", None),
    "hero_steel": ("crash_dummy", citizen_steel, "dummy", None),
    "hero_supergirl": ("glades_brawler", supergirl, "human", "top"),
    "hero_canary": ("glades_brawler", black_canary, "human", "top"),
    "hero_arrow": ("scifi_soldier", green_arrow, "soldier", "jacket"),
    "hero_vigilante": ("scifi_soldier", vigilante, "soldier", "jacket"),
    "hero_vibe": ("char3", breacher, "char3", "vest"),
    "hero_deathstroke": ("char3", deathstroke, "char3", "vest"),
    "hero_savage": ("char3_plain", savage, "char3", "skin"),
    "hero_wilddog": ("renegade_nes", wild_dog, "renegade", "white"),
    "hero_freak": ("renegade_sms", control_freak, "renegade", "grey"),
    "hero_martian": ("cursed_spirit", martian, "spirit", None),
    "hero_reign": ("cursed_spirit", reign, "spirit", None),
}


def landmarks(kind, base, arr, c, top):
    if kind == "dummy":
        return land_dummy(arr, c)
    if kind == "spirit":
        return land_spirit(arr, c)
    if kind == "soldier":
        return land_human(arr, c, top, "skin", "dark")
    if kind == "renegade":
        return land_human(arr, c, top, "skin", "black")
    return land_human(arr, c, top, "skin", "hair")


def build(out_dir, manifest, only=None):
    """Writes one costumed sheet per hero next to the base sheets."""
    made = {}
    for hero, (base, recipe, kind, top) in RECIPES.items():
        if only and hero not in only:
            continue
        if base not in manifest:
            continue
        entry = manifest[base]
        sheet = np.array(Image.open(os.path.join(out_dir, base + ".png")).convert("RGBA"))
        cw, ch = entry["cell"]
        cols = entry["cols"]
        n = max(i for fr in entry["anims"].values() for i in fr) + 1
        for i in range(n):
            x0, y0 = (i % cols) * cw, (i // cols) * ch
            cell = sheet[y0:y0 + ch, x0:x0 + cw].copy()
            if not (cell[..., 3] > 0).any():
                continue
            c = classes_for(base, cell)
            L = landmarks(kind, base, cell, c, top)
            recipe(cell, c, L)
            sheet[y0:y0 + ch, x0:x0 + cw] = cell
        Image.fromarray(sheet).save(os.path.join(out_dir, hero + ".png"), optimize=True)
        e = dict(entry)
        e["texture"] = "res://assets/sprites/%s.png" % hero
        made[hero] = (e, base)
        print("  %-16s costume painted on %s" % (hero, base))
    return made
