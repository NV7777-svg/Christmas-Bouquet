"""
Merry Christmas, My Love: a 3D animated ASCII Christmas gift and bouquet.

Zero external dependencies. Pure Python 3.8+ standard library.
Inspired by Red Ivan Clay's probable-waffle (https://github.com/snappytappyy/probable-waffle),
rebuilt with a clickable gift box reveal, poinsettias, velvet roses, pine cones,
holly berries, evergreen boughs, fairy lights, falling snow, and 24-bit truecolor support.

Controls:
    click / enter  open the present
    g              wrap the bouquet back into a present
    space          open present, or pause / resume spinning
    + / -          spin faster / slower
    r              reverse spin direction
    n              skip to the next message
    s              cycle snow mode (normal -> heavy -> gentle -> off)
    q              quit

Customize without editing code (optional environment variables):
    BOUQUET_TITLE="Merry Christmas, My Love"
    BOUQUET_TO="Her Name"
    BOUQUET_FROM="Your Name"
    BOUQUET_SIGNATURE="made with love"
    BOUQUET_MESSAGE="one custom message"
    BOUQUET_GIFT=0
    BOUQUET_INTRO=0
    BOUQUET_SNOW=normal        (normal | heavy | gentle | off)
    BOUQUET_FPS=24
    BOUQUET_SPIN=0.48
    BOUQUET_TILT=0.30
    BOUQUET_CAMERA_DISTANCE=4.1
    BOUQUET_COLOR=auto         (auto | truecolor | 256)
    BOUQUET_ASCII_ONLY=0

Optional snapshot mode (renders one frame and exits):
    python christmas_bouquet.py --snapshot 6.5 --size 110x38 --stage open
    python christmas_bouquet.py --snapshot 2.0 --size 104x38 --stage gift
"""

import argparse
import math
import os
import random
import shutil
import sys
import textwrap
import time


# ---------------------------------------------------------------------------
# Configuration helpers
# ---------------------------------------------------------------------------

def _env_float(name, default, minimum=None):
    try:
        value = float(os.getenv(name, default))
        if not math.isfinite(value):
            value = float(default)
    except (TypeError, ValueError):
        value = float(default)
    return max(minimum, value) if minimum is not None else value


def _env_text(name, default):
    value = os.getenv(name)
    return default if value is None else value


def _env_flag(name, default):
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() not in ("0", "false", "no", "off", "")


TITLE = _env_text("BOUQUET_TITLE", "Merry Christmas, My Love")
TO_NAME = _env_text("BOUQUET_TO", "")
FROM_NAME = _env_text("BOUQUET_FROM", "")
_DEFAULT_SIG = (
    f"made with love by {FROM_NAME}"
    if FROM_NAME
    else "made with love"
)
SIGNATURE = _env_text("BOUQUET_SIGNATURE", _DEFAULT_SIG)

MESSAGES = [
    "Merry Christmas, my love.",
    "You make every winter feel warm.",
    "If I could wrap up how much I love you, it would look a bit like this.",
    "No water needed. Just evergreens, snow, and a little Python.",
    "Here is to every Christmas still ahead of us.",
]
if os.getenv("BOUQUET_MESSAGE"):
    MESSAGES = [os.getenv("BOUQUET_MESSAGE")]

FPS = max(1, int(_env_float("BOUQUET_FPS", 24, 1)))
SPIN_SPEED = _env_float("BOUQUET_SPIN", 0.48)
TILT = _env_float("BOUQUET_TILT", 0.30)
CAM_DIST = _env_float("BOUQUET_CAMERA_DISTANCE", 4.1, 0.8)
INTRO = _env_flag("BOUQUET_INTRO", True)
START_GIFT = _env_flag("BOUQUET_GIFT", True)
ASCII_ONLY = _env_flag("BOUQUET_ASCII_ONLY", False)

SNOW_MODES = ("normal", "heavy", "gentle", "off")
_env_snow = _env_text("BOUQUET_SNOW", "normal").strip().lower()
INITIAL_SNOW_MODE = _env_snow if _env_snow in SNOW_MODES else "normal"

SNOW_COUNTS = {
    "normal": (58, 34, 16),   # (far, mid, near)
    "heavy": (105, 62, 28),
    "gentle": (28, 16, 8),
    "off": (0, 0, 0),
}
NUM_HEARTS = 9
TYPE_CPS = 26.0

HEART = "<3" if ASCII_ONLY else "\u2665"
HEART_CHAR = "*" if ASCII_ONLY else "\u2665"
MID_DOT = "." if ASCII_ONLY else "\u00b7"
STAR_SMALL = "." if ASCII_ONLY else "\u00b7"
SNOW_FAR = (".", ",") if ASCII_ONLY else (".", "\u00b7")
SNOW_MID = ("+", "*", "o") if ASCII_ONLY else ("+", "\u00b0", "\u00b7")
SNOW_NEAR = ("*", "+", "O") if ASCII_ONLY else ("*", "\u2022", "+", "\u00d7")


# ---------------------------------------------------------------------------
# Color palettes (RGB tuples for smooth truecolor + automatic 256-color map)
# ---------------------------------------------------------------------------

def _hex(s):
    s = s.lstrip("#")
    return (int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16))


def _pal(*hexes):
    return tuple(_hex(h) for h in hexes)


def _rgb_to_ansi256(rgb):
    r, g, b = rgb
    if r == g == b:
        if r < 8:
            return 16
        if r > 248:
            return 231
        return 232 + round((r - 8) / 247 * 24)
    ri = round(r / 255 * 5)
    gi = round(g / 255 * 5)
    bi = round(b / 255 * 5)
    return 16 + 36 * ri + 6 * gi + bi


def detect_color_mode():
    pref = _env_text("BOUQUET_COLOR", "auto").strip().lower()
    if pref in ("truecolor", "24bit", "rgb"):
        return "truecolor"
    if pref in ("256", "8bit"):
        return "256"
    colorterm = os.getenv("COLORTERM", "").lower()
    if "truecolor" in colorterm or "24bit" in colorterm:
        return "truecolor"
    if os.getenv("WT_SESSION") or os.getenv("TERM_PROGRAM") in (
        "iTerm.app", "WezTerm", "vscode", "Alacritty", "kitty", "Hyper", "ghostty"
    ):
        return "truecolor"
    return "256"


def make_ansi_encoder(color_mode):
    cache = {}
    if color_mode == "truecolor":
        def enc(rgb):
            code = cache.get(rgb)
            if code is None:
                code = f"\033[38;2;{rgb[0]};{rgb[1]};{rgb[2]}m"
                cache[rgb] = code
            return code
    else:
        def enc(rgb):
            code = cache.get(rgb)
            if code is None:
                code = f"\033[38;5;{_rgb_to_ansi256(rgb)}m"
                cache[rgb] = code
            return code
    return enc


# Flowers (high-contrast florist palette so each bloom reads distinctly)
POINSETTIA_OUTER = _pal("#45040c", "#730916", "#a81420", "#d62228", "#ef3c38", "#ff665c", "#ff968a")
POINSETTIA_INNER = _pal("#7a0814", "#b51420", "#e32c28", "#f74d43", "#ff7769", "#ffa699")
POINSETTIA_CORE = _pal("#785509", "#b38110", "#e8b323", "#ffd954", "#fff4ab")

VELVET_ROSE = _pal("#2b0209", "#4f0614", "#7d0e22", "#b01834", "#dc2e4a", "#f25870", "#ff8fa0", "#ffc7cf")
BLUSH_ROSE = _pal("#5e3440", "#8a4f60", "#b86f84", "#de94a8", "#f2b8c7", "#fad6df", "#fff2f6")
IVORY_ROSE = _pal("#5c5650", "#857e76", "#ada69d", "#d1cbc2", "#e8e3dc", "#f7f4f0", "#ffffff")

TULIP_RED = _pal("#45050d", "#7a0c1a", "#b01b2a", "#dc2e3d", "#f55966", "#ff949e")
TULIP_IVORY = _pal("#635d56", "#8f8880", "#b8b1a8", "#dbd5cc", "#f2eee8", "#ffffff")
TULIP_GOLD = _pal("#6e4a0a", "#a37012", "#d49a1e", "#f2c138", "#ffe073", "#fff4bf")

HELLEBORE_WHITE = _pal("#595e69", "#818794", "#aab0bd", "#cfd4de", "#ebedf2", "#ffffff")
HELLEBORE_BLUSH = _pal("#61434c", "#8c6370", "#b88997", "#d9b0bc", "#f2d8e0", "#fff5f8")
STAMEN_GOLD = _pal("#80590d", "#ba8818", "#ebb82a", "#ffdc64", "#fff5be")

HOLLY_BERRY = _pal("#59050e", "#990c1a", "#d61a28", "#f53b44", "#ff7578", "#ffd1d4")
PINE_CONE = _pal("#331c10", "#522f1c", "#754428", "#995e3a", "#bd8156", "#d9ac84")
PINE_CONE_FROST = _pal("#ced9e3", "#ebf1f7", "#ffffff")

# Foliage (quiet dark pine behind blooms so flowers leap forward)
EVERGREEN = _pal("#082216", "#0e3121", "#15452f", "#1e593d", "#296e4c", "#3b8761", "#57a37c")
EVERGREEN_FROST = _pal("#1a3830", "#274f44", "#37695b", "#4e8777", "#74ab9b", "#a8cfc2")
HOLLY_LEAF = _pal("#082415", "#103822", "#185031", "#236b43", "#328757", "#53a374")
EUCALYPTUS = _pal("#223b35", "#32544b", "#466e63", "#5e8a7e", "#7ea89c", "#a5c9be", "#cfe3dc")
CINNAMON = _pal("#452212", "#69361c", "#8f4e2a", "#b56a3f", "#d68d5e")
CORE_GREEN = _pal("#06170f", "#0b2418", "#103323", "#16422d")

# Gift box & confetti burst
GIFT_PAPER = _pal("#47050e", "#730916", "#a61224", "#d62436", "#ef4452", "#ff7580", "#ffadb3")
GIFT_LID = _pal("#540611", "#850c1b", "#bd182c", "#e82e3f", "#ff5763", "#ff8d96", "#ffc2c7")
GIFT_GOLD = _pal("#7a580e", "#ad7e16", "#d9a92a", "#f5cf52", "#ffe68c", "#fff8cf")
GIFT_BOW = _pal("#8f6712", "#c4911f", "#ebb936", "#ffdc66", "#fff2a8", "#ffffff")


# ---------------------------------------------------------------------------
# 3D Christmas Gift Box builder & unwrap animation
# ---------------------------------------------------------------------------

def build_gift(density=1.0):
    K = max(0.8, min(1.5, density))
    body = []
    lid = []

    def add_pt(target, x, y, z, n, pal, tone=0.0, ov=None, zb=0.0):
        target.append((x, y, z, n[0], n[1], n[2], pal, tone, False, ov, zb))

    def fill_face(target, center_fn, normal, nu, nv, hw_u, hw_v, pal_base, rib_u, rib_v,
                  rib_width=0.085, is_top=False, is_lid=False):
        for iu in range(nu):
            u = (iu / max(1, nu - 1)) * 2.0 - 1.0
            uu = u * hw_u
            for iv in range(nv):
                v = (iv / max(1, nv - 1)) * 2.0 - 1.0
                vv = v * hw_v
                px, py, pz = center_fn(uu, vv)
                on_rib = (rib_u and abs(uu) < rib_width) or (rib_v and abs(vv) < rib_width)
                near_rib = (
                    (rib_u and rib_width <= abs(uu) < rib_width + 0.022)
                    or (rib_v and rib_width <= abs(vv) < rib_width + 0.022)
                )
                edge = max(abs(u), abs(v)) > 0.90
                if on_rib:
                    sheen = 0.20 if (abs(uu) < 0.025 if rib_u else abs(vv) < 0.025) else 0.08
                    add_pt(target, px, py, pz, normal, GIFT_GOLD, sheen, None, 0.0 if normal[1] < -0.5 else 0.018)
                else:
                    tone = 0.02
                    if near_rib:
                        tone -= 0.26
                    if edge:
                        tone -= 0.14
                    if is_lid and v < -0.78 and not is_top:
                        tone -= 0.22
                    if not is_top and ((iu + iv * 2) % 13 == 0) and not near_rib and not edge:
                        add_pt(target, px, py, pz, normal, GIFT_GOLD, 0.28, STAR_SMALL, 0.012)
                    else:
                        add_pt(target, px, py, pz, normal, pal_base, tone, None, 0.0)

    # Box body (y: -0.34 .. 0.20, half-width: 0.37)
    hw = 0.37
    yb0, yb1 = -0.34, 0.20
    ym = 0.5 * (yb0 + yb1)
    hh = 0.5 * (yb1 - yb0)
    ns = max(16, int(22 * K))
    nh = max(12, int(17 * K))
    fill_face(body, lambda u, v: (u, ym + v, hw), (0.0, 0.0, 1.0), ns, nh, hw, hh, GIFT_PAPER, True, False)
    fill_face(body, lambda u, v: (u, ym + v, -hw), (0.0, 0.0, -1.0), ns, nh, hw, hh, GIFT_PAPER, True, False)
    fill_face(body, lambda u, v: (hw, ym + v, u), (1.0, 0.0, 0.0), ns, nh, hw, hh, GIFT_PAPER, True, False)
    fill_face(body, lambda u, v: (-hw, ym + v, u), (-1.0, 0.0, 0.0), ns, nh, hw, hh, GIFT_PAPER, True, False)
    fill_face(body, lambda u, v: (u, yb0, v), (0.0, -1.0, 0.0), ns, ns, hw, hw, GIFT_PAPER, True, True)

    # Removable lid (slightly wider overhang, y: 0.14 .. 0.30)
    lw = 0.415
    yl0, yl1 = 0.14, 0.30
    ylm = 0.5 * (yl0 + yl1)
    lhh = 0.5 * (yl1 - yl0)
    nl = max(18, int(24 * K))
    nlh = max(6, int(8 * K))
    fill_face(lid, lambda u, v: (u, ylm + v, lw), (0.0, 0.0, 1.0), nl, nlh, lw, lhh, GIFT_LID, True, False, 0.09, False, True)
    fill_face(lid, lambda u, v: (u, ylm + v, -lw), (0.0, 0.0, -1.0), nl, nlh, lw, lhh, GIFT_LID, True, False, 0.09, False, True)
    fill_face(lid, lambda u, v: (lw, ylm + v, u), (1.0, 0.0, 0.0), nl, nlh, lw, lhh, GIFT_LID, True, False, 0.09, False, True)
    fill_face(lid, lambda u, v: (-lw, ylm + v, u), (-1.0, 0.0, 0.0), nl, nlh, lw, lhh, GIFT_LID, True, False, 0.09, False, True)
    fill_face(lid, lambda u, v: (u, yl1, v), (0.0, 1.0, 0.0), nl, nl, lw, lw, GIFT_LID, True, True, 0.09, True, True)

    # Sculpted 4-loop plush gold bow crowning the lid (wide curved loops, no pointy ears)
    n_arch = max(20, int(26 * K))
    n_wid = max(5, int(6 * K))
    for k in range(4):
        az = k * (math.pi * 0.5) + 0.42
        ca_, sa_ = math.cos(az), math.sin(az)
        px_, pz_ = -sa_, ca_
        for iu in range(n_arch):
            u = iu / max(1, n_arch - 1)
            th = u * math.pi
            rad = 0.03 + 0.30 * (max(0.0, math.sin(th)) ** 0.78)
            ht = yl1 + 0.012 + 0.145 * math.sin(th)
            width = 0.064 * (0.45 + 0.55 * math.sin(th))
            n_out = norm((ca_ * math.cos(th * 0.7), 0.82, sa_ * math.cos(th * 0.7)))
            for iv in range(n_wid):
                v = (iv / max(1, n_wid - 1)) * 2.0 - 1.0
                xx = ca_ * rad + px_ * width * v
                zz = sa_ * rad + pz_ * width * v
                yy = ht + 0.012 * (1.0 - abs(v))
                tone = 0.22 + 0.18 * math.sin(th) - 0.16 * (1.0 - abs(v)) * 0.5
                add_pt(lid, xx, yy, zz, n_out, GIFT_BOW, tone, None, 0.025)

    # Center bow knot
    for i in range(6):
        for j in range(6):
            for k in range(3):
                xx = (i / 5.0 * 2.0 - 1.0) * 0.06
                zz = (j / 5.0 * 2.0 - 1.0) * 0.06
                yy = yl1 + 0.03 + k * 0.028
                add_pt(lid, xx, yy, zz, norm((xx, 0.9, zz)), GIFT_BOW, 0.34, None, 0.035)

    return body, lid


def draw_transformed_points(plist, cam, zbuf, chars, colors, view_top, view_bottom, cols,
                            dy=0.0, scale_xyz=1.0, local_rot_z=0.0, local_rot_x=0.0,
                            fade=1.0, pivot_y_local=0.0, sy_mul=1.0, sx_mul=1.0):
    if fade <= 0.04:
        return
    ca, sa, ct, st, cx, cy, sxs, scale = cam
    cz = math.cos(local_rot_z)
    sz = math.sin(local_rot_z)
    cxr = math.cos(local_rot_x)
    sxr = math.sin(local_rot_x)
    cam_dist, piv = CAM_DIST, PIVOT_Y
    lx, ly, lz = LX, LY, LZ
    shade, ns = SHADE, len(SHADE)
    for x, y, z, nx, ny, nz, pal, tone, two, ov, zb in plist:
        lx_ = x * scale_xyz * sx_mul
        ly_ = (y - pivot_y_local) * scale_xyz * sy_mul
        lz_ = z * scale_xyz * sx_mul
        if local_rot_z:
            lx_, ly_ = lx_ * cz - ly_ * sz, lx_ * sz + ly_ * cz
            nx, ny = nx * cz - ny * sz, nx * sz + ny * cz
        if local_rot_x:
            ly_, lz_ = ly_ * cxr - lz_ * sxr, ly_ * sxr + lz_ * cxr
            ny, nz = ny * cxr - nz * sxr, ny * sxr + nz * cxr
        wx = lx_
        wy = ly_ + pivot_y_local + dy
        wz = lz_

        xr = wx * ca - wz * sa
        zr = wx * sa + wz * ca
        yp = wy - piv
        yt = yp * ct - zr * st
        zt = yp * st + zr * ct
        denom = cam_dist - zt
        if denom < 0.25:
            continue
        f = cam_dist / denom
        col = int(cx + xr * f * sxs)
        row = int(cy - yt * f * scale)
        if row < view_top or row >= view_bottom or col < 0 or col >= cols:
            continue
        zz = zt + zb
        zrow = zbuf[row]
        if zz <= zrow[col]:
            continue
        nxr = nx * ca - nz * sa
        nzr = nx * sa + nz * ca
        nyt = ny * ct - nzr * st
        nzt = ny * st + nzr * ct
        dot = nxr * lx + nyt * ly + nzt * lz
        if two and dot < 0.0:
            dot = -dot * 0.55
        b = (AMBIENT + 0.72 * (dot if dot > 0.0 else 0.0) + tone) * fade
        b = 0.0 if b < 0.0 else (0.999 if b > 0.999 else b)
        zrow[col] = zz
        chars[row][col] = ov or shade[int(b * ns)]
        colors[row][col] = pal[int(b * len(pal))]


def spawn_confetti():
    out = []
    glyphs = ("*", "+", "o", HEART_CHAR)
    for _ in range(56):
        az = random.uniform(0.0, 2.0 * math.pi)
        spd = random.uniform(0.55, 1.55)
        vy = random.uniform(0.95, 2.05)
        out.append([
            random.uniform(-0.18, 0.18),
            random.uniform(0.18, 0.34),
            random.uniform(-0.18, 0.18),
            math.cos(az) * spd,
            vy,
            math.sin(az) * spd,
            random.choice(CONFETTI_PALS),
            random.choice(glyphs),
            random.uniform(1.6, 2.9),
        ])
    return out


def update_confetti(confetti, dt):
    alive = []
    for c in confetti:
        c[0] += c[3] * dt
        c[1] += c[4] * dt
        c[2] += c[5] * dt
        c[3] *= 1.0 - min(0.9, 1.4 * dt)
        c[5] *= 1.0 - min(0.9, 1.4 * dt)
        c[4] -= 2.1 * dt
        c[8] -= dt
        if c[8] > 0.0:
            alive.append(c)
    return alive


# Wrap, tissue, ribbon, tag (luminous ivory-cream & emerald wrap with gold trim and ruby-crimson bow)
WRAP_CREAM = _pal("#5e5449", "#877a6b", "#b2a493", "#d4c8b8", "#eae0d2", "#f7f1e7", "#fffcf6")
WRAP_FOREST = _pal("#123d2d", "#1c5640", "#287255", "#388e6b", "#50ab84", "#75c4a1")
WRAP_GOLD_BAND = _pal("#8c6918", "#bd9024", "#e3b73d", "#f7d463", "#ffe896", "#fff6d1")
WRAP_CUFF = _pal("#7a6e60", "#a69888", "#cdc0af", "#e8ded0", "#f7f1e8", "#ffffff")
TISSUE_IVORY = _pal("#7d756f", "#a69e97", "#ccc4bc", "#e6dfd8", "#f7f3ee", "#ffffff")
TISSUE_WINE = _pal("#57101f", "#7d1a2e", "#a62940", "#cc4058", "#e8647a", "#f795a5")
RIBBON_RED = _pal("#590611", "#8c0e1d", "#bf1b2d", "#e62e3e", "#f75664", "#ff969e", "#ffd4d7")
RIBBON_GOLD = _pal("#7a5812", "#ad7e1a", "#d9a72e", "#f2ca50", "#ffe382", "#fff6c7")
PRINT_GOLD = _pal("#b8881e", "#e0b338", "#f7d464", "#fff0ad")
PRINT_HEART = _pal("#991528", "#cf233a", "#f0465c", "#ff8f9d")
TWINE = _pal("#73593d", "#9e7c56", "#c7a379", "#e8cba5")
TAG_PAPER = _pal("#9c907f", "#c4b7a4", "#e0d5c5", "#f2ebe0", "#fffcf7")
CUT_END = _pal("#6e8061", "#9bb088", "#c8d9b8", "#e8f2dc")
CONFETTI_PALS = (GIFT_BOW, RIBBON_RED, IVORY_ROSE, EVERGREEN)

# Atmosphere & UI (dimmer stars so bright falling snow clearly dominates)
SNOW_FAR_RGB = _pal("#4c5e78", "#6f84a3")
SNOW_MID_RGB = _pal("#9eb2cc", "#c7d7eb", "#e6effa")
SNOW_NEAR_RGB = _pal("#dce7f5", "#f0f6ff", "#ffffff")
STAR_RGB = _pal("#28303d", "#3c4759", "#5c6a80", "#8fa0b8")
FAIRY_WARM = _pal("#996e14", "#d9a226", "#ffd25c", "#fff1b8", "#ffffff")
FAIRY_SOFT = _pal("#705212", "#a87e1f", "#dfb442", "#fbe492")
HEART_FLOAT = _pal("#991c2e", "#cf2d44", "#ed5a6c", "#ff98a4")
TITLE_WHITE = _hex("#f7f4ef")
TITLE_GOLD = _hex("#ffd97d")
TITLE_ROSE = _hex("#ff9eab")
MSG_IVORY = _hex("#f4efe7")
MSG_GOLD = _hex("#f7cf6c")
MSG_BLUSH = _hex("#f7a3ae")
SIG_RGB = _pal("#5c6370", "#767f8f", "#919bad")
HINT_RGB = _pal("#565e6d", "#747e91")

SHADE = ".:-=+*%@"
PETAL_SHADE = ".,:;=+*#%@"
CORE_SHADE = ".,::"
RESET = "\033[0m"


# ---------------------------------------------------------------------------
# 3D Geometry constants
# ---------------------------------------------------------------------------

PIVOT_Y = 0.20
TOP_Y = 1.12
INV_2PI = 1.0 / (2.0 * math.pi)
AMBIENT = 0.38

_L = (-0.42, 0.58, 0.70)
_ln = math.sqrt(sum(v * v for v in _L))
LX, LY, LZ = (v / _ln for v in _L)

CEN = (0.0, 0.16, 0.0)
DOME = 0.65
CORE_R = 0.50
NECK = (0.0, -0.10, 0.0)
STEM_CUT = 0.24

Y0, Y1, R0, R1 = -0.36, 0.28, 0.068, 0.49
KC = (R1 - R0) / (Y1 - Y0)
BY = -0.05

POINSETTIA, ROSE, HELLEBORE, TULIP, PINECONE, BERRY = range(6)
RADIAL = {
    POINSETTIA: 1.02,
    ROSE: 1.00,
    HELLEBORE: 1.02,
    TULIP: 1.11,
    PINECONE: 0.99,
    BERRY: 0.98,
}
NTAB = 96


# ---------------------------------------------------------------------------
# Vector & math helpers
# ---------------------------------------------------------------------------

def norm(v):
    m = math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2]) or 1.0
    return (v[0] / m, v[1] / m, v[2] / m)


def cross(a, b):
    return (
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    )


def basis(axis):
    helper = (0.0, 1.0, 0.0) if abs(axis[1]) < 0.9 else (1.0, 0.0, 0.0)
    u = norm(cross(helper, axis))
    return u, cross(axis, u)


def add(p, d, k):
    return (p[0] + d[0] * k, p[1] + d[1] * k, p[2] + d[2] * k)


def dist(a, b):
    dx = a[0] - b[0]
    dy = a[1] - b[1]
    dz = a[2] - b[2]
    return math.sqrt(dx * dx + dy * dy + dz * dz)


def lerp_rgb(a, b, t):
    t = 0.0 if t < 0.0 else (1.0 if t > 1.0 else t)
    return (
        int(a[0] + (b[0] - a[0]) * t),
        int(a[1] + (b[1] - a[1]) * t),
        int(a[2] + (b[2] - a[2]) * t),
    )


def ease_out_back(x):
    x = min(1.0, max(0.0, x))
    c1 = 1.70158
    c3 = c1 + 1.0
    return 1.0 + c3 * (x - 1.0) ** 3 + c1 * (x - 1.0) ** 2


def _rot(v, ca, sa, ct, st):
    xr = v[0] * ca - v[2] * sa
    zr = v[0] * sa + v[2] * ca
    return xr, v[1] * ct - zr * st, v[1] * st + zr * ct


def cone_r(y):
    return max(R0, R0 + KC * (y - Y0))


def on_cone(xo, y, lift):
    rad = cone_r(y)
    phi = max(-1.5, min(1.5, xo / rad))
    sp, cp = math.sin(phi), math.cos(phi)
    return rad * sp, rad * cp + lift, norm((sp, -KC, cp))


# ---------------------------------------------------------------------------
# Flower models & lookup tables
# ---------------------------------------------------------------------------

def _flower_tables(kind):
    reach_outer = []
    reach_inner = []
    tone = []
    for i in range(NTAB):
        ph = (i + 0.5) / NTAB * 2.0 * math.pi
        if kind == ROSE:
            r = 0.91 + 0.09 * math.cos(5.0 * ph)
            reach_outer.append(r)
            reach_inner.append(0.0)
            tone.append(0.0)
        elif kind == POINSETTIA:
            # 7 crisp lanceolate star bracts with clean separation between points
            c_out = abs(math.cos(7.0 * ph / 2.0))
            ro = 0.28 + 0.72 * (c_out ** 1.05)
            # 5 offset inner bracts in brighter scarlet
            c_in = abs(math.cos(5.0 * (ph + 0.62) / 2.0))
            ri = 0.22 + 0.54 * (c_in ** 1.08)
            vein = 0.22 * math.exp(-((math.sin(7.0 * ph / 2.0)) / 0.16) ** 2)
            reach_outer.append(ro)
            reach_inner.append(ri)
            tone.append(0.18 * (c_out - 0.45) + vein * 0.65)
        elif kind == HELLEBORE:
            # 5 distinct rounded snow-white petals with crisp dark V-notches
            c = abs(math.cos(5.0 * ph / 2.0))
            ro = 0.28 + 0.72 * (c ** 0.72)
            edge = -0.34 * math.exp(-(math.sin(5.0 * ph / 2.0) / 0.15) ** 2)
            reach_outer.append(ro)
            reach_inner.append(0.0)
            tone.append(edge + 0.16 * (c - 0.45))
        else:
            reach_outer.append(1.0)
            reach_inner.append(0.0)
            tone.append(0.0)
    return reach_outer, reach_inner, tone


_TABLES = {
    ROSE: _flower_tables(ROSE),
    POINSETTIA: _flower_tables(POINSETTIA),
    HELLEBORE: _flower_tables(HELLEBORE),
}


class Flower:
    __slots__ = (
        "kind", "pos", "axis", "u", "v", "pal", "ipal", "cpal",
        "R", "seed", "delay", "reach", "inner", "tone", "cr", "base", "slope", "cup",
    )

    def __init__(self, kind, pos, axis, pal, R, seed, delay, ipal=None, cpal=None):
        self.kind = kind
        self.pos = pos
        self.axis = axis
        self.u, self.v = basis(axis)
        self.pal = pal
        self.ipal = ipal
        self.cpal = cpal
        self.R = R
        self.seed = seed
        self.delay = delay
        self.reach, self.inner, self.tone = _TABLES.get(kind, ([], [], []))
        if kind == POINSETTIA:
            self.cr, self.base, self.slope, self.cup = 0.20, 0.58, 0.18, 0.16
        elif kind == ROSE:
            self.cr, self.base, self.slope, self.cup = 0.0, 0.58, 0.0, 0.46
        elif kind == HELLEBORE:
            self.cr, self.base, self.slope, self.cup = 0.25, 0.66, 0.16, 0.20
        else:
            self.cr, self.base, self.slope, self.cup = 0.0, 0.58, 0.0, 0.0


# ---------------------------------------------------------------------------
# Scene builder
# ---------------------------------------------------------------------------

class Scene:
    __slots__ = ("pts", "flowers", "lights", "babies", "sparkles", "flies", "stars", "K")


LEAF_OFFS = (
    (-0.7, 0.0), (-0.3, -0.45), (-0.3, 0.0), (-0.3, 0.45),
    (0.1, -0.5), (0.1, 0.0), (0.1, 0.5), (0.5, 0.0),
)


def build_scene(density=1.0):
    rnd = random.Random(20261225)  # Christmas seed
    K = max(0.6, min(1.6, density))
    two_pi = 2.0 * math.pi

    def n1(n):
        return max(3, int(n * K))

    pts = []

    def P(x, y, z, n, pal, tone=0.0, two=True, ov=None, zb=0.0):
        pts.append((x, y, z, n[0], n[1], n[2], pal, tone, two, ov, zb))

    # Curated florist arrangement: larger hero blooms alternating red, ivory, blush, and gold
    # (kind, outer_pal, inner_pal, center_pal, radius, preferred_az_or_None, el_deg_range)
    specs = []
    # 3 large iconic crimson Poinsettias spaced 120° around the dome
    for i, az in enumerate((0.0, 2.094, 4.189)):
        specs.append((POINSETTIA, POINSETTIA_OUTER, POINSETTIA_INNER, POINSETTIA_CORE, 0.260 if i == 0 else 0.245, az, (20, 34)))

    # 3 large Velvet Ruby Roses cleanly nestled between poinsettias
    for az in (1.047, 3.142, 5.236):
        specs.append((ROSE, VELVET_ROSE, None, None, 0.228, az, (22, 38)))

    # 4 crisp Snow-White Ivory Roses perched just above for maximum contrast
    for az in (0.48, 2.05, 3.62, 5.19):
        specs.append((ROSE, IVORY_ROSE, None, None, 0.218, az, (38, 56)))

    # 3 soft Blush-Pink winter roses
    for az in (1.28, 3.37, 5.46):
        specs.append((ROSE, BLUSH_ROSE, None, None, 0.206, az, (48, 66)))

    # 3 Frosted White / Blush Hellebores with bright golden centers
    for i, (pal, az) in enumerate(((HELLEBORE_WHITE, 0.26), (HELLEBORE_BLUSH, 2.36), (HELLEBORE_WHITE, 4.45))):
        specs.append((HELLEBORE, pal, None, STAMEN_GOLD, 0.205, az, (54, 70)))

    # 3 tall sculpted Tulips crowning the peak
    for i, pal in enumerate((TULIP_RED, TULIP_IVORY, TULIP_GOLD)):
        specs.append((TULIP, pal, None, None, 0.156, 0.7 + i * 2.094, (68, 84)))

    # 3 frosted Pine cones around the lower edge
    for i in range(3):
        specs.append((PINECONE, PINE_CONE, None, None, 0.132, 0.60 + i * (two_pi / 3.0), (14, 24)))

    # 4 glossy Ruby Holly berry clusters with spiked leaves at the rim
    for i in range(4):
        specs.append((BERRY, HOLLY_BERRY, None, None, 0.095, 0.22 + i * (two_pi / 4.0), (10, 20)))

    placed = []
    slots = []
    for idx in sorted(range(len(specs)), key=lambda i: -specs[i][4]):
        kind, pal, ipal, cpal, R, pref_az, (el_lo, el_hi) = specs[idx]
        slo = math.sin(math.radians(el_lo))
        shi = math.sin(math.radians(el_hi))
        factor = 0.84
        best_pos = None
        best_d = None
        for attempt in range(420):
            if attempt and attempt % 70 == 0:
                factor *= 0.92
            s = rnd.uniform(slo, shi)
            c = math.sqrt(max(0.0, 1.0 - s * s))
            if pref_az is not None and attempt < 180:
                az = pref_az + rnd.uniform(-0.42, 0.42)
            else:
                az = rnd.uniform(0.0, two_pi)
            d = (c * math.cos(az), s, c * math.sin(az))
            pos = add(CEN, d, DOME * RADIAL[kind] * rnd.uniform(0.97, 1.03))
            if all(dist(pos, q) >= factor * (R + rq) for q, rq in placed):
                best_pos, best_d = pos, d
                break
        if best_pos is None:
            az = pref_az if pref_az is not None else rnd.uniform(0.0, two_pi)
            s = 0.5 * (slo + shi)
            c = math.sqrt(max(0.0, 1.0 - s * s))
            best_d = (c * math.cos(az), s, c * math.sin(az))
            best_pos = add(CEN, best_d, DOME * RADIAL[kind])
        placed.append((best_pos, R))
        slots.append((kind, pal, ipal, cpal, R, best_pos, best_d))

    # Sort lower-to-higher so bloom intro rises naturally from rim to crown
    slots.sort(key=lambda item: item[6][1])

    flowers = []
    for rank, (kind, pal, ipal, cpal, R, pos, d) in enumerate(slots):
        axis = norm((
            d[0] + rnd.uniform(-0.14, 0.14),
            d[1] + rnd.uniform(-0.06, 0.18),
            d[2] + rnd.uniform(-0.14, 0.14),
        ))
        base = add(pos, axis, -0.03)
        if base[1] > STEM_CUT:
            tcut = (base[1] - STEM_CUT) / (base[1] - NECK[1])
            ns = n1(20)
            for j in range(ns):
                tt = tcut * j / max(1, ns - 1)
                P(
                    base[0] + (NECK[0] - base[0]) * tt,
                    base[1] + (NECK[1] - base[1]) * tt,
                    base[2] + (NECK[2] - base[2]) * tt,
                    (axis[0], 0.0, axis[2]),
                    EVERGREEN,
                    -0.24,
                )

        if kind == PINECONE:
            # 3D Fibonacci spiral overlapping pine cone scales with frosted tips
            bu, bv = basis(axis)
            total = n1(78)
            golden = math.pi * (3.0 - math.sqrt(5.0))
            cone_h = R * 1.45
            cone_w = R * 0.78
            for j in range(total):
                u = j / max(1, total - 1)
                # Ovoid profile wider near the bottom
                rad = cone_w * math.sin(math.pi * (u ** 0.72)) * (0.95 + 0.12 * math.sin(j * 2.1))
                theta = j * golden
                p_radial = (
                    bu[0] * math.cos(theta) + bv[0] * math.sin(theta),
                    bu[1] * math.cos(theta) + bv[1] * math.sin(theta),
                    bu[2] * math.cos(theta) + bv[2] * math.sin(theta),
                )
                center = add(pos, axis, (u - 0.35) * cone_h)
                pt = add(center, p_radial, rad)
                nrm = norm((
                    p_radial[0] * 0.85 + axis[0] * 0.35,
                    p_radial[1] * 0.85 + axis[1] * 0.35,
                    p_radial[2] * 0.85 + axis[2] * 0.35,
                ))
                frosted = u > 0.70 and (j % 5 == 0)
                if frosted:
                    P(pt[0], pt[1], pt[2], nrm, PINE_CONE_FROST, 0.2, False, "+", 0.025)
                else:
                    scale_tone = -0.18 + 0.38 * (j % 3 == 0) + 0.18 * u
                    ch = "#" if (j % 2 == 0) else ")"
                    P(pt[0], pt[1], pt[2], nrm, PINE_CONE, scale_tone, False, ch, 0.02)
            continue

        if kind == BERRY:
            # Glossy red holly berry cluster (5 berries) + 2 tiny spiked holly leaves underneath
            bu, bv = basis(axis)
            offsets = (
                (0.0, 0.0, 0.03),
                (0.048, 0.015, 0.012),
                (-0.044, 0.022, 0.014),
                (0.018, -0.046, 0.008),
                (-0.026, -0.038, 0.016),
            )
            for ox, oy, oz in offsets:
                bp = add(add(add(pos, bu, ox), bv, oy), axis, oz)
                for _ in range(n1(9)):
                    vv = norm((rnd.gauss(0, 1), rnd.gauss(0, 1), rnd.gauss(0, 1)))
                    qq = add(bp, vv, 0.024)
                    P(qq[0], qq[1], qq[2], vv, HOLLY_BERRY, 0.18, False, "@" if vv[2] > 0.2 else "o", 0.03)
            # Paired holly leaves radiating behind the berries
            for sgn in (-1.0, 1.0):
                la = 0.7 * sgn + rnd.uniform(-0.2, 0.2)
                e = norm((
                    bu[0] * math.cos(la) + bv[0] * math.sin(la),
                    bu[1] * math.cos(la) + bv[1] * math.sin(la),
                    bu[2] * math.cos(la) + bv[2] * math.sin(la),
                ))
                f = norm(cross(e, axis))
                nrm = norm(cross(e, f))
                base_leaf = add(pos, e, 0.05)
                for ti in range(n1(10)):
                    tt = ti / max(1, n1(10) - 1)
                    # Spiky holly silhouette modulation
                    wid = 0.055 * math.sin(math.pi * tt) * (0.78 + 0.36 * abs(math.sin(3.5 * math.pi * tt)))
                    for wi in (-1.0, -0.45, 0.0, 0.45, 1.0):
                        qp = (
                            base_leaf[0] + e[0] * tt * 0.17 + f[0] * wi * wid,
                            base_leaf[1] + e[1] * tt * 0.17 + f[1] * wi * wid,
                            base_leaf[2] + e[2] * tt * 0.17 + f[2] * wi * wid,
                        )
                        midrib = 0.22 if wi == 0.0 else 0.0
                        P(qp[0], qp[1], qp[2], nrm, HOLLY_LEAF, midrib - 0.12 + 0.12 * tt, True, None, 0.0)
            continue

        flowers.append(Flower(
            kind, pos, axis, pal, R,
            rnd.uniform(0.0, two_pi),
            0.35 + rank * 0.08 + rnd.uniform(0.0, 0.10),
            ipal=ipal,
            cpal=cpal,
        ))

    # --- Evergreen fir / pine boughs framing the bouquet collar (kept above wrap seam) ---
    for i in range(14):
        az = (i + rnd.uniform(-0.18, 0.18)) / 14.0 * two_pi
        c, s = math.cos(az), math.sin(az)
        base = (0.31 * c, 0.29, 0.31 * s)
        d = norm((c, rnd.uniform(0.24, 0.64), s))
        side = (-s, 0.0, c)
        Lb = rnd.uniform(0.34, 0.48)
        droop = rnd.uniform(0.08, 0.17)
        pal_branch = EVERGREEN_FROST if (i % 3 == 0) else EVERGREEN
        ns = n1(16)
        for j in range(ns):
            u = j / max(1, ns - 1)
            px = base[0] + d[0] * Lb * u
            py = base[1] + d[1] * Lb * u - droop * u * u
            pz = base[2] + d[2] * Lb * u
            P(px, py, pz, (c, 0.25, s), pal_branch, -0.18)
            if u > 0.14:
                nlen = 0.085 * (1.0 - 0.45 * u)
                for sgn in (-1.0, 1.0):
                    for frac in (0.45, 0.90):
                        nx_ = px + (side[0] * sgn * 0.85 + d[0] * 0.45) * nlen * frac
                        ny_ = py + (0.03 * frac)
                        nz_ = pz + (side[2] * sgn * 0.85 + d[2] * 0.45) * nlen * frac
                        frosted = pal_branch is EVERGREEN_FROST and frac > 0.8 and (j % 2 == 0)
                        P(
                            nx_, ny_, nz_,
                            norm((c * 0.6 + side[0] * sgn * 0.3, 0.55, s * 0.6 + side[2] * sgn * 0.3)),
                            PINE_CONE_FROST if frosted else pal_branch,
                            0.12 if frosted else (-0.12 + 0.16 * frac),
                            True,
                            None,
                            0.0,
                        )

    # --- Silvery winter eucalyptus sprigs rising above the crown ---
    def euc_leaf(q, e, f, ln, wd, tone):
        n = norm(cross(e, f))
        for a, b in LEAF_OFFS:
            P(
                q[0] + e[0] * a * ln + f[0] * b * wd,
                q[1] + e[1] * a * ln + f[1] * b * wd,
                q[2] + e[2] * a * ln + f[2] * b * wd,
                n, EUCALYPTUS, tone - 0.08 + 0.12 * a - 0.05 * abs(b),
            )

    for i in range(8):
        az = (i + rnd.uniform(0.1, 0.7)) / 8.0 * two_pi
        c, s = math.cos(az), math.sin(az)
        d = norm((c, rnd.uniform(0.32, 0.72), s))
        side = (-s, 0.0, c)
        base = (0.29 * c, 0.27, 0.29 * s)
        Ls, droop = rnd.uniform(0.45, 0.60), rnd.uniform(0.08, 0.18)

        def sp(u, base=base, d=d, Ls=Ls, droop=droop):
            return (
                base[0] + d[0] * Ls * u,
                base[1] + d[1] * Ls * u - droop * u * u,
                base[2] + d[2] * Ls * u,
            )

        nst = n1(12)
        for j in range(nst):
            p = sp(j / max(1, nst - 1))
            P(p[0], p[1], p[2], (c, 0.3, s), EUCALYPTUS, -0.2)
        for k in range(5):
            u = 0.32 + 0.14 * k
            p, p2 = sp(u), sp(min(1.0, u + 0.05))
            tang = norm((p2[0] - p[0], p2[1] - p[1], p2[2] - p[2]))
            for sgn in (-1, 1):
                e = norm((tang[0] + side[0] * sgn * 0.88, tang[1], tang[2] + side[2] * sgn * 0.88))
                f = norm(cross(e, (0.0, 1.0, 0.0)))
                if f == (0.0, 0.0, 0.0):
                    f = basis(e)[0]
                euc_leaf(add(p, e, 0.03), e, f, 0.060 - 0.010 * k / 4.0, 0.033, rnd.uniform(-0.08, 0.08))

    # --- Cinnamon sticks peeking out subtly for warm holiday texture ---
    for i in range(3):
        az = 0.4 + i * (two_pi / 3.0) + rnd.uniform(-0.25, 0.25)
        el = math.radians(rnd.uniform(52, 68))
        d = (math.cos(el) * math.cos(az), math.sin(el), math.cos(el) * math.sin(az))
        bu, bv = basis(d)
        r_start, r_end = 0.56, 0.90
        for j in range(n1(18)):
            rr = r_start + (r_end - r_start) * j / max(1, n1(18) - 1)
            cp = add(CEN, d, rr)
            for k in range(3):
                ang_k = k / 3.0 * two_pi
                q = add(add(cp, bu, 0.016 * math.cos(ang_k)), bv, 0.016 * math.sin(ang_k))
                nrm = norm((
                    bu[0] * math.cos(ang_k) + bv[0] * math.sin(ang_k),
                    bu[1] * math.cos(ang_k) + bv[1] * math.sin(ang_k),
                    bu[2] * math.cos(ang_k) + bv[2] * math.sin(ang_k),
                ))
                P(q[0], q[1], q[2], nrm, CINNAMON, 0.14 if k == 0 else -0.05, True, None, 0.01)

    # --- Ivory-cream pleated florist wrap with forest-emerald panel & gold-foil trim ---
    rings = n1(60)
    for i in range(rings):
        t = i / max(1, rings - 1)
        r = R0 + (R1 - R0) * t
        cnt = max(14, int(195 * r * K))
        for j in range(cnt):
            ph = (j + rnd.random() * 0.8) / cnt * two_pi
            c, s = math.cos(ph), math.sin(ph)
            cuff = t > 0.90
            pleat = 0.052 * (0.3 + 0.7 * t) * math.sin(7.0 * ph + 1.3 * t)
            rr = r * (1.0 + pleat)
            if cuff:
                rr *= 1.0 + 0.085 * (t - 0.90) / 0.10
            y = Y0 + (Y1 - Y0) * t + 0.044 * (abs(math.sin(5.0 * ph + 0.3)) - 0.55) * (t ** 4)
            d_seam = (ph - (0.65 + 2.0 * t) + math.pi) % two_pi - math.pi
            tone = 0.26 + 0.19 * math.cos(7.0 * ph + 1.3 * t) - 0.13 * (1.0 - t)
            if cuff:
                pal = WRAP_CUFF
                tone += 0.12
            elif abs(abs(d_seam) - 0.62) < 0.055:
                pal = WRAP_GOLD_BAND
                tone += 0.22
            elif abs(d_seam) < 0.62:
                pal = WRAP_FOREST
                tone += 0.06
            else:
                pal = WRAP_CREAM
                tone += 0.04
            P(rr * c, y, rr * s, norm((c, -KC, s)), pal, tone)

    # Printed crimson hearts & gold stars around the paper wrap
    for k in range(7):
        t = 0.15 + 0.105 * k
        r = R0 + (R1 - R0) * t
        cnt = max(6, int(r * 19 * K))
        for j in range(cnt):
            ph = (j + 0.5 * (k % 2)) / cnt * two_pi
            d_seam = (ph - (0.65 + 2.0 * t) + math.pi) % two_pi - math.pi
            if abs(abs(d_seam) - 0.62) < 0.14:
                continue
            c, s = math.cos(ph), math.sin(ph)
            rr = r * (1.0 + 0.052 * (0.3 + 0.7 * t) * math.sin(7.0 * ph + 1.3 * t)) * 1.016
            on_forest = abs(d_seam) < 0.62
            is_heart = (j + k) % 2 == 0 and not on_forest
            glyph = HEART_CHAR if is_heart else ("*" if k % 2 == 0 else "+")
            pal = PRINT_HEART if is_heart else PRINT_GOLD
            P(rr * c, Y0 + (Y1 - Y0) * t, rr * s, norm((c, -KC, s)), pal, 0.36, False, glyph, 0.035)

    # --- Frosted ivory + wine tissue collar ---
    def collar(ya, yb, ra, rb, nrings, k_cnt, pal, crink, rim_amp, phase):
        nr = n1(nrings)
        slope = (rb - ra) / (yb - ya)
        for i in range(nr):
            t = i / max(1, nr - 1)
            r = ra + (rb - ra) * (t ** 0.8)
            cnt = max(10, int(k_cnt * r * K))
            for j in range(cnt):
                ph = (j + rnd.random()) / cnt * two_pi
                c, s = math.cos(ph), math.sin(ph)
                rr = r * (1.0 + crink * t * (math.sin(9.0 * ph + 3.0 * t + phase) + 0.5 * math.sin(23.0 * ph + phase)))
                y = ya + (yb - ya) * t + rim_amp * (t ** 3) * (abs(math.sin(6.5 * ph + phase)) - 0.5)
                tone = 0.20 + 0.20 * math.cos(9.0 * ph + 3.0 * t + phase) + 0.08 * math.sin(23.0 * ph) - 0.10 * (1.0 - t)
                P(rr * c, y, rr * s, norm((c, -slope * 0.8, s)), pal, tone)

    collar(0.22, 0.44, 0.35, 0.67, 18, 122, TISSUE_IVORY, 0.07, 0.07, 0.4)
    collar(0.22, 0.55, 0.33, 0.52, 14, 102, TISSUE_WINE, 0.06, 0.06, 2.0)

    # --- Ruby-crimson velvet satin ribbon band & sculpted double-loop bow with gold trim ---
    br = cone_r(BY) + 0.015
    nb = n1(120)
    for j in range(nb):
        ph = j / nb * two_pi
        c, s = math.cos(ph), math.sin(ph)
        for dy in (-0.020, -0.007, 0.007, 0.020):
            rr = br + KC * dy
            P(
                rr * c, BY + dy, rr * s,
                (c, -0.1, s),
                RIBBON_GOLD if abs(dy) > 0.015 else RIBBON_RED,
                0.30 + 0.12 * math.sin(3.0 * ph) + (0.14 if dy == 0.007 else 0.0),
                True, None, 0.022,
            )

    k0y = BY
    k0z = cone_r(BY) + 0.036
    e1 = (1.0, 0.0, 0.0)
    e2 = norm((0.0, 1.0, KC))
    nB = norm((0.0, -KC, 1.0))

    def bow(xx, yy, h):
        return (
            xx * e1[0] + yy * e2[0] + nB[0] * h,
            k0y + xx * e1[1] + yy * e2[1] + nB[1] * h,
            k0z + xx * e1[2] + yy * e2[2] + nB[2] * h,
        )

    L_bow, W_bow = 0.23, 0.086
    nu, nv = n1(26), n1(10)
    for side in (-1, 1):
        for alpha, depth_off, pal_loop, scale_loop in (
            (0.42, 0.016, RIBBON_RED, 1.0),
            (0.02, 0.008, RIBBON_GOLD, 0.76),
        ):
            dx2, dy2 = side * math.cos(alpha), math.sin(alpha)
            px, py = -dy2, dx2
            for iu in range(nu):
                u = 0.06 + 0.94 * iu / max(1, nu - 1)
                wv = W_bow * scale_loop * max(0.0, math.sin(math.pi * (u ** 0.8))) ** 0.8 * min(1.0, 0.35 + u * 1.2)
                for iv in range(nv):
                    v = iv / max(1, nv - 1) * 2.0 - 1.0
                    xx = dx2 * L_bow * scale_loop * u + px * wv * v
                    yy = dy2 * L_bow * scale_loop * u + py * wv * v
                    tone = 0.30 - 0.30 * (1.0 - abs(v)) * math.sin(math.pi * u) + (0.14 if abs(v) > 0.8 else 0.0)
                    p = bow(xx, yy, depth_off)
                    P(p[0], p[1], p[2], nB, pal_loop, tone, True, None, 0.026)

    for i in range(6):
        for j in range(6):
            p = bow((i / 5.0 * 2.0 - 1.0) * 0.036, (j / 5.0 * 2.0 - 1.0) * 0.030, 0.026)
            P(p[0], p[1], p[2], nB, RIBBON_GOLD, 0.44 - 0.08 * j / 5.0, True, None, 0.036)

    # --- Exposed stems & twine tie beneath the cone ---
    for i in range(11):
        a = i / 11.0 * two_pi + rnd.uniform(-0.18, 0.18)
        ca_, sa_ = math.cos(a), math.sin(a)
        spread = rnd.uniform(0.025, 0.072)
        ey = -0.58 - rnd.uniform(0.0, 0.015)
        ns = n1(30)
        for j in range(ns):
            t = j / max(1, ns - 1)
            rad = 0.024 + (spread - 0.024) * t
            P(rad * ca_, (Y0 + 0.04) + (ey - Y0 - 0.04) * t, rad * sa_, (ca_, 0.0, sa_), EVERGREEN, 0.06)
        P(spread * ca_, ey, spread * sa_, (ca_, -1.0, sa_), CUT_END, 0.28, True, "o", 0.015)
    for yy in (-0.45, -0.468):
        for j in range(28):
            ph = j / 28.0 * two_pi
            P(0.068 * math.cos(ph), yy, 0.068 * math.sin(ph), (math.cos(ph), 0.0, math.sin(ph)), TWINE, 0.30, True, None, 0.025)

    # --- Warm twinkling fairy lights nestled deeper in evergreen gaps (won't scatter over rose faces) ---
    lights = []
    golden = math.pi * (3.0 - math.sqrt(5.0))
    num_lights = 24
    for i in range(num_lights):
        s = 0.16 + 0.68 * (i + 0.5) / num_lights
        c = math.sqrt(max(0.0, 1.0 - s * s))
        az = i * golden * 2.0 + rnd.uniform(-0.15, 0.15)
        rr = rnd.uniform(0.67, 0.75)
        lights.append((
            rr * c * math.cos(az),
            CEN[1] + rr * s,
            rr * c * math.sin(az),
            rnd.uniform(0.0, two_pi),
            rnd.uniform(1.6, 3.2),
        ))

    # --- Frosted baby's breath framing the outer rim (never punching holes through petals) ---
    babies = []
    for _ in range(n1(78)):
        a = rnd.random() * two_pi
        el = rnd.uniform(0.10, 1.38)
        rr = rnd.uniform(0.84, 1.04)
        babies.append((
            rr * math.cos(a) * math.cos(el),
            CEN[1] + rr * math.sin(el),
            rr * math.sin(a) * math.cos(el),
            rnd.uniform(0.0, two_pi),
        ))

    sparkles = []
    for _ in range(28):
        a = rnd.random() * two_pi
        rr = rnd.uniform(0.95, 1.18)
        sparkles.append((
            rr * math.cos(a),
            rnd.uniform(-0.28, 1.04),
            rr * math.sin(a),
            rnd.uniform(0.0, two_pi),
            rnd.uniform(1.4, 3.8),
        ))

    flies = []
    for _ in range(9):
        flies.append((
            rnd.uniform(0.95, 1.24),
            rnd.uniform(-0.18, 0.92),
            rnd.uniform(0.35, 0.80) * rnd.choice((-1.0, 1.0)),
            rnd.uniform(0.0, two_pi),
        ))

    stars = [(rnd.random(), rnd.random(), rnd.uniform(0.0, two_pi), rnd.uniform(0.4, 1.5)) for _ in range(44)]

    sc = Scene()
    sc.pts = pts
    sc.flowers = flowers
    sc.lights = lights
    sc.babies = babies
    sc.sparkles = sparkles
    sc.flies = flies
    sc.stars = stars
    sc.K = K
    return sc


def dynamic_points(t, K):
    out = []
    nu, nv = max(8, int(24 * K)), max(3, int(5 * K))
    # Forked swaying crimson ribbon tails (framed outward so the hanging heart tag breathes)
    for side in (-1, 1):
        for i in range(nu):
            u = i / max(1, nu - 1)
            sway = 0.034 * math.sin(t * 1.65 + side * 0.9 + u * 2.0) * u
            xo = side * (0.078 + 0.088 * u) + sway
            y = BY - 0.050 - 0.30 * u
            for j in range(nv):
                v = j / max(1, nv - 1) * 2.0 - 1.0
                if u > 1.0 - 0.14 * (1.0 - abs(v)):
                    continue
                x, z, nn = on_cone(xo + 0.023 * v, y, 0.022)
                out.append((
                    x, y, z, nn[0], nn[1], nn[2],
                    RIBBON_RED,
                    0.30 + 0.18 * math.sin(5.0 * u + side) + 0.08 * (1.0 - abs(v)),
                    True, None, 0.026,
                ))

    # Curling champagne-gold ribbon streamers
    nc = max(14, int(28 * K))
    for k in range(4):
        side = -1 if k % 2 == 0 else 1
        ph0 = k * 1.3
        for i in range(nc):
            u = i / max(1, nc - 1)
            sway = 0.032 * math.sin(t * 1.85 + k) * u
            xo = (
                side * (0.060 + 0.055 * u + 0.014 * k)
                + 0.016 * math.sin(u * math.pi * 7.0 + ph0) * (0.3 + u)
                + sway
            )
            y = BY - 0.054 - (0.22 + 0.03 * k) * u
            x, z, nn = on_cone(xo, y, 0.024 + 0.018 * math.cos(u * math.pi * 7.0 + ph0) * u)
            out.append((
                x, y, z, nn[0], nn[1], nn[2],
                RIBBON_GOLD,
                0.34 + 0.18 * math.cos(u * 20.0 + k),
                True, None, 0.030,
            ))

    # Swinging ivory gift tag with bold crimson heart
    th = 0.15 * math.sin(t * 1.2)
    ax, ay = math.sin(th), -math.cos(th)
    px, py = math.cos(th), math.sin(th)
    p0x, p0y, ls = 0.0, BY - 0.025, 0.10
    tx, ty = p0x + ax * ls, p0y + ay * ls
    for k in range(7):
        u = k / 6.0
        x, z, nn = on_cone(p0x + ax * ls * u, p0y + ay * ls * u, 0.048)
        out.append((x, p0y + ay * ls * u, z, nn[0], nn[1], nn[2], TWINE, 0.10, True, None, 0.034))

    hw, hh = 0.068, 0.078
    gx, gy = max(6, int(8 * K)), max(7, int(9 * K))
    for i in range(gx):
        for j in range(gy):
            qx = (i / (gx - 1) * 2.0 - 1.0) * hw
            qy = j / (gy - 1) * 2.0 * hh
            edge = i in (0, gx - 1) or j in (0, gy - 1)
            x, z, nn = on_cone(tx + px * qx + ax * qy, ty + py * qx + ay * qy, 0.056)
            out.append((
                x, ty + py * qx + ay * qy, z, nn[0], nn[1], nn[2],
                TAG_PAPER, -0.18 if edge else 0.34, True, None, 0.050,
            ))
    x, z, nn = on_cone(tx + ax * hh, ty + ay * hh, 0.056)
    out.append((x, ty + ay * hh, z, nn[0], nn[1], nn[2], PRINT_HEART, 0.58, False, HEART_CHAR, 0.090))
    return out


# ---------------------------------------------------------------------------
# Software rasterizer
# ---------------------------------------------------------------------------

def layout(cols, rows, header_rows, msg_rows):
    view_rows = max(6, rows - header_rows - msg_rows - 2)
    scale = max(1.0, min((view_rows - 2.6) / 1.94, (cols - 2) / 3.65))
    return view_rows, scale


def draw_core(cam, zbuf, chars, colors, view_top, view_bottom, cols):
    ca, sa, ct, st, cx, cy, sxs, scale = cam
    x, y, z = CEN
    xr = x * ca - z * sa
    zr = x * sa + z * ca
    yp = y - PIVOT_Y
    yt = yp * ct - zr * st
    zt = yp * st + zr * ct
    f = CAM_DIST / max(0.25, CAM_DIST - zt)
    fx, fy = cx + xr * f * sxs, cy - yt * f * scale
    rx, ry = CORE_R * f * sxs, CORE_R * f * scale
    ng = len(CORE_GREEN)
    ns = len(CORE_SHADE)
    for row in range(max(view_top, int(fy - ry) - 1), min(view_bottom, int(fy + ry) + 2)):
        dy = (row + 0.5 - fy) / ry
        zrow, crow, clrow = zbuf[row], chars[row], colors[row]
        for col in range(max(0, int(fx - rx) - 1), min(cols, int(fx + rx) + 2)):
            dx = (col + 0.5 - fx) / rx
            q = dx * dx + dy * dy
            if q >= 1.0:
                continue
            nzv = math.sqrt(1.0 - q)
            zz = zt + CORE_R * nzv
            if zz <= zrow[col]:
                continue
            oy, oz = -dy * CORE_R, nzv * CORE_R
            yw = CEN[1] + oy * ct + oz * st
            if yw < 0.25:
                continue
            ox = dx * CORE_R
            zr2 = -oy * st + oz * ct
            xo = ox * ca + zr2 * sa
            zo = -ox * sa + zr2 * ca
            h = (
                (int((xo + 4.0) * 20.0) * 73856093)
                ^ (int((yw + 4.0) * 20.0) * 19349663)
                ^ (int((zo + 4.0) * 20.0) * 83492791)
            ) & 7
            dot = dx * LX - dy * LY + nzv * LZ
            b = 0.28 + 0.36 * max(0.0, dot) + (h - 3.5) * 0.036
            b = 0.0 if b < 0.0 else (0.999 if b > 0.999 else b)
            zrow[col] = zz
            crow[col] = CORE_SHADE[int(b * ns)]
            clrow[col] = CORE_GREEN[int(b * ng)]


def draw_points(plist, cam, zbuf, chars, colors, view_top, view_bottom, cols):
    ca, sa, ct, st, cx, cy, sxs, scale = cam
    cam_dist, piv = CAM_DIST, PIVOT_Y
    lx, ly, lz = LX, LY, LZ
    shade, ns = SHADE, len(SHADE)
    for x, y, z, nx, ny, nz, pal, tone, two, ov, zb in plist:
        xr = x * ca - z * sa
        zr = x * sa + z * ca
        yp = y - piv
        yt = yp * ct - zr * st
        zt = yp * st + zr * ct
        denom = cam_dist - zt
        if denom < 0.25:
            continue
        f = cam_dist / denom
        col = int(cx + xr * f * sxs)
        row = int(cy - yt * f * scale)
        if row < view_top or row >= view_bottom or col < 0 or col >= cols:
            continue
        zz = zt + zb
        zrow = zbuf[row]
        if zz <= zrow[col]:
            continue
        nxr = nx * ca - nz * sa
        nzr = nx * sa + nz * ca
        nyt = ny * ct - nzr * st
        nzt = ny * st + nzr * ct
        dot = nxr * lx + nyt * ly + nzt * lz
        if two and dot < 0.0:
            dot = -dot * 0.55
        b = AMBIENT + 0.70 * (dot if dot > 0.0 else 0.0) + tone
        b = 0.0 if b < 0.0 else (0.999 if b > 0.999 else b)
        zrow[col] = zz
        chars[row][col] = ov or shade[int(b * ns)]
        colors[row][col] = pal[int(b * len(pal))]


def raster_flower(fl, g, t, cam, zbuf, chars, colors, view_top, view_bottom, cols):
    ca, sa, ct, st, cx, cy, sxs, scale = cam
    x, y, z = fl.pos
    xr = x * ca - z * sa
    zr = x * sa + z * ca
    yp = y - PIVOT_Y
    yt = yp * ct - zr * st
    zt = yp * st + zr * ct
    f = CAM_DIST / max(0.25, CAM_DIST - zt)
    fx, fy = cx + xr * f * sxs, cy - yt * f * scale
    R = fl.R * g * (1.0 + 0.025 * math.sin(t * 1.5 + fl.seed))
    dim = -0.34 * (1.0 - min(1.0, max(0.0, (zt + 0.6) / 1.2)))
    pal = fl.pal
    npal = len(pal)
    Rx, Ry = R * f * sxs, R * f * scale
    PS, NP = PETAL_SHADE, len(PETAL_SHADE)

    if fl.kind == TULIP:
        rx, ry = Rx * 0.92, Ry * 1.48
        if ry < 0.5:
            return
        for row in range(max(view_top, int(fy - ry) - 1), min(view_bottom, int(fy + ry) + 2)):
            dy = (row + 0.5 - fy) / ry
            v = (1.0 - dy) * 0.5
            if v < 0.0 or v > 1.0:
                continue
            hw = 0.68 * math.sin(math.pi * 0.5 * min(1.0, v * 1.45 + 0.06))
            if hw <= 0.0:
                continue
            zrow, crow, clrow = zbuf[row], chars[row], colors[row]
            for col in range(max(0, int(fx - rx) - 1), min(cols, int(fx + rx) + 2)):
                dx = (col + 0.5 - fx) / rx
                if abs(dx) > hw:
                    continue
                xn = dx / hw
                # Sharp 3-petal tulip silhouette crown
                if v > 0.68 + 0.32 * math.cos(1.5 * math.pi * xn) ** 2:
                    continue
                if zt + 0.03 <= zrow[col]:
                    continue
                seam = -0.38 if abs(abs(xn) - 0.33) < 0.11 and v > 0.22 else 0.0
                rim = -0.30 if abs(xn) > 0.86 or v < 0.06 else 0.0
                cup_glow = 0.20 * math.cos(xn * math.pi * 0.5)
                b = min(0.999, max(0.0, 0.50 + cup_glow - 0.18 * xn + 0.14 * v + seam + rim + dim))
                zrow[col] = zt + 0.03
                crow[col] = PS[int(b * NP)]
                clrow[col] = pal[int(b * npal)]
        return

    uxr, uyt, uzt = _rot(fl.u, ca, sa, ct, st)
    vxr, vyt, vzt = _rot(fl.v, ca, sa, ct, st)
    axr, ayt, azt = _rot(fl.axis, ca, sa, ct, st)
    m11, m12, m21, m22 = uxr * Rx, vxr * Rx, -uyt * Ry, -vyt * Ry
    big = max(abs(m11), abs(m12), abs(m21), abs(m22))
    if big < 0.55:
        c0, r0 = int(fx), int(fy)
        if view_top <= r0 < view_bottom and 0 <= c0 < cols and zt > zbuf[r0][c0] and big > 0.05:
            zbuf[r0][c0] = zt
            chars[r0][c0] = "o"
            colors[r0][c0] = EVERGREEN[-1]
        return
    det = m11 * m22 - m12 * m21
    thr = 0.55 * big
    if abs(det) < thr:
        det = thr if det >= 0.0 else -thr
    inv = 1.0 / det
    ex, ey = math.hypot(m11, m12), math.hypot(m21, m22)

    back = azt < -0.08
    bl = 0.20 * (axr * LX + ayt * LY + azt * LZ)
    kz = R * fl.cup * azt
    off = (fl.seed + t * 0.22 + (1.0 - min(g, 1.0)) * 2.4) * INV_2PI
    kind, cr, base, slope = fl.kind, fl.cr, fl.base, fl.slope
    reach, inner, tone = fl.reach, fl.inner, fl.tone
    ipal, cpal = fl.ipal, fl.cpal
    nip = len(ipal) if ipal else 1
    ncp = len(cpal) if cpal else 1

    for row in range(max(view_top, int(fy - ey) - 1), min(view_bottom, int(fy + ey) + 2)):
        sy = row + 0.5 - fy
        zrow, crow, clrow = zbuf[row], chars[row], colors[row]
        shy = -0.26 * sy / ey
        for col in range(max(0, int(fx - ex) - 1), min(cols, int(fx + ex) + 2)):
            sx = col + 0.5 - fx
            a = (m22 * sx - m12 * sy) * inv
            b2 = (m11 * sy - m21 * sx) * inv
            s2 = a * a + b2 * b2
            if s2 > 1.0:
                continue
            zc = zt + R * (a * uzt + b2 * vzt) + kz * (1.0 - s2)
            if zc <= zrow[col]:
                continue
            s = math.sqrt(s2)
            u01 = math.atan2(b2, a) * INV_2PI + off
            ti = int((u01 % 1.0) * NTAB)
            if ti >= NTAB:
                ti = NTAB - 1
            rch = reach[ti]
            if s > rch:
                continue
            sh = shy - 0.20 * sx / ex
            if back:
                if s < 0.42:
                    b = min(0.999, max(0.0, 0.24 + sh + dim * 0.5))
                    ch, color = ":", EVERGREEN[int(b * len(EVERGREEN))]
                else:
                    b = min(0.999, max(0.0, 0.26 + sh + dim - (0.24 if s > rch - 0.09 else 0.0)))
                    ch, color = PS[int(b * NP)], pal[int(b * npal)]
            elif kind == ROSE:
                # 3 sculpted concentric petal whorls with deep velvety shadow grooves
                sw = (s * 2.15 - u01 * 1.15) % 1.0
                b = base + sh + bl + dim
                if sw < 0.26:
                    b -= 0.46  # deep shadow crease separating curled petals
                elif sw > 0.72:
                    b += 0.22  # crisp bright curled petal lip
                if s < 0.18:
                    b -= 0.32  # tight deep inner bud heart
                elif s > rch - 0.09:
                    b -= 0.34  # crisp dark outer boundary collar
                b = min(0.999, max(0.0, b))
                ch, color = PS[int(b * NP)], pal[int(b * npal)]
            elif s < cr:
                if kind == POINSETTIA:
                    b = min(0.999, max(0.0, 0.58 + 0.9 * sh + 0.5 * bl + dim + 0.26 * (((int(s * 18) + ti) & 1))))
                    ch = "@" if s < cr * 0.50 else ("*" if (ti % 2 == 0) else "o")
                    color = cpal[int(b * ncp)]
                else:
                    b = min(0.999, max(0.0, 0.62 + 1.0 * sh + dim))
                    ch = "@" if s < cr * 0.50 else "*"
                    color = cpal[int(b * ncp)]
            elif kind == POINSETTIA and ipal and s < inner[ti]:
                # Layered bright scarlet inner bract star with drop-shadow underlap
                in_edge = -0.34 if s > inner[ti] - 0.07 else 0.0
                b = min(0.999, max(0.0, base + 0.18 + sh + bl + dim + in_edge))
                ch, color = PS[int(b * NP)], ipal[int(b * nip)]
            else:
                b = base + sh + tone[ti] + bl + dim + slope * (s - 0.5)
                if s > rch - 0.09:
                    b -= 0.32
                b = min(0.999, max(0.0, b))
                ch, color = PS[int(b * NP)], pal[int(b * npal)]
            zrow[col] = zc
            crow[col] = ch
            clrow[col] = color


def _title_color(idx, total, t):
    # High-contrast ivory white base with a smooth passing champagne-gold & rose shimmer
    pos = (idx / max(1, total - 1))
    wave = (t * 0.36) % 1.8 - 0.4
    d = abs(pos - wave)
    if d < 0.16:
        k = 1.0 - d / 0.16
        return lerp_rgb(TITLE_WHITE, TITLE_GOLD, k * k)
    wave2 = ((t * 0.22) + 0.9) % 1.8 - 0.4
    d2 = abs(pos - wave2)
    if d2 < 0.14:
        k = 1.0 - d2 / 0.14
        return lerp_rgb(TITLE_WHITE, TITLE_ROSE, k * k * 0.65)
    return TITLE_WHITE


def _msg_color(idx, t):
    ph = math.sin(t * 2.2 - idx * 0.22)
    if ph > 0.45:
        return lerp_rgb(MSG_IVORY, MSG_GOLD, (ph - 0.45) / 0.55)
    if ph < -0.55:
        return lerp_rgb(MSG_IVORY, MSG_BLUSH, (-ph - 0.55) / 0.45 * 0.6)
    return MSG_IVORY


def render(scene, t, ang, cols, rows, header_rows, view_rows, scale,
           snow_far, snow_mid, snow_near, hearts, msg, hint, encode_color,
           plain=False, state="open", open_t=99.0, gift_parts=None, confetti=None):
    chars = [[" "] * cols for _ in range(rows)]
    colors = [[None] * cols for _ in range(rows)]
    zbuf = [[-1e9] * cols for _ in range(rows)]

    view_top = header_rows
    view_bottom = header_rows + view_rows

    tilt = TILT + 0.03 * math.sin(t * 0.48)
    ca, sa = math.cos(ang), math.sin(ang)
    ct, st = math.cos(tilt), math.sin(tilt)
    sxs = scale * 2.0
    cx = cols * 0.5
    cy = view_top + 2.0 + (TOP_Y - PIVOT_Y) * scale
    cam = (ca, sa, ct, st, cx, cy, sxs, scale)

    def plot(col, row, z, ch, rgb):
        if view_top <= row < view_bottom and 0 <= col < cols and z > zbuf[row][col]:
            zbuf[row][col] = z
            chars[row][col] = ch
            colors[row][col] = rgb

    def project(x, y, z):
        xr = x * ca - z * sa
        zr = x * sa + z * ca
        yp = y - PIVOT_Y
        yt = yp * ct - zr * st
        zt = yp * st + zr * ct
        denom = max(0.25, CAM_DIST - zt)
        f = CAM_DIST / denom
        return int(cx + xr * f * sxs), int(cy - yt * f * scale), zt

    # 1. Dim sparse background stars (stay subtle so falling snow stands out)
    for sx_, sy_, ph, spd in scene.stars:
        tw = math.sin(t * spd + ph)
        col = int(sx_ * cols)
        row = view_top + int(sy_ * view_rows)
        if tw > 0.90:
            plot(col, row, -95.0, "+", STAR_RGB[3])
        elif tw > 0.45:
            plot(col, row, -95.0, STAR_SMALL, STAR_RGB[1])
        elif tw > 0.05:
            plot(col, row, -95.0, STAR_SMALL, STAR_RGB[0])

    # 2. Far falling snow layer
    for x, y, _, _, phase, amp, gidx, cidx in snow_far:
        col = int((x + amp * math.sin(t * 0.9 + phase)) * cols) % cols
        row = view_top + int(y * view_rows)
        plot(col, row, -70.0, SNOW_FAR[gidx], SNOW_FAR_RGB[cidx])

    # 3. Soft drifting crimson hearts
    for x, y, _, phase, cidx in hearts:
        col = int((x + 0.014 * math.sin(t * 1.15 + phase)) * cols) % cols
        row = view_top + int(y * view_rows)
        plot(col, row, -55.0, HEART_CHAR, HEART_FLOAT[cidx])

    # 4. Mid falling snow layer behind center object
    for x, y, _, _, phase, amp, gidx, cidx in snow_mid:
        col = int((x + amp * math.sin(t * 1.2 + phase)) * cols) % cols
        row = view_top + int(y * view_rows)
        plot(col, row, -40.0, SNOW_MID[gidx], SNOW_MID_RGB[cidx])

    # 5. Centerpiece: wrapped gift -> pop unwrap -> blooming Christmas bouquet
    if state == "gift" and gift_parts is not None:
        gift_body, gift_lid = gift_parts
        pulse = abs(math.sin(t * 1.45)) ** 6
        bob = 0.03 * math.sin(t * 1.8) + 0.025 * pulse
        wob = 0.065 * math.sin(t * 6.5) * pulse
        sx_m = 1.0 + 0.035 * pulse
        sy_m = 1.0 - 0.025 * pulse
        draw_transformed_points(
            gift_body, cam, zbuf, chars, colors, view_top, view_bottom, cols,
            dy=-0.10 + bob, scale_xyz=1.18, local_rot_z=wob, pivot_y_local=-0.06,
            sx_mul=sx_m, sy_mul=sy_m,
        )
        draw_transformed_points(
            gift_lid, cam, zbuf, chars, colors, view_top, view_bottom, cols,
            dy=-0.10 + bob, scale_xyz=1.18, local_rot_z=wob, pivot_y_local=-0.06,
            sx_mul=sx_m, sy_mul=sy_m,
        )
        for i in range(10):
            a = t * 0.9 + i * (2.0 * math.pi / 10.0)
            rr = 0.72 + 0.06 * math.sin(t * 2.0 + i)
            yy = 0.08 + 0.30 * math.sin(t * 1.1 + i * 1.7)
            col, row, zt = project(rr * math.cos(a), yy, rr * math.sin(a))
            tw = math.sin(t * 2.8 + i)
            if tw > 0.35:
                plot(col, row, zt + 0.08, "*" if tw > 0.78 else "+", FAIRY_WARM[3] if tw > 0.78 else FAIRY_SOFT[2])
    else:
        if state == "opening" and gift_parts is not None:
            gift_body, gift_lid = gift_parts
            if open_t < 0.28:
                u = open_t / 0.28
                wob = 0.14 * math.sin(u * math.pi * 4.0)
                sy_m = 1.0 - 0.12 * math.sin(u * math.pi)
                sx_m = 1.0 + 0.09 * math.sin(u * math.pi)
                draw_transformed_points(
                    gift_body, cam, zbuf, chars, colors, view_top, view_bottom, cols,
                    dy=-0.10, scale_xyz=1.18, local_rot_z=wob, pivot_y_local=-0.06,
                    sx_mul=sx_m, sy_mul=sy_m,
                )
                draw_transformed_points(
                    gift_lid, cam, zbuf, chars, colors, view_top, view_bottom, cols,
                    dy=-0.10, scale_xyz=1.18, local_rot_z=wob, pivot_y_local=-0.06,
                    sx_mul=sx_m, sy_mul=sy_m,
                )
            else:
                p = max(0.0, min(1.0, (open_t - 0.28) / 0.85))
                draw_transformed_points(
                    gift_lid, cam, zbuf, chars, colors, view_top, view_bottom, cols,
                    dy=-0.10 + 1.25 * (1.0 - max(0.0, 1.0 - p) ** 2.2),
                    scale_xyz=1.18 * (1.0 - 0.22 * p),
                    local_rot_z=0.45 * p,
                    local_rot_x=-0.55 * p,
                    fade=max(0.0, 1.0 - p * 1.15),
                    pivot_y_local=0.22,
                )
                pb = max(0.0, min(1.0, (open_t - 0.34) / 0.80))
                if pb < 1.0:
                    draw_transformed_points(
                        gift_body, cam, zbuf, chars, colors, view_top, view_bottom, cols,
                        dy=-0.10 - 0.55 * (pb ** 1.6),
                        scale_xyz=1.18 * (1.0 - 0.55 * pb),
                        fade=max(0.0, 1.0 - pb * 1.25),
                        pivot_y_local=-0.06,
                    )

        bloom_clock = open_t - 0.36 if state == "opening" else (t if INTRO else 99.0)
        bouquet_on = state == "open" or open_t >= 0.36
        dy_bq = 0.0
        if bouquet_on:
            rise_p = 1.0 if state == "open" else ease_out_back(min(1.0, max(0.0, (open_t - 0.36) / 0.95)))
            dy_bq = (1.0 - rise_p) * -0.35
            bq_cam = (ca, sa, ct, st, cx, cy - dy_bq * scale, sxs, scale)
            if state == "open" or rise_p > 0.35:
                draw_core(bq_cam, zbuf, chars, colors, view_top, view_bottom, cols)
            for fl in scene.flowers:
                if state == "open":
                    g = ease_out_back((open_t - 0.36 - fl.delay) / 1.0) if (INTRO and open_t < 10.0) else 1.0
                else:
                    g = ease_out_back((bloom_clock - fl.delay * 0.72) / 0.95)
                if g > 0.02:
                    raster_flower(fl, g, t, bq_cam, zbuf, chars, colors, view_top, view_bottom, cols)
            if state == "open" or rise_p > 0.25:
                draw_points(scene.pts, bq_cam, zbuf, chars, colors, view_top, view_bottom, cols)
                draw_points(dynamic_points(t, scene.K), bq_cam, zbuf, chars, colors, view_top, view_bottom, cols)

        show = 1.0 if (state == "open" and not INTRO) else min(1.0, max(0.0, (bloom_clock - 1.2) / 1.5))
        if bouquet_on and show > 0.0:
            for i, (x, y, z, ph, spd) in enumerate(scene.lights):
                if i / len(scene.lights) > show:
                    break
                col, row, zt = project(x, y + dy_bq, z)
                glow = 0.5 + 0.5 * math.sin(t * spd + ph)
                if glow > 0.80:
                    plot(col, row, zt + 0.015, "*", FAIRY_WARM[4])
                    for dc, dr in ((-1, 0), (1, 0)):
                        c2, r2 = col + dc, row + dr
                        if view_top <= r2 < view_bottom and 0 <= c2 < cols and chars[r2][c2] == " ":
                            plot(c2, r2, zt + 0.005, STAR_SMALL, FAIRY_SOFT[1])
                elif glow > 0.50:
                    plot(col, row, zt + 0.012, "o", FAIRY_WARM[2])
                else:
                    plot(col, row, zt + 0.008, STAR_SMALL, FAIRY_WARM[1])

            for i, (x, y, z, phase) in enumerate(scene.babies):
                if i / len(scene.babies) > show:
                    break
                col, row, zt = project(x, y + dy_bq, z)
                star = math.sin(t * 2.0 + phase) > 0.65
                plot(col, row, zt + 0.01, "*" if star else STAR_SMALL, SNOW_NEAR_RGB[2] if star else SNOW_MID_RGB[0])

            for x, y, z, phase, speed in scene.sparkles:
                col, row, zt = project(x, y + dy_bq, z)
                tw = math.sin(t * speed + phase)
                if tw > 0.86:
                    plot(col, row, zt + 0.02, "*", TITLE_WHITE)
                elif tw > 0.45:
                    plot(col, row, zt + 0.015, "+", FAIRY_WARM[3])
                elif tw > 0.05:
                    plot(col, row, zt + 0.01, STAR_SMALL, SNOW_MID_RGB[1])

            for rad, y0, omega, phase in scene.flies:
                for k, (chh, rgb) in enumerate((
                    ("*", FAIRY_WARM[3]),
                    ("+", FAIRY_WARM[2]),
                    (STAR_SMALL, FAIRY_SOFT[1]),
                    (STAR_SMALL, FAIRY_SOFT[0]),
                )):
                    a = phase + t * omega - k * 0.11 * (1.0 if omega > 0 else -1.0)
                    yy = y0 + dy_bq + 0.08 * math.sin(t * 0.9 + phase)
                    col, row, zt = project(rad * math.cos(a), yy, rad * math.sin(a))
                    plot(col, row, zt + 0.10, chh, rgb)

        if confetti:
            for cx_, cy_, cz_, _, _, _, cpal, cch, clife in confetti:
                col, row, zt = project(cx_, cy_, cz_)
                idx_c = min(len(cpal) - 1, max(0, int(min(1.0, clife) * (len(cpal) - 1))))
                plot(col, row, zt + 0.4, cch, cpal[idx_c])

    # 7. Crisp near foreground snowflakes drifting diagonally across the entire view
    for x, y, _, _, phase, amp, gidx, cidx in snow_near:
        col = int((x + amp * math.sin(t * 1.45 + phase)) * cols) % cols
        row = view_top + int(y * view_rows)
        plot(col, row, 12.0, SNOW_NEAR[gidx], SNOW_NEAR_RGB[cidx])

    # 7. Crisp header: "Merry Christmas, My Love" (+ optional "for <name>")
    if TITLE:
        st0 = max(0, (cols - len(TITLE)) // 2)
        for i, ch in enumerate(TITLE):
            if st0 + i < cols and ch != " ":
                chars[0][st0 + i] = ch
                colors[0][st0 + i] = _title_color(i, len(TITLE), t)
    if TO_NAME and header_rows >= 2:
        label = f"for {TO_NAME}"
        st1 = max(0, (cols - len(label)) // 2)
        for i, ch in enumerate(label):
            if st1 + i < cols and ch != " ":
                chars[1][st1 + i] = ch
                colors[1][st1 + i] = lerp_rgb(MSG_GOLD, MSG_BLUSH, 0.4 + 0.4 * math.sin(t * 1.8 - i * 0.25))

    # Fading keyboard hint tucked cleanly on row 0 left when wide enough
    if hint > 0.0 and cols >= 88:
        txt = (
            "click or press enter to open  ·  s snow  ·  q quit"
            if state == "gift"
            else "space pause  +/- spin  r reverse  n next  s snow  g wrap  q quit"
        )
        limit = (cols - len(TITLE)) // 2 - 4 if TITLE else cols - 1
        hcol = HINT_RGB[1] if hint > 0.5 else HINT_RGB[0]
        if len(txt) + 1 < limit:
            for i, ch in enumerate(txt):
                if ch != " ":
                    chars[0][i + 1] = ch
                    colors[0][i + 1] = hcol

    # 8. Typewriter message lines
    lines, lo, hi = msg
    n_total = sum(len(s) for s in lines)
    typing = lo == 0 and hi < n_total and int(t * 3.0) % 2 == 0
    idx = 0
    msg_start_row = view_bottom
    for li, line in enumerate(lines):
        r = msg_start_row + li
        if r >= rows - 1:
            break
        start = max(0, (cols - len(line)) // 2)
        for i, ch in enumerate(line):
            c = start + i
            if c < cols:
                if lo <= idx < hi and ch != " ":
                    chars[r][c] = ch
                    colors[r][c] = _msg_color(idx, t)
                elif idx == hi and typing:
                    chars[r][c] = "_"
                    colors[r][c] = MSG_GOLD
            idx += 1

    # 9. Signature line
    sig = SIGNATURE[:cols]
    sstart = max(0, (cols - len(sig)) // 2)
    pulse_idx = min(len(SIG_RGB) - 1, int((0.5 + 0.5 * math.sin(t * 1.3)) * len(SIG_RGB)))
    scol = SIG_RGB[pulse_idx]
    for i, ch in enumerate(sig):
        if sstart + i < cols and ch != " ":
            chars[rows - 1][sstart + i] = ch
            colors[rows - 1][sstart + i] = scol

    # 10. Serialize frame
    if plain:
        return "\n".join("".join(row) for row in chars)

    out_lines = []
    for r in range(rows):
        rc, rcol = chars[r], colors[r]
        last = None
        parts = []
        for c in range(cols):
            ch = rc[c]
            col_val = rcol[c]
            if ch != " " and col_val is not None and col_val != last:
                last = col_val
                parts.append(encode_color(col_val))
            parts.append(ch)
        out_lines.append("".join(parts))
    return "\033[H" + "\n".join(out_lines) + RESET


# ---------------------------------------------------------------------------
# Particles & message timing
# ---------------------------------------------------------------------------

def update_particles(snow_far, snow_mid, snow_near, hearts, snow_mode, dt, seed_all=False):
    t_far, t_mid, t_near = SNOW_COUNTS[snow_mode]
    if len(snow_far) > t_far:
        del snow_far[t_far:]
    if len(snow_mid) > t_mid:
        del snow_mid[t_mid:]
    if len(snow_near) > t_near:
        del snow_near[t_near:]

    # Each snow flake: [x, y, vx, vy, phase, sway_amp, glyph_idx, color_idx]
    while len(snow_far) < t_far:
        snow_far.append([
            random.random(),
            random.random() if seed_all else random.uniform(-0.02, 0.04),
            random.uniform(0.008, 0.018),
            random.uniform(0.060, 0.105),
            random.uniform(0.0, 6.28),
            random.uniform(0.005, 0.014),
            random.randrange(len(SNOW_FAR)),
            random.randrange(len(SNOW_FAR_RGB)),
        ])
    while len(snow_mid) < t_mid:
        snow_mid.append([
            random.random(),
            random.random() if seed_all else random.uniform(-0.02, 0.04),
            random.uniform(0.014, 0.028),
            random.uniform(0.115, 0.175),
            random.uniform(0.0, 6.28),
            random.uniform(0.010, 0.024),
            random.randrange(len(SNOW_MID)),
            random.randrange(len(SNOW_MID_RGB)),
        ])
    while len(snow_near) < t_near:
        snow_near.append([
            random.random(),
            random.random() if seed_all else random.uniform(-0.02, 0.04),
            random.uniform(0.020, 0.040),
            random.uniform(0.195, 0.285),
            random.uniform(0.0, 6.28),
            random.uniform(0.014, 0.032),
            random.randrange(len(SNOW_NEAR)),
            random.randrange(len(SNOW_NEAR_RGB)),
        ])
    while len(hearts) < NUM_HEARTS:
        hearts.append([
            random.random(),
            random.uniform(0.0, 1.0),
            random.uniform(0.028, 0.062),
            random.uniform(0.0, 6.28),
            random.randrange(len(HEART_FLOAT)),
        ])

    for layer in (snow_far, snow_mid, snow_near):
        for p in layer:
            p[0] = (p[0] + p[2] * dt) % 1.0
            p[1] += p[3] * dt
            if p[1] >= 1.0:
                p[0] = random.random()
                p[1] = 0.0
    for h in hearts:
        h[1] += h[2] * dt
        if h[1] >= 1.0:
            h[0], h[1] = random.random(), 0.0
            h[4] = random.randrange(len(HEART_FLOAT))


def msg_phase(n, tt):
    if n <= 0:
        return 0, 0, tt > 2.0
    type_d = n / TYPE_CPS
    hold = 2.8 + 0.03 * n
    erase_d = 0.85
    if tt < 0.0:
        return 0, 0, False
    if tt < type_d:
        return 0, int(tt * TYPE_CPS), False
    if tt < type_d + hold:
        return 0, n, False
    if tt < type_d + hold + erase_d:
        return int((tt - type_d - hold) / erase_d * n), n, False
    return n, n, tt > type_d + hold + erase_d + 0.45


# ---------------------------------------------------------------------------
# Non-blocking keyboard reader
# ---------------------------------------------------------------------------

class Keys:
    def __init__(self):
        self.mode = None
        self.fd = None
        self.old = None
        self.win_handle = None
        self.win_orig_mode = None
        self._k32 = None
        self._input_rec_cls = None

    def _enter_win_console(self):
        import ctypes
        from ctypes import wintypes

        class COORD(ctypes.Structure):
            _fields_ = [("X", wintypes.SHORT), ("Y", wintypes.SHORT)]

        class KEY_EVENT_RECORD(ctypes.Structure):
            _fields_ = [
                ("bKeyDown", wintypes.BOOL),
                ("wRepeatCount", wintypes.WORD),
                ("wVirtualKeyCode", wintypes.WORD),
                ("wVirtualScanCode", wintypes.WORD),
                ("uChar", wintypes.WCHAR),
                ("dwControlKeyState", wintypes.DWORD),
            ]

        class MOUSE_EVENT_RECORD(ctypes.Structure):
            _fields_ = [
                ("dwMousePosition", COORD),
                ("dwButtonState", wintypes.DWORD),
                ("dwControlKeyState", wintypes.DWORD),
                ("dwEventFlags", wintypes.DWORD),
            ]

        class _EVENT(ctypes.Union):
            _fields_ = [
                ("KeyEvent", KEY_EVENT_RECORD),
                ("MouseEvent", MOUSE_EVENT_RECORD),
                ("_pad", ctypes.c_byte * 16),
            ]

        class INPUT_RECORD(ctypes.Structure):
            _fields_ = [("EventType", wintypes.WORD), ("Event", _EVENT)]

        k32 = ctypes.windll.kernel32
        k32.GetStdHandle.argtypes = [wintypes.DWORD]
        k32.GetStdHandle.restype = wintypes.HANDLE
        k32.GetConsoleMode.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
        k32.GetConsoleMode.restype = wintypes.BOOL
        k32.SetConsoleMode.argtypes = [wintypes.HANDLE, wintypes.DWORD]
        k32.SetConsoleMode.restype = wintypes.BOOL
        k32.GetNumberOfConsoleInputEvents.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
        k32.GetNumberOfConsoleInputEvents.restype = wintypes.BOOL
        k32.ReadConsoleInputW.argtypes = [
            wintypes.HANDLE, ctypes.POINTER(INPUT_RECORD), wintypes.DWORD, ctypes.POINTER(wintypes.DWORD),
        ]
        k32.ReadConsoleInputW.restype = wintypes.BOOL

        STD_INPUT_HANDLE = wintypes.DWORD(-10).value
        h_in = k32.GetStdHandle(STD_INPUT_HANDLE)
        orig = wintypes.DWORD(0)
        if not h_in or not k32.GetConsoleMode(h_in, ctypes.byref(orig)):
            return False

        ENABLE_PROCESSED_INPUT = 0x0001
        ENABLE_WINDOW_INPUT = 0x0008
        ENABLE_MOUSE_INPUT = 0x0010
        ENABLE_QUICK_EDIT_MODE = 0x0040
        ENABLE_EXTENDED_FLAGS = 0x0080
        ENABLE_VIRTUAL_TERMINAL_INPUT = 0x0200

        new_mode = (
            (orig.value & ~(ENABLE_QUICK_EDIT_MODE | ENABLE_VIRTUAL_TERMINAL_INPUT))
            | ENABLE_PROCESSED_INPUT
            | ENABLE_EXTENDED_FLAGS
            | ENABLE_MOUSE_INPUT
            | ENABLE_WINDOW_INPUT
        )
        if not k32.SetConsoleMode(h_in, new_mode):
            return False

        self._k32 = k32
        self._input_rec_cls = INPUT_RECORD
        self.win_handle = h_in
        self.win_orig_mode = orig.value
        self.mode = "win_console"
        return True

    def __enter__(self):
        try:
            if sys.stdin.isatty():
                if os.name == "nt":
                    if not self._enter_win_console():
                        import msvcrt  # noqa: F401
                        self.mode = "nt"
                else:
                    import termios
                    import tty
                    self.fd = sys.stdin.fileno()
                    self.old = termios.tcgetattr(self.fd)
                    tty.setcbreak(self.fd)
                    self.mode = "posix"
        except Exception:
            self.mode = None
        return self

    def __exit__(self, *exc):
        if self.mode == "win_console" and self._k32 is not None:
            try:
                self._k32.SetConsoleMode(self.win_handle, self.win_orig_mode)
            except Exception:
                pass
        elif self.mode == "posix":
            try:
                import termios
                termios.tcsetattr(self.fd, termios.TCSADRAIN, self.old)
            except Exception:
                pass
        return False

    def poll(self):
        out = []
        try:
            if self.mode == "win_console":
                import ctypes
                from ctypes import wintypes

                count = wintypes.DWORD(0)
                if not self._k32.GetNumberOfConsoleInputEvents(self.win_handle, ctypes.byref(count)):
                    return out
                n = min(64, count.value)
                if n <= 0:
                    return out
                buf = (self._input_rec_cls * n)()
                read = wintypes.DWORD(0)
                if not self._k32.ReadConsoleInputW(self.win_handle, buf, n, ctypes.byref(read)):
                    return out
                for i in range(read.value):
                    ev = buf[i]
                    if ev.EventType == 0x0001:  # KEY_EVENT
                        ke = ev.Event.KeyEvent
                        if ke.bKeyDown and ke.uChar and ke.uChar != "\x00":
                            out.append(ke.uChar)
                    elif ev.EventType == 0x0002:  # MOUSE_EVENT
                        me = ev.Event.MouseEvent
                        # Fresh left-button press (ignore moves/releases/wheel)
                        if (me.dwButtonState & 0x0001) and me.dwEventFlags == 0:
                            out.append("CLICK")
            elif self.mode == "nt":
                import msvcrt
                while msvcrt.kbhit():
                    ch = msvcrt.getwch()
                    if ch in ("\x00", "\xe0"):
                        msvcrt.getwch()
                    elif ch == "\x1b":
                        seq = ch
                        while msvcrt.kbhit() and len(seq) < 32:
                            nxt = msvcrt.getwch()
                            seq += nxt
                            if nxt in ("M", "m"):
                                break
                        if seq.startswith("\x1b[<") and seq.endswith("M"):
                            out.append("CLICK")
                    else:
                        out.append(ch)
            elif self.mode == "posix":
                import select
                while select.select([self.fd], [], [], 0)[0]:
                    data = os.read(self.fd, 64)
                    if not data:
                        break
                    text = data.decode("utf-8", "ignore")
                    if "\x1b[<" in text and "M" in text:
                        out.append("CLICK")
                    else:
                        out.extend(text)
        except Exception:
            pass
        return out


# ---------------------------------------------------------------------------
# Snapshot & interactive loop
# ---------------------------------------------------------------------------

def _parse_args(argv):
    parser = argparse.ArgumentParser(add_help=True, description="3D ASCII Christmas bouquet")
    parser.add_argument("--snapshot", type=float, default=None, help="Render one frame at timestamp t (seconds) and exit")
    parser.add_argument("--size", type=str, default="110x38", help="Snapshot COLSxROWS (default 110x38)")
    parser.add_argument("--angle", type=float, default=0.0, help="Snapshot rotation angle in radians")
    parser.add_argument("--plain", action="store_true", help="Strip ANSI color codes in snapshot output")
    parser.add_argument("--stage", choices=("open", "gift", "opening"), default="open", help="Snapshot animation stage")
    parser.add_argument("--open-t", type=float, default=0.65, help="Unwrap progress seconds for --stage opening")
    return parser.parse_args(argv)


def _run_snapshot(args):
    try:
        cols_s, rows_s = args.size.lower().split("x", 1)
        cols, rows = max(24, int(cols_s)), max(14, int(rows_s))
    except ValueError:
        cols, rows = 110, 38

    header_rows = 2 if TO_NAME else 1
    wrapped = [textwrap.wrap(m, width=max(12, cols - 4)) or [""] for m in MESSAGES]
    msg_rows = min(3, max(len(w) for w in wrapped))
    view_rows, scale = layout(cols, rows, header_rows, msg_rows)
    density = round(max(0.95, min(1.6, scale / 20.0)) * 4.0) / 4.0
    scene = build_scene(density)
    gift_parts = build_gift(density)

    snow_far, snow_mid, snow_near, hearts = [], [], [], []
    random.seed(7)
    update_particles(snow_far, snow_mid, snow_near, hearts, INITIAL_SNOW_MODE, 0.0, seed_all=True)

    confetti = []
    if args.stage == "opening" and args.open_t >= 0.28:
        confetti = spawn_confetti()
        step_t = max(0.0, args.open_t - 0.28)
        for _ in range(int(step_t / 0.04)):
            confetti = update_confetti(confetti, 0.04)

    if args.stage == "gift":
        prompt = "Click the present or press Enter to open"
        msg_tuple = ([prompt], 0, len(prompt))
    elif args.stage == "opening":
        msg_tuple = ([""], 0, 0)
    else:
        lines = wrapped[0][:3]
        msg_tuple = (lines, 0, sum(len(s) for s in lines))

    encode_color = make_ansi_encoder(detect_color_mode())
    frame = render(
        scene,
        args.snapshot,
        args.angle,
        cols,
        rows,
        header_rows,
        view_rows,
        scale,
        snow_far,
        snow_mid,
        snow_near,
        hearts,
        msg_tuple,
        0.0,
        encode_color,
        plain=args.plain,
        state=args.stage,
        open_t=args.open_t if args.stage == "opening" else 99.0,
        gift_parts=gift_parts,
        confetti=confetti,
    )
    if not args.plain and frame.startswith("\033[H"):
        frame = frame[3:]
    sys.stdout.write(frame + "\n")
    sys.stdout.flush()


def main(argv=None):
    if os.name == "nt":
        os.system("")
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, OSError):
        pass

    args = _parse_args(argv if argv is not None else sys.argv[1:])
    if args.snapshot is not None:
        _run_snapshot(args)
        return

    color_mode = detect_color_mode()
    encode_color = make_ansi_encoder(color_mode)

    scene, scene_density = None, None
    gift_parts = None
    confetti = []
    confetti_spawned = False
    snow_far, snow_mid, snow_near, hearts = [], [], [], []
    wrap_cache = {}
    ang, spin_mul, spin_on = 0.35, 1.0, True
    snow_idx = SNOW_MODES.index(INITIAL_SNOW_MODE)
    state = "gift" if START_GIFT else "open"
    open_t = 0.0 if START_GIFT else 99.0
    msg_i, msg_t0 = 0, (1.1 if INTRO else 0.3)
    header_rows = 2 if TO_NAME else 1
    previous_size = None

    update_particles(snow_far, snow_mid, snow_near, hearts, SNOW_MODES[snow_idx], 0.0, seed_all=True)

    # Enable POSIX ANSI mouse tracking only on non-Windows terminals; Windows uses native Win32 input
    mouse_seq_on = os.name != "nt"
    if mouse_seq_on:
        sys.stdout.write("\033[?1049h\033[?25l\033[?1000h\033[?1006h\033[2J\033[H")
    else:
        sys.stdout.write("\033[?1049h\033[?25l\033[2J\033[H")
    sys.stdout.flush()
    start = last = time.perf_counter()

    def trigger_open():
        nonlocal state, open_t, confetti, confetti_spawned
        if state == "gift":
            state = "opening"
            open_t = 0.0
            confetti = []
            confetti_spawned = False

    try:
        with Keys() as keys:
            while True:
                frame_start = time.perf_counter()
                dt = min(0.1, max(0.0, frame_start - last))
                last = frame_start
                t = frame_start - start

                for k in keys.poll():
                    if k in ("q", "Q", "\x03"):
                        raise KeyboardInterrupt
                    elif k in ("CLICK", "\r", "\n"):
                        if state == "gift":
                            trigger_open()
                    elif k == " ":
                        if state == "gift":
                            trigger_open()
                        else:
                            spin_on = not spin_on
                    elif k in ("g", "G"):
                        state = "gift"
                        open_t = 0.0
                        confetti = []
                        confetti_spawned = False
                    elif k in ("+", "="):
                        sgn = -1.0 if spin_mul < 0 else 1.0
                        spin_mul = sgn * min(6.0, abs(spin_mul) * 1.25)
                    elif k in ("-", "_"):
                        sgn = -1.0 if spin_mul < 0 else 1.0
                        spin_mul = sgn * max(0.1, abs(spin_mul) / 1.25)
                    elif k in ("r", "R"):
                        spin_mul = -spin_mul
                    elif k in ("n", "N"):
                        msg_i, msg_t0 = (msg_i + 1) % len(MESSAGES), t
                    elif k in ("s", "S"):
                        snow_idx = (snow_idx + 1) % len(SNOW_MODES)

                try:
                    terminal = shutil.get_terminal_size((90, 32))
                    cols = max(24, terminal.columns - 1)
                    rows = max(14, terminal.lines - 1)
                except OSError:
                    cols, rows = 89, 31

                if (cols, rows) != previous_size:
                    sys.stdout.write("\033[2J\033[H")
                    previous_size = (cols, rows)
                    wrap_cache.clear()
                if cols not in wrap_cache:
                    width = max(12, cols - 4)
                    wrap_cache[cols] = [textwrap.wrap(m, width=width) or [""] for m in MESSAGES]
                wrapped = wrap_cache[cols]
                msg_rows = min(3, max(len(w) for w in wrapped))
                view_rows, scale = layout(cols, rows, header_rows, msg_rows)

                density = round(max(0.95, min(1.6, scale / 20.0)) * 4.0) / 4.0
                if scene is None or density != scene_density:
                    scene, scene_density = build_scene(density), density
                    gift_parts = build_gift(density)

                if spin_on:
                    rate = SPIN_SPEED * (0.72 if state == "gift" else 1.0)
                    ang += rate * spin_mul * dt
                update_particles(snow_far, snow_mid, snow_near, hearts, SNOW_MODES[snow_idx], dt)

                if state == "opening":
                    open_t += dt
                    if not confetti_spawned and open_t >= 0.28:
                        confetti = spawn_confetti()
                        confetti_spawned = True
                    confetti = update_confetti(confetti, dt)
                    if open_t >= 2.25:
                        state = "open"
                        msg_i, msg_t0 = 0, t
                elif state == "open":
                    open_t += dt
                    if confetti:
                        confetti = update_confetti(confetti, dt)

                if state == "gift":
                    prompt = "Click the present or press Enter to open"
                    msg_tuple = ([prompt[: max(12, cols - 4)]], 0, len(prompt))
                    hint = 1.0
                elif state == "opening":
                    msg_tuple = ([""], 0, 0)
                    hint = 0.0
                else:
                    lines = wrapped[msg_i][:3]
                    n_total = sum(len(s) for s in lines)
                    lo, hi, done = msg_phase(n_total, t - msg_t0)
                    if done:
                        msg_i, msg_t0 = (msg_i + 1) % len(MESSAGES), t
                    msg_tuple = (lines, lo, hi)
                    hint = max(0.0, min(1.0, (12.0 - open_t) / 2.0))

                frame = render(
                    scene, t, ang, cols, rows, header_rows, view_rows, scale,
                    snow_far, snow_mid, snow_near, hearts, msg_tuple, hint, encode_color,
                    state=state, open_t=open_t, gift_parts=gift_parts, confetti=confetti,
                )
                sys.stdout.write(frame)
                sys.stdout.flush()

                delay = (1.0 / FPS) - (time.perf_counter() - frame_start)
                if delay > 0:
                    time.sleep(delay)

    except KeyboardInterrupt:
        pass
    finally:
        if mouse_seq_on:
            sys.stdout.write(RESET + "\033[?1006l\033[?1000l\033[?25h\033[?1049l")
        else:
            sys.stdout.write(RESET + "\033[?25h\033[?1049l")
        sys.stdout.flush()
        col_end = "\033[38;2;247;207;108m" if color_mode == "truecolor" else "\033[38;5;221m"
        print(f"{col_end}{HEART}{RESET}  {TITLE}")


if __name__ == "__main__":
    main()
