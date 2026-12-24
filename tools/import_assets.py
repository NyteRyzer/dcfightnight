#!/usr/bin/env python3
"""Builds the game's sprite sheets from the third-party asset packs.

Usage:
    python3 tools/import_assets.py <packs_dir> [<blonde_brawler_sheet.png>]

<packs_dir> holds the extracted packs (one folder per archive, as named by
docs/ASSETS.md). The script writes packed sheets to assets/sprites/<set>.png
and a manifest to data/sprites.json:

    {set: {"texture", "cell": [w, h], "anchor": [x, y], "cols", "scale",
           "anims": {name: [frame, ...]}}}

Every frame is placed in a uniform cell so that its registration point (the
character's feet, or an effect's centre) sits at "anchor". "scale" is the
draw scale the game uses (pixel-art sets are upscaled by whole numbers).
"""
import json
import os
import sys

from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT_DIR = os.path.join(ROOT, "assets", "sprites")


# --- Frame sources ---------------------------------------------------------------------

def grid(path, cw, ch, key=None):
    """Returns a cell getter for a regular grid sheet."""
    im = Image.open(path).convert("RGBA")
    if key is not None:
        px = im.load()
        for y in range(im.size[1]):
            for x in range(im.size[0]):
                r, g, b, _ = px[x, y]
                if abs(r - key[0]) < 10 and abs(g - key[1]) < 10 and abs(b - key[2]) < 10:
                    px[x, y] = (0, 0, 0, 0)
    return lambda r, c: im.crop((c * cw, r * ch, c * cw + cw, r * ch + ch))


def strip(path, n):
    im = Image.open(path).convert("RGBA")
    fw = im.size[0] // n
    return [im.crop((i * fw, 0, i * fw + fw, im.size[1])) for i in range(n)]


def foot_anchor(frame):
    """Feet registration: horizontal centre and bottom of the opaque pixels."""
    bb = frame.getbbox()
    return ((bb[0] + bb[2]) / 2.0, bb[3])


def to_white(frame):
    """Greyscale-to-white version of an effect, so the game can tint it."""
    px = frame.load()
    out = Image.new("RGBA", frame.size)
    po = out.load()
    for y in range(frame.size[1]):
        for x in range(frame.size[0]):
            r, g, b, a = px[x, y]
            if a:
                lum = (0.3 * r + 0.59 * g + 0.11 * b) / 255.0
                v = int(255 * (0.55 + 0.45 * lum))
                po[x, y] = (v, v, v, a)
    return out


# --- Packing ----------------------------------------------------------------------------

def pack(name, anims, scale, anchor_fn=None, pad=1, fps=None):
    """anims: {anim: [(image, (ax, ay)), ...]} with the anchor in image coordinates."""
    left = up = right = down = 0
    for frames in anims.values():
        for im, (ax, ay) in frames:
            left = max(left, ax)
            up = max(up, ay)
            right = max(right, im.size[0] - ax)
            down = max(down, im.size[1] - ay)
    cw = int(left + right) + pad * 2
    ch = int(up + down) + pad * 2
    ox, oy = int(left) + pad, int(up) + pad
    flat = []
    index = {}
    for anim, frames in anims.items():
        index[anim] = []
        for im, (ax, ay) in frames:
            cell = Image.new("RGBA", (cw, ch))
            cell.alpha_composite(im, (int(round(ox - ax)), int(round(oy - ay))))
            index[anim].append(len(flat))
            flat.append(cell)
    cols = max(1, min(len(flat), 4096 // cw))
    rows = (len(flat) + cols - 1) // cols
    sheet = Image.new("RGBA", (cols * cw, rows * ch))
    for i, cell in enumerate(flat):
        sheet.alpha_composite(cell, ((i % cols) * cw, (i // cols) * ch))
    os.makedirs(OUT_DIR, exist_ok=True)
    sheet.save(os.path.join(OUT_DIR, name + ".png"), optimize=True)
    entry = {"texture": "res://assets/sprites/%s.png" % name, "cell": [cw, ch], "anchor": [ox, oy],
             "cols": cols, "scale": scale, "anims": index}
    if fps:
        entry["fps"] = fps
    print("  %-16s %3d frames  cell %3dx%-3d  sheet %dx%d" % (name, len(flat), cw, ch, sheet.size[0], sheet.size[1]))
    return entry


def grid_anims(get, spec, anchor):
    return {a: [(get(r, c), anchor) for r, c in cells] for a, cells in spec.items()}


# --- Sets -------------------------------------------------------------------------------

def renegade(base, prefix, files):
    anims = {}
    for anim, (fname, n, ax) in files.items():
        path = os.path.join(base, prefix + fname + ".png")
        if not os.path.exists(path):
            continue
        frames = strip(path, n) if n > 1 else [Image.open(path).convert("RGBA")]
        anims[anim] = [(f, (ax if ax is not None else f.size[0] / 2.0, 31)) for f in frames]
    return anims


def build(src, girl_sheet):
    m = {}
    # NES / SMS "Renegade" brawlers (32 px tall, drawn at 5x).
    nes = os.path.join(src, "NES_BRAWLER_Character_Renegade_FREE_FILES", "NES BRAWLER Character Renegade FREE FILES")
    sms = os.path.join(src, "SMS_BRAWLER_Character_Renegade_FREE_FILES", "SMS BRAWLER Character Renegade FREE FILES")
    files = {
        "idle": ("Idle_1_strip4", 4, None), "walk": ("Walk_1_strip4", 4, None), "punch1": ("Punch_1", 1, 8),
        "punch2": ("Punch_2", 1, 7), "kick1": ("Kick_1", 1, 8), "kick2": ("Kick_2", 1, 8),
        "headbutt": ("HeadButt_strip2", 2, 8), "stab": ("Stab", 1, 8), "hurt": ("Hurt", 1, None),
        "daze": ("Daze_strip4", 4, None), "ko": ("Knock_Out", 1, 12), "down": ("Down_Death", 1, 16),
        "getup": ("Get_Up", 1, None), "jumpkick": ("Jump_Kick_strip4", 4, 8),
    }
    m["renegade_nes"] = pack("renegade_nes", renegade(nes, "NES_Renegade_", files), 5)
    sms_files = dict(files)
    sms_files.update({"getup": ("Get_up", 1, None), "headbutt": ("Head_Butt_strip2", 2, 8), "run": ("Run_1_strip4", 4, None)})
    sms_files.pop("jumpkick")
    m["renegade_sms"] = pack("renegade_sms", renegade(sms, "Renegade_", sms_files), 5)

    # Blue-haired street fighter (64 px cells, drawn at 3x), with and without armour.
    spec3 = {
        "idle": [(0, 3), (0, 4), (0, 5), (0, 6)], "walk": [(0, 7), (0, 8), (0, 9), (0, 10)],
        "crouch": [(0, 16), (0, 17)], "sweep": [(0, 14), (0, 15)], "jab": [(2, 0), (2, 1), (2, 2)],
        "punch": [(4, 0), (4, 1), (4, 2), (4, 3)], "uppercut": [(2, 4), (2, 5)], "kick": [(2, 9), (2, 10)],
        "multikick": [(2, 12), (2, 13)], "jump": [(2, 15), (2, 16), (2, 17)], "hurt": [(3, 3), (3, 4)],
        "airhit": [(1, 1)], "down": [(3, 7)], "getup": [(3, 10)], "blast": [(4, 9), (4, 10), (4, 11), (4, 12)],
        "dash": [(5, 9), (5, 10), (5, 11)], "win": [(4, 14)], "block": [(3, 0), (3, 1)], "power": [(5, 0), (5, 1), (5, 2), (5, 3)],
    }
    for name, fname in [("char3", "Char_3.png"), ("char3_plain", "Char_3_No_Armor.png")]:
        get = grid(os.path.join(src, "Char_3", fname), 64, 64)
        anchor = foot_anchor(get(0, 3))
        m[name] = pack(name, grid_anims(get, spec3, anchor), 3)

    # Blonde brawler (64x128 cells on a solid blue background, drawn at 3x).
    if girl_sheet and os.path.exists(girl_sheet):
        get = grid(girl_sheet, 64, 128, key=(27, 102, 147))
        spec_g = {
            "idle": [(1, 4), (1, 5), (1, 6), (1, 7)], "walk": [(0, 0), (0, 1), (0, 2), (0, 3), (0, 4)],
            "run": [(2, 0), (2, 1), (2, 2), (2, 3), (2, 4), (2, 5)], "crouch": [(0, 5), (0, 6)],
            "punch": [(7, 3), (7, 4)], "lunge": [(2, 6), (2, 7)], "kick": [(1, 0), (1, 1)],
            "flykick": [(4, 1), (4, 2), (4, 3), (4, 4)], "jump": [(3, 0), (3, 1), (3, 2)],
            "hurt": [(6, 0), (6, 1)], "down": [(0, 7)], "getup": [(5, 6), (5, 7)],
        }
        anchor = foot_anchor(get(1, 4))
        m["glades_brawler"] = pack("glades_brawler", grid_anims(get, spec_g, anchor), 3)

    # Sci-fi soldier with a rifle (64 px cells, small character, drawn at 6x).
    get = grid(os.path.join(src, "sci-fi_hero_asset_pack", "sci-fi hero asset pack", "science-fiction hero.png"), 64, 64)
    spec_s = {
        "idle": [(0, 0)], "shoot": [(1, 0), (1, 1), (1, 2), (1, 3), (1, 4)], "run": [(3, c) for c in range(14)],
        "punch": [(4, c) for c in range(6)], "punch2": [(5, c) for c in range(6)], "kick": [(6, c) for c in range(7)],
        "crouch": [(7, 0)], "down": [(10, 0)], "hurt": [(9, 0), (9, 1)], "fall": [(9, 2), (9, 3)],
        "getup": [(11, c) for c in range(5)],
    }
    anchor = foot_anchor(get(0, 0))
    m["scifi_soldier"] = pack("scifi_soldier", grid_anims(get, spec_s, anchor), 6)

    # Fantasy monsters (112 px cells, drawn at 2-4x).
    fan = os.path.join(src, "Free_Fantasy_Enemy_Pack_1", "Free Fantasy Enemy Pack 1", "With Outlines")
    get = grid(os.path.join(fan, "Pumpkin.png"), 112, 112)
    m["pumpkin"] = pack("pumpkin", grid_anims(get, {
        "idle": [(0, c) for c in range(4)], "walk": [(1, c) for c in range(4)], "whip": [(2, c) for c in range(6)],
        "vines": [(3, c) for c in range(14)], "hurt": [(4, c) for c in range(1, 5)], "death": [(5, c) for c in range(7)],
    }, foot_anchor(get(0, 0))), 3)
    get = grid(os.path.join(fan, "CloudMonster.png"), 112, 112)
    m["cloud_monster"] = pack("cloud_monster", grid_anims(get, {
        "idle": [(0, c) for c in range(4)], "zap": [(1, c) for c in range(12)], "rain": [(3, c) for c in range(4)],
        "hurt": [(5, c) for c in range(1, 5)], "death": [(6, c) for c in range(6)],
    }, ((lambda b: ((b[0] + b[2]) / 2.0, b[3] + 30))(get(0, 0).getbbox()))), 4)
    get = grid(os.path.join(fan, "CursedSpirit.png"), 112, 112)
    m["cursed_spirit"] = pack("cursed_spirit", grid_anims(get, {
        "idle": [(0, c) for c in range(0, 14, 2)], "pillars": [(1, c) for c in range(14)],
        "whip": [(2, c) for c in range(14)], "hurt": [(3, c) for c in range(1, 7)], "death": [(4, c) for c in range(9)],
    }, foot_anchor(get(0, 0))), 2)

    # Crash-test dummy ("Yellow man"): 600x600 PNG sequences, scaled down to game size.
    yseq = os.path.join(src, "yellowman_-_animated_character", "yellowman - animated character", "png sequence")
    if os.path.isdir(yseq):
        s = 0.45
        def seq(folder, keep=8):
            d = os.path.join(yseq, folder)
            fs = sorted(os.listdir(d), key=lambda f: int("".join(ch for ch in f if ch.isdigit()) or 0))
            step = max(1, len(fs) // keep)
            return [Image.open(os.path.join(d, f)).convert("RGBA") for f in fs[::step]][:keep]
        ref = seq("idle")[0]
        bb = ref.getbbox()
        anchor = ((bb[0] + bb[2]) / 2.0 * s, bb[3] * s)
        def scaled(frames):
            out = []
            for f in frames:
                g = f.resize((int(f.size[0] * s), int(f.size[1] * s)), Image.LANCZOS)
                out.append((g, anchor))
            return out
        yspec = {
            "idle": ("idle", 8), "walk": ("walk foward", 8), "walk_back": ("walk backward", 8), "light": ("light punch", 6),
            "medium": ("medium punch", 6), "heavy": ("high punch", 7), "kick": ("stand high kick", 7),
            "crouch": ("crouchpack/crouch", 3), "crouch_punch": ("crouchpack/crouch Light punch", 6),
            "crouch_kick": ("crouchpack/crouch kick", 6), "crouch_block": ("crouchpack/crouch block", 3),
            "block": ("stand block", 3), "jump": ("jump", 8), "jump_kick": ("jump kick", 8), "dash": ("dash foward", 6),
            "fire": ("fire", 8), "hurt": ("head hit", 5), "body_hit": ("body hit", 5), "knockdown": ("knockdown", 9),
            "getup": ("knockdown recovery", 9), "stunned": ("stunned", 8), "roll": ("rolling foward", 8),
        }
        anims = {a: scaled(seq(folder, n)) for a, (folder, n) in yspec.items()}
        # Trim the transparent margin of the 600 px canvas before packing.
        m["crash_dummy"] = pack("crash_dummy", trim(anims), 1)

    # Hit sparks and dash streaks (32 px frames), converted to white so the game tints them.
    fxd = os.path.join(src, "Effects")
    fx = {}
    for anim, fname, w, n in [("burst", "Effect 1 - Sprite Sheet.png", 64, 6), ("star", "Effect 2 - Sprite Sheet.png", 64, 5),
                              ("crack", "Effect 3 - Sprite Sheet.png", 32, 5), ("pop", "Effect 4 - Sprite Sheet.png", 32, 5)]:
        im = Image.open(os.path.join(fxd, fname)).convert("RGBA")
        frames = [to_white(im.crop((0, i * 32, w, i * 32 + 32))) for i in range(n)]
        frames = [f for f in frames if f.getbbox()]
        fx[anim] = [(f, (w / 2.0, 16)) for f in frames]
    th = Image.open(os.path.join(src, "Thrust", "Thrusts 1 SpriteSheet.png")).convert("RGBA")
    fx["thrust"] = [(to_white(th.crop((0, i * 32, 64, i * 32 + 32))), (32, 16)) for i in range(6) if th.crop((0, i * 32, 64, i * 32 + 32)).getbbox()]
    m["fx"] = pack("fx", fx, 2)

    # Fireball (pixel-art variant), 24 frames in three colours.
    fbd = os.path.join(src, "Fireballs_by_Weentermakesgames", "Fireballs by Weentermakesgames", "FireballPixelart")
    fs = sorted(os.listdir(fbd), key=lambda f: int("".join(ch for ch in f if ch.isdigit())))
    frames = [Image.open(os.path.join(fbd, f)).convert("RGBA").crop((0, 0, 76, 54)) for f in fs]
    m["fireball"] = pack("fireball", {"fly": [(to_white(f), (52, 27)) for f in frames]}, 1)
    finish(m)
    return m


# --- Hero bodies: recoloured copies, animation maps and heights --------------------------

# Animation map per body: move ids and fighter states -> animation names.
# "cine_*" keys pick finisher poses by category (see Fighter.sprite_frame).
MAPS = {
    "crash_dummy": {"L": "light", "M": "medium", "H": "heavy", "cL": "crouch_punch", "cM": "crouch_kick", "cH": "crouch_kick",
                    "jL": "jump_kick", "jM": "jump_kick", "jH": "jump_kick", "jS": "jump_kick", "throw": "heavy",
                    "S": "fire", "fS": "dash", "bS": "roll", "dS": "fire",
                    "hitstun": "hurt", "hit_low": "body_hit", "airhit": "knockdown", "thrown": "knockdown", "knockdown": "knockdown",
                    "ko": "knockdown", "getup": "getup", "dizzy": "stunned", "walk_b": "walk_back", "block": "block",
                    "block_low": "crouch_block", "blockstun": "block", "dash_f": "dash", "win": "idle",
                    "cine_punch": "medium", "cine_kick": "kick", "cine_special": "fire", "cine_heavy": "heavy", "cine_dash": "dash",
                    "cine_air": "jump_kick", "cine_hurt": "hurt", "cine_down": "knockdown", "cine_win": "idle"},
    "glades_brawler": {"L": "punch", "M": "lunge", "H": "kick", "cL": "punch", "cM": "kick", "cH": "kick", "jL": "flykick", "jM": "flykick",
                       "jH": "flykick", "jS": "flykick", "throw": "punch", "S": "lunge", "fS": "flykick", "bS": "run", "dS": "flykick",
                       "hitstun": "hurt", "airhit": "hurt", "thrown": "hurt", "knockdown": "down", "ko": "down", "getup": "getup",
                       "dizzy": "hurt", "dash_f": "run", "walk_b": "walk", "win": "idle",
                       "cine_punch": "punch", "cine_kick": "kick", "cine_special": "lunge", "cine_heavy": "kick", "cine_dash": "run",
                       "cine_air": "flykick", "cine_hurt": "hurt", "cine_down": "down", "cine_win": "idle"},
    "scifi_soldier": {"L": "punch", "M": "punch2", "H": "kick", "cL": "punch", "cM": "kick", "cH": "kick", "jL": "kick", "jM": "kick",
                      "jH": "kick", "jS": "shoot", "throw": "punch2", "S": "shoot", "fS": "run", "bS": "shoot", "dS": "shoot",
                      "hitstun": "hurt", "airhit": "fall", "thrown": "fall", "knockdown": "down", "ko": "down", "getup": "getup",
                      "dizzy": "hurt", "walk_f": "run", "walk_b": "run", "dash_f": "run", "crouch": "crouch", "win": "idle",
                      "cine_punch": "punch", "cine_kick": "kick", "cine_special": "shoot", "cine_heavy": "punch2", "cine_dash": "run",
                      "cine_air": "kick", "cine_hurt": "hurt", "cine_down": "down", "cine_win": "idle"},
    "char3": {"L": "jab", "M": "punch", "H": "kick", "cL": "sweep", "cM": "sweep", "cH": "uppercut", "jL": "multikick", "jM": "multikick",
              "jH": "multikick", "jS": "blast", "throw": "punch", "S": "blast", "fS": "dash", "bS": "blast", "dS": "power",
              "hitstun": "hurt", "airhit": "airhit", "thrown": "airhit", "knockdown": "down", "ko": "down", "getup": "getup",
              "dizzy": "hurt", "dash_f": "dash", "block": "block", "win": "win",
              "cine_punch": "punch", "cine_kick": "kick", "cine_special": "blast", "cine_heavy": "uppercut", "cine_dash": "dash",
              "cine_air": "multikick", "cine_hurt": "hurt", "cine_down": "down", "cine_win": "win"},
    "renegade": {"L": "punch1", "M": "punch2", "H": "kick1", "cL": "punch1", "cM": "kick2", "cH": "kick2", "jL": "jumpkick", "jM": "jumpkick",
                 "jH": "jumpkick", "jS": "jumpkick", "throw": "stab", "S": "punch2", "fS": "headbutt", "bS": "kick2", "dS": "headbutt",
                 "hitstun": "hurt", "airhit": "ko", "thrown": "ko", "knockdown": "down", "ko": "down", "getup": "getup",
                 "dizzy": "daze", "dash_f": "run",
                 "cine_punch": "punch2", "cine_kick": "kick1", "cine_special": "punch1", "cine_heavy": "headbutt", "cine_dash": "walk",
                 "cine_air": "jumpkick", "cine_hurt": "hurt", "cine_down": "down", "cine_win": "idle"},
    "cursed_spirit": {"L": "whip", "M": "whip", "H": "whip", "cL": "whip", "cM": "whip", "cH": "whip", "jL": "whip", "jM": "whip", "jH": "whip",
                      "jS": "pillars", "throw": "whip", "S": "pillars", "fS": "whip", "bS": "pillars", "dS": "pillars",
                      "hitstun": "hurt", "airhit": "hurt", "thrown": "hurt", "knockdown": "hurt", "ko": "death", "getup": "idle",
                      "dizzy": "hurt", "walk_f": "idle", "walk_b": "idle", "win": "idle",
                      "cine_punch": "whip", "cine_kick": "whip", "cine_special": "pillars", "cine_heavy": "pillars", "cine_dash": "idle",
                      "cine_air": "whip", "cine_hurt": "hurt", "cine_down": "death", "cine_win": "idle"},
    "pumpkin": {"L": "whip", "M": "whip", "H": "whip", "cL": "whip", "cM": "whip", "cH": "whip", "jL": "whip", "jM": "whip", "jH": "whip",
                "jS": "vines", "throw": "whip", "S": "whip", "fS": "vines", "bS": "vines", "dS": "vines",
                "hitstun": "hurt", "airhit": "hurt", "thrown": "hurt", "knockdown": "hurt", "ko": "death", "getup": "idle",
                "dizzy": "hurt", "walk_b": "walk", "win": "idle",
                "cine_punch": "whip", "cine_kick": "whip", "cine_special": "vines", "cine_heavy": "vines", "cine_dash": "walk",
                "cine_air": "whip", "cine_hurt": "hurt", "cine_down": "death", "cine_win": "idle"},
}
MAP_OF = {"crash_dummy": "crash_dummy", "glades_brawler": "glades_brawler", "scifi_soldier": "scifi_soldier", "char3": "char3",
          "char3_plain": "char3", "renegade_nes": "renegade", "renegade_sms": "renegade", "cursed_spirit": "cursed_spirit",
          "pumpkin": "pumpkin"}

# Recolours: (base sheet, [(hue_min, hue_max, sat_min, val_max, new_hue, new_sat, val_mul[, sat_max, val_min]), ...]).
# Hues in degrees; a rule applies to pixels inside the hue band with at least
# sat_min saturation and at most val_max brightness. new_hue None keeps the hue.
HEROES = {
    "hero_flash": ("crash_dummy", [(10, 62, 0.5, 1.0, 358, 0.92, 0.82)]),
    "hero_steel": ("crash_dummy", [(10, 62, 0.5, 1.0, 215, 0.08, 0.78)]),
    "hero_supergirl": ("glades_brawler", [(325, 360, 0.25, 0.7, 222, 0.75, 1.9), (0, 4, 0.25, 0.7, 222, 0.75, 1.9),
                                          (175, 200, 0.3, 1.0, 355, 0.8, 1.45)]),
    "hero_canary": ("glades_brawler", [(325, 360, 0.25, 0.7, 230, 0.15, 0.55), (0, 4, 0.25, 0.7, 230, 0.15, 0.55),
                                       (175, 200, 0.3, 1.0, 230, 0.18, 0.45)]),
    "hero_arrow": ("scifi_soldier", [(340, 360, 0.5, 1.0, 118, 0.62, 0.85), (0, 12, 0.5, 1.0, 118, 0.62, 0.85)]),
    "hero_vigilante": ("scifi_soldier", [(340, 360, 0.5, 1.0, 212, 0.35, 0.9), (0, 12, 0.5, 1.0, 212, 0.35, 0.9)]),
    "hero_deathstroke": ("char3", [(200, 220, 0.3, 1.0, 215, 0.08, 0.55), (235, 250, 0.6, 1.0, 26, 0.95, 1.1)]),
    "hero_reverse": ("crash_dummy", [(10, 62, 0.5, 1.0, 44, 1.0, 0.8)]),
    # Enemy recolours, so no beat 'em up grunt shares a playable hero's colours.
    "enemy_renegade_red": ("renegade_nes", [(0, 360, 0.0, 1.0, 0, 0.75, 0.8, 0.05, 0.9)]),
    "enemy_renegade_green": ("renegade_sms", [(0, 360, 0.0, 0.8, 140, 0.45, 1.1, 0.05, 0.5), (205, 245, 0.8, 1.0, 30, 0.35, 0.55)]),
    "enemy_street_purple": ("char3", [(235, 250, 0.6, 1.0, 285, 0.85, 1.0), (200, 220, 0.3, 1.0, 20, 0.5, 0.9)]),
    "enemy_spirit_shadow": ("cursed_spirit", [(280, 360, 0.4, 1.0, 200, 0.45, 0.8), (0, 60, 0.4, 1.0, 175, 0.75, 1.0)]),
    "enemy_pumpkin_rotten": ("pumpkin", [(0, 45, 0.5, 1.0, 275, 0.6, 0.85), (60, 180, 0.3, 1.0, 30, 0.35, 0.7)]),
    "hero_martian": ("cursed_spirit", [(280, 360, 0.4, 1.0, 128, 0.62, 0.9), (0, 10, 0.5, 1.0, 230, 0.7, 0.85),
                                       (10, 60, 0.4, 1.0, 222, 0.6, 1.0)]),
}


def hsv_rules(img, rules):
    import colorsys
    px = img.load()
    for y in range(img.size[1]):
        for x in range(img.size[0]):
            r, g, b, a = px[x, y]
            if a == 0:
                continue
            h, sat, v = colorsys.rgb_to_hsv(r / 255.0, g / 255.0, b / 255.0)
            hd = h * 360.0
            for rule in rules:
                h0, h1, smin, vmax, nh, ns, vm = rule[:7]
                smax = rule[7] if len(rule) > 7 else 1.0
                vmin = rule[8] if len(rule) > 8 else 0.0
                if h0 <= hd <= h1 and smin <= sat <= smax and vmin <= v <= vmax:
                    rr, gg, bb = colorsys.hsv_to_rgb((nh if nh is not None else hd) / 360.0, ns, min(1.0, v * vm))
                    px[x, y] = (int(rr * 255), int(gg * 255), int(bb * 255), a)
                    break
    return img


def idle_height(name, entry):
    im = Image.open(os.path.join(OUT_DIR, name + ".png"))
    cw, ch = entry["cell"]
    f = entry["anims"].get("idle", [0])[0]
    c = entry["cols"]
    bb = im.crop(((f % c) * cw, (f // c) * ch, (f % c) * cw + cw, (f // c) * ch + ch)).getbbox()
    return (bb[3] - bb[1]) * entry["scale"] if bb else 0


def finish(m):
    """Adds hero recolours, animation maps and on-screen idle heights."""
    for hero, (base, rules) in HEROES.items():
        if base not in m:
            continue
        img = hsv_rules(Image.open(os.path.join(OUT_DIR, base + ".png")).convert("RGBA"), rules)
        img.save(os.path.join(OUT_DIR, hero + ".png"), optimize=True)
        entry = dict(m[base])
        entry["texture"] = "res://assets/sprites/%s.png" % hero
        m[hero] = entry
        MAP_OF[hero] = MAP_OF.get(base, base)
        print("  %-16s recolour of %s" % (hero, base))
    for name, entry in m.items():
        if name in MAP_OF:
            entry["map"] = MAPS[MAP_OF[name]]
        if "idle" in entry["anims"]:
            entry["height"] = idle_height(name, entry)


def trim(anims):
    """Crops large canvases to the union of opaque pixels, keeping anchors aligned."""
    x0 = y0 = 10 ** 9
    x1 = y1 = -1
    for frames in anims.values():
        for im, (ax, ay) in frames:
            bb = im.getbbox()
            if bb:
                x0, y0 = min(x0, bb[0] - ax), min(y0, bb[1] - ay)
                x1, y1 = max(x1, bb[2] - ax), max(y1, bb[3] - ay)
    out = {}
    for a, frames in anims.items():
        out[a] = []
        for im, (ax, ay) in frames:
            box = (int(ax + x0), int(ay + y0), int(ax + x1) + 1, int(ay + y1) + 1)
            out[a].append((im.crop(box), (ax - box[0], ay - box[1])))
    return out


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)
    src = sys.argv[1]
    girl = sys.argv[2] if len(sys.argv) > 2 else None
    print("Building sprite sheets from", src)
    manifest = build(src, girl)
    path = os.path.join(ROOT, "data", "sprites.json")
    with open(path, "w") as f:
        json.dump({"_doc": "Generated by tools/import_assets.py. Sources and licences: docs/ASSETS.md.", "sets": manifest}, f, indent=1)
    print("Wrote", path)


if __name__ == "__main__":
    main()
