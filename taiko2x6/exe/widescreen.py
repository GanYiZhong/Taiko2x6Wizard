"""16:9 widescreen for Taiko 14, without stretching anything.

Two halves, both reversible:

* `taiko` (the program): the 2D projection in sub_103160 becomes
  ortho(-106.5, 746.5, 480, 0) instead of ortho(0, 640, 480, 0), so every 2D
  layout is drawn 3/4 as wide and centred; the 3D perspective aspect goes from
  4/3 to 16/9. Set the emulator (PCSX2: aspect ratio 16:9) to show the picture
  at 16:9 and nothing looks squeezed.
* the archive's SWG layouts: what used to fill the old 4:3 frame is widened
  so the sides are not black. A full-screen background is enlarged 4/3 about
  its centre (its top and bottom are cropped, nothing is stretched); a flat
  fill (an 8x8 or 16x16 bitmap scaled up) is only widened. The note lane and
  its flash and branch layers are lengthened 1.2x to the right, keeping the
  judgement circle where it is.

SWG layout facts used here (from the stock files):
  0x50 u16 width, u16 height     stage size
  0x54 u32 offset, 0x58 count    4x4 float matrices (64 B each)
  0x64 u32 offset, 0x68 count    bitmaps, 12 B each: u16 index, u16, u16 w, u16 h
  shapes, 40 B each, between the bitmap table and the matrices:
      u32 1, u32 0, u32 end-of-record, u32 matrix, u32 bitmap, 3*u32, f32 w, f32 h
  a shape draws its bitmap through its matrix: x' = sx*x + tx, y' = sy*y + ty
"""
from __future__ import annotations

import struct

# --------------------------------------------------------------------------- #
#  the program
# --------------------------------------------------------------------------- #
LEFT = -106.5            # `lui $t6,0xC2D5`; (853.33 - 640) / 2 is 106.67
RIGHT = 640.0 - LEFT     # 746.5

# sub_103160: ortho(0, 640, 480, 0, -1000, 1000) -> ortho(LEFT, RIGHT, ...)
_CODE = {  # va: (stock word, widescreen word)
    0x00103164: (0x44806000, 0x3C0EC2D5),  # mtc1 $zero,$f12  -> lui  $t6,0xC2D5
    0x00103174: (0x460063C6, 0x448E6000),  # mov.s $f15,$f12  -> mtc1 $t6,$f12
    0x00103188: (0x3C0F003A, 0x44807800),  # lui $t7,0x3A     -> mtc1 $zero,$f15
    0x0010318C: (0x25EF5428, 0x25EF0004),  # addiu $t7,0x5428 -> addiu $t7,$t7,4
    # sub_140590: the full-screen darkening quad, x 0 w 640 -> x LEFT w 853
    0x001405D4: (0x3C0E003A, 0x3C03C2D5),  # lui $t6,0x3A     -> lui  $v1,0xC2D5
    0x001405DC: (0x25CE6840, 0x25CE0004),  # addiu $t6,0x6840 -> addiu $t6,$t6,4
    0x001405EC: (0xAFA00010, 0xAFA30010),  # sw $zero,0x10($sp) -> sw $v1,0x10($sp)
    0x003A683C: (0x44200000, 0x44554000),  # its width 640.0  -> 853.0
    # sub_127A90 / sub_127BD8: a note shows once it is (688 - hit x) / speed
    # away, 688 being 640 plus half a note: past the new right edge instead
    0x003A6268: (0x442C0000, 0x44480000),  # 688.0 -> 800.0
    0x003A6274: (0x442C0000, 0x44480000),  # 688.0 -> 800.0
    # swg::NURenderer's full-screen quads for masked layers (the rainbow scene
    # change). Each fills a struct on the stack: position (+0, always 0), a
    # uv rectangle (+0x10..+0x1C) and a size multiplier (+0x20, +0x24); the
    # quad is uv size x multiplier wide, from the position. Left at 4:3 they
    # covered x 0..640 only, so the mask was never cleared past the old edges.
    # sub_21C5C8, the mask clear (uv 8 wide x 80): position LEFT, x80 -> x106.625
    0x0021C5EC: (0x3C0E003A, 0x3C03C2D5),  # lui $t6,0x3A      -> lui $v1,0xC2D5
    0x0021C5F4: (0x25CE54B8, 0x25CE0004),  # addiu $t6,0x54B8  -> addiu $t6,$t6,4
    0x0021C604: (0x3C0E003A, 0xAFA30000),  # lui $t6,0x3A      -> sw $v1,0($sp)
    0x0021C60C: (0x25CE54BC, 0x25CE0004),  # addiu $t6,0x54BC  -> addiu $t6,$t6,4
    0x003A54B8: (0x42A00000, 0x42D54000),  # 80.0 -> 106.625 (8 x 106.625 = 853)
    # sub_21C6B8 / sub_21C7A8, the screen copied aside and back (uv 0.5..640
    # of the frame): position LEFT, multiplier 1 -> 853/640
    0x0021C6E8: (0x3C0E003A, 0x3C0F003A),  # lui $t6,0x3A      -> lui $t7,0x3A
    0x0021C6EC: (0xAFA00000, 0x3C03C2D5),  # sw $zero,0($sp)   -> lui $v1,0xC2D5
    0x0021C6F0: (0x3C0F003A, 0xAFA30000),  # lui $t7,0x3A      -> sw $v1,0($sp)
    0x0021C6F8: (0x25CE54C4, 0x25EE54C4),  # addiu $t6,$t6,..  -> addiu $t6,$t7,..
    0x0021C708: (0x3C0D003A, 0x3C023FAA),  # lui $t5,0x3A      -> lui $v0,0x3FAA
    0x0021C710: (0x25AD54CC, 0x25ED0004),  # addiu $t5,0x54CC  -> addiu $t5,$t7,4
    0x0021C738: (0xE7B40020, 0x3442999A),  # swc1 $f20,0x20($sp) -> ori $v0,0x999A
    0x0021C740: (0xAFA00028, 0xAFA20020),  # sw $zero,0x28($sp) -> sw $v0,0x20($sp)
    0x0021C744: (0xAFA0002C, 0xFFA00028),  # sw $zero,0x2C($sp) -> sd $zero,0x28($sp)
    0x0021C7CC: (0x3C0E003A, 0x3C0F003A),
    0x0021C7D0: (0xAFA00000, 0x3C03C2D5),
    0x0021C7D4: (0x3C0F003A, 0xAFA30000),
    0x0021C7DC: (0x25CE54D4, 0x25EE54D4),
    0x0021C7EC: (0x3C0D003A, 0x3C023FAA),
    0x0021C7F4: (0x25AD54DC, 0x25ED0004),
    0x0021C81C: (0xE7B40020, 0x3442999A),
    0x0021C824: (0xAFA00028, 0xAFA20020),
    0x0021C828: (0xAFA0002C, 0xFFA00028),
}
# Words an earlier build changed by mistake; both ways put the stock word back.
_RETIRED = {  # va: (stock word, the earlier build's word)
    0x0021C734: (0xE7A20010, 0xAFA30010),  # uv x0 moved instead of the quad
    0x003A54C8: (0x44200000, 0x44554000),  # uv width 853
    0x0021C818: (0xE7A20010, 0xAFA30010),
    0x003A54D8: (0x44200000, 0x44554000),
}
# Words of an earlier build at addresses still patched: accepted, overwritten.
_EARLIER = {0x0021C708: 0x3C03C2D5, 0x0021C7EC: 0x3C03C2D5}
_RIGHT_VA = 0x003A5420                      # 640.0, the projection's right edge
_ASPECT_VAS = (0x003A63A4, 0x003A7D14, 0x003A640C)   # 3D aspect, 4/3
_F640 = struct.pack('<f', 640.0)
_FRIGHT = struct.pack('<f', RIGHT)
_A43 = struct.pack('<I', 0x3FAAAAAA)       # the stock 4/3 (rounded down)
_A169 = struct.pack('<f', 16 / 9)


class WidescreenError(RuntimeError):
    pass


def _word(dec, va, delta):
    return struct.unpack_from('<I', dec, va - delta)[0]


def is_on(dec: bytes, delta: int) -> bool:
    return (all(_word(dec, va, delta) == new for va, (_old, new) in _CODE.items())
            and all(_word(dec, va, delta) == old for va, (old, _x) in _RETIRED.items()))


def _check(dec, delta):
    for va, (old, new) in list(_CODE.items()) + list(_RETIRED.items()):
        if _word(dec, va, delta) not in (old, new, _EARLIER.get(va, old)):
            raise WidescreenError(f'{va:08X}: unexpected code '
                                  f'{_word(dec, va, delta):08X}; not this taiko')
    if dec[_RIGHT_VA - delta:_RIGHT_VA - delta + 4] not in (_F640, _FRIGHT):
        raise WidescreenError(f'{_RIGHT_VA:08X}: not 640.0; not this taiko')
    for va in _ASPECT_VAS:
        if dec[va - delta:va - delta + 4] not in (_A43, _A169):
            raise WidescreenError(f'{va:08X}: not the 4:3 aspect; not this taiko')


def patch(dec: bytes, delta: int, log=print) -> bytes:
    _check(dec, delta)
    b = bytearray(dec)
    for va, (_old, new) in _CODE.items():
        struct.pack_into('<I', b, va - delta, new)
    for va, (old, _x) in _RETIRED.items():
        struct.pack_into('<I', b, va - delta, old)
    b[_RIGHT_VA - delta:_RIGHT_VA - delta + 4] = _FRIGHT
    for va in _ASPECT_VAS:
        b[va - delta:va - delta + 4] = _A169
    log(f'{0x103160:08X}  2D projection 0..640 -> {LEFT}..{RIGHT}; '
        f'3D aspect 4:3 -> 16:9')
    return bytes(b)


def unpatch(dec: bytes, delta: int, log=print) -> bytes:
    _check(dec, delta)
    b = bytearray(dec)
    for va, (old, _new) in list(_CODE.items()) + list(_RETIRED.items()):
        struct.pack_into('<I', b, va - delta, old)
    b[_RIGHT_VA - delta:_RIGHT_VA - delta + 4] = _F640
    for va in _ASPECT_VAS:
        b[va - delta:va - delta + 4] = _A43
    log(f'{0x103160:08X}  2D projection and 3D aspect back to 4:3')
    return bytes(b)


# --------------------------------------------------------------------------- #
#  the SWG layouts
# --------------------------------------------------------------------------- #
K = struct.unpack('<f', struct.pack('<f', 4 / 3))[0]   # background enlargement
LANE_K = 1.26            # lane from x=82 (parts moved left) to past the 746.5 edge
_OLD_LANE_K = (1.2, 1.37, 1.24)  # what earlier builds used (tx left as stock)
# The lane bitmap's first opaque column: lengthened about it, so the lane still
# starts under the drum panel's edge as in stock
LANE_X0 = 6
LANE_BITMAP = (544, 120)
FILL_MAX = 16            # a bitmap this small, scaled up, is a flat fill


def _f32(x: float) -> float:
    return struct.unpack('<f', struct.pack('<f', x))[0]


def _digits(x: float) -> int:
    """How many significant digits `x` (a float32) needs to be written down."""
    for n in range(1, 10):
        if _f32(float(f'{x:.{n}g}')) == x:
            return n
    return 10


def _undo(v: float, k: float = K) -> float | None:
    """The float32 that `_f32(x * k)` turned into `v`. Several can; the stock
    files were typed in by hand, so the one with the fewest digits wins."""
    c = _f32(v / k)
    bits = struct.unpack('<i', struct.pack('<f', c))[0]
    cands = []
    for d in range(-3, 4):
        x = struct.unpack('<f', struct.pack('<i', bits + d))[0]
        if _f32(x * k) == v:
            cands.append((_digits(x), abs(d), x))
    return min(cands)[2] if cands else None


def _unshift(v: float, dx: float) -> float:
    """The float32 that `_f32(x + dx)` turned into `v` (the shortest one)."""
    c = _f32(v - dx)
    bits = struct.unpack('<i', struct.pack('<f', c))[0]
    # a small x loses bits next to a big dx; near 0 the steps are too fine
    xs = [struct.unpack('<f', struct.pack('<i', bits + d))[0] for d in range(-64, 65)]
    xs += [_f32(round(c, n)) for n in range(5)]
    cands = [(_digits(x), abs(x - c), x) for x in xs if _f32(x + dx) == v]
    return min(cands)[2] if cands else c


def _header(b: bytes):
    if len(b) < 0x70 or b[:4] != b'SWG\0':
        return None
    u = lambda o: struct.unpack_from('<I', b, o)[0]  # noqa: E731
    h = dict(res=struct.unpack_from('<HH', b, 0x50), mat=u(0x54), nmat=u(0x58),
             bmp=u(0x64), nbmp=u(0x68))
    if not (0 < h['bmp'] and h['bmp'] + 12 * h['nbmp'] <= h['mat']
            and h['mat'] + 64 * h['nmat'] <= len(b)):
        return None
    return h


def shapes(b: bytes):
    """(header, [shape]). A shape record is 36 bytes:
    u32 0, u32 end-of-record, u32 matrix, u32 bitmap, 3*u32, f32 w, f32 h;
    a shape lists one or more of them after a u32 count. Each shape dict
    has off, mat, bmp, w, h, bw, bh and grp (records listed together)."""
    h = _header(b)
    if h is None:
        return None, []
    bm = [struct.unpack_from('<4H', b, h['bmp'] + 12 * i)[2:4]
          for i in range(h['nbmp'])]
    out, o, grp, prev_end = [], h['bmp'] + 12 * h['nbmp'], 0, None
    while o + 36 <= h['mat']:
        a = struct.unpack_from('<4I', b, o)
        if a[0] == 0 and a[1] == o + 36 and a[2] < h['nmat'] and a[3] < h['nbmp']:
            w, hh = struct.unpack_from('<2f', b, o + 28)
            if 0 < w <= 4096 and 0 < hh <= 4096:
                if o != prev_end:
                    grp += 1
                bw, bh = bm[a[3]]
                out.append(dict(off=o, mat=a[2], bmp=a[3], w=w, h=hh, bw=bw,
                                bh=bh, grp=grp))
                prev_end = o + 36
                o += 36
                continue
        o += 4
    return h, out


def _mat_off(h, i):
    return h['mat'] + 64 * i


def _mvals(b, h, i):
    m = struct.unpack_from('<16f', b, _mat_off(h, i))
    return m[0], m[5], m[12], m[13], m[1], m[4]


STRIP_H = 300            # a stage this low is a band of the enso screen


# the rainbow scene changes: the whole animation is spread 4/3 sideways
# about the centre (every placement in its timeline goes 4/3 as far out), and
# its rainbow pieces (plain stripes with soft ends) are drawn 4/3 as wide, by
# their matrix: a shape's width is how many texels are read, not how wide the
# piece is drawn, so raising it only shows what lies beside the picture;
# the Don, Katsu, plants and panels only move, they are not stretched.
# {rainbow bitmap size: its stock matrix scale}
RAINBOW = 'scene_change_rainbow'
RAINBOW_TILES = {(176, 104): 2.0, (168, 424): _f32(0.9999847412109375)}


def _rainbow_state(b, h, sh):
    """(tile shapes, state); state is 'stock', 'wide', or 'texels' for an
    earlier build's (the pieces' width raised instead of their matrix), None
    when it is none of them."""
    tiles = [s for s in sh if (s['bw'], s['bh']) in RAINBOW_TILES]

    def all_are(w, k):
        return all(s['w'] == _f32(s['bw'] * w) and _mvals(b, h, s['mat'])[0]
                   == _f32(RAINBOW_TILES[s['bw'], s['bh']] * k) for s in tiles)
    if not tiles:
        return None, None
    for state, w, k in (('stock', 1, 1), ('wide', 1, K), ('texels', K, 1)):
        if all_are(w, k):
            return tiles, state
    return None, None


def _rainbow_roots(b) -> set[int]:
    """The matrices the root timeline places the animation with (at the
    screen's centre): they stay, only what is inside them spreads."""
    from ..graphics.swg_timeline import Timeline
    try:
        tl = Timeline(b)
        return set().union(*(tl.placement_mats(r) for r in tl.roots))
    except (ValueError, struct.error, IndexError):
        return set()


def _rainbow_plan(b, h, sh, on):
    plan = {}
    # earlier builds widened the 256x256 pictures (Don and the rest): undo
    for s in sh:
        sx, sy, tx, ty, *_ = _mvals(b, h, s['mat'])
        if (s['bw'], s['bh']) == (256, 256) and sx == _f32(K) and _undo(tx) is not None:
            plan[s['mat']] = (1.0, sy, _undo(tx), ty)
    tiles, state = _rainbow_state(b, h, sh)
    if tiles is None:
        return plan
    widened = state != 'stock'
    roots = _rainbow_roots(b)
    if widened:
        # an earlier build spread the root placement too, moving the whole
        # animation off centre: put it back (it was written by hand, so the
        # stock value is the shorter one)
        for i in roots:
            sx, sy, tx, ty, *_ = _mvals(b, h, i)
            u = _undo(tx)
            if u is not None and u != tx and _digits(u) < _digits(tx):
                plan[i] = (sx, sy, u, ty)
    if state == ('wide' if on else 'stock'):
        return plan
    tile_mats = {s['mat']: RAINBOW_TILES[s['bw'], s['bh']] for s in tiles}
    if any(s['mat'] in tile_mats and s not in tiles for s in sh):
        return plan                       # a tile matrix shared with a picture
    shape_mats = {s['mat'] for s in sh}
    for i in range(h['nmat']):
        if i in shape_mats and i not in tile_mats or i in roots:
            continue                      # a picture's own offset, the root: kept
        sx, sy, tx, ty, *_ = _mvals(b, h, i)
        if i in tile_mats:
            sx = _f32(tile_mats[i] * (K if on else 1))
        ntx = tx if on and widened else _f32(tx * K) if on else _undo(tx)
        if ntx is None:
            raise WidescreenError(f'rainbow matrix {i} cannot be put back')
        plan[i] = (sx, sy, ntx, ty)
    return plan


def _rainbow_shapes(out: bytearray) -> None:
    """The rainbow pieces read their own bitmap's width (an earlier build
    had raised it)."""
    for s in shapes(bytes(out))[1]:
        if (s['bw'], s['bh']) in RAINBOW_TILES and s['w'] == _f32(s['bw'] * K):
            struct.pack_into('<f', out, s['off'] + 28, s['bw'])


# Pictures that do not fill the screen but are enlarged like a background
# (about their centre): the tutorial's dojo scene under the lane.
ENLARGE = {'tutorial.swg': (61,)}
# Fills made from a narrow strip that their placement stretches over the old
# frame (the timeline's placements are not read here): only widened sideways,
# about their centre. The new song announcement's navy sky (16 wide, x40).
WIDEN = {'announce_new_song.swg': (24,)}
# Fills made of one colour per row, stretched by their placement from a point
# off their centre: stretched sideways by their own factor so both 16:9 edges
# are reached. {layout: {bitmap: factor}}. The taiko field's sky (8 wide, x80
# from x=288).
STRETCH_X = {'dance_bg_06.swg': {5: 3 / 2}, 'result_simple.swg': {0: 3 / 2},
             'title_attract.swg': {0: 3 / 2}}   # the bridge scene's sky
# The drum's panel (behind it and the score), stretched sideways with its right
# edge kept so it reaches the 16:9 left edge, as PyTaikoGreen's score panel
# does: drawn at x -37 (enso_parts), its 119 columns of opaque panel go from local
# -70 to 120. {layout: (bitmap, stock tx, new tx, opaque right)}.
PANEL = {'enso_1p_taiko.swg': (1, 1.0, -70.0, 120.0),
         'enso_2p_taiko.swg': (1, 1.0, -70.0, 120.0)}
# Art drawn only across the old frame that must span 16:9: its shape matrix gets
# a new x scale and offset. {layout: (bitmaps sharing it, stock tx, new sx,
# new tx)}. The game-over curtain: its resting stripes (bitmap 23, columns
# 318..636 visible, x2 from x 3) went from x -5 to 631; now from -109 to 750.
REFIT = {'gameover_curtain.swg': ((10, 21, 22, 23), -322.0, 1.35, -485.5)}
# Ground along the bottom (the results' hill): enlarged K with its top edge
# kept, so it only grows sideways and down past the screen.
GROUND = {'result_simple.swg': (86,),
          'course_select.swg': (14, 19)}   # Mt Fuji (661 wide at rest), its peak kept
# Backgrounds under a camera that zooms out (to 0.854 on the difficulty
# select): enlarged about their centre by more than K so they still reach the
# 16:9 edges. {layout: {bitmap: factor}}; 13/8 is exact, so is the undo.
ZOOM_BG = {'course_select.swg': {6: 13 / 8}}
# Solid bars anchored at their left end whose part is moved to the right
# edge: lengthened leftwards to the screen's left edge, their right end kept.
# The play screen's song title bar. 43/32 is exact, so is the undo.
# Rows the root timeline places that move sideways with the play screen's
# lane: every matrix those depths of the root use is moved by dx (no other
# depth uses them). (matrix, stock x) tells a moved file from a stock one.
# The tutorial's lane, drum, hit mark and notes.
TL_SHIFT = {'tutorial.swg': ((36, 37, 38, 43), -26, (4325, 146.5))}
# Shifts earlier builds used (the lane row went to the left edge)
_OLD_SHIFTS = (-96,)
# Full-width objects the root timeline places whose own shapes share a
# matrix with small pictures: their placements are enlarged K about the
# stage's centre instead. {layout: (depths, (matrix, stock x scale))}.
TL_ENLARGE = {'dance_bg_04.swg': ((0, 3, 62, 64, 66), (6655, 1.0)),
              'dance_bg_05.swg': ((27,), (461, 83.57171630859375)),
              'dance_bg_ymck.swg': ((0, 1, 19, 20), (34049, 1.0))}
# Sprites the root places at `depths` whose objects slide in from the right to
# x 0 (the tutorial's notes, to their hit mark): every positive x of theirs
# goes K as far, so they start past the 16:9 edge and still arrive on the same
# frame. Matrices other sprites use too are left. {layout: (depths, (matrix,
# stock x))}.
TL_SPREAD = {'tutorial.swg': ((43,), (608, 540.0))}
BAR_LEFT = {'enso_kyokumei_ac.swg': (0,)}
BAR_SX = 43 / 32
# Layouts whose 544x120 lane is lengthened like the play screen's
LANE_SWGS = ('enso_lane', 'tutorial.')


def _bg_kind(h, s, sx, sy, tx, ty, flat, name=''):
    """How a layer that spans the stage width is widened: 'x' (only sideways:
    a flat fill, or a bitmap whose every row is one colour), 'xy' (enlarged:
    a background picture), or None (left alone)."""
    rw, rh = h['res']
    if s['bmp'] in ENLARGE.get(name, ()):
        return 'xy' if (sx, sy) == (1.0, 1.0) else None
    if s['bmp'] in WIDEN.get(name, ()):
        return 'x' if (sx, sy) == (1.0, 1.0) else None
    if rw < 600:
        return None                     # a dancer or a mascot, not a screen
    W, H = s['w'] * sx, s['h'] * sy
    if not (0.95 * rw <= W <= 1.1 * rw) or abs(tx + W / 2) > 12:
        return None
    if min(s['bw'], s['bh']) <= FILL_MAX or flat(s['bmp']):
        return 'x'
    if H >= 0.9 * rh or rh <= STRIP_H:
        return 'xy'
    return None


def _scaled(kind, sx, sy, tx, ty):
    if kind == 'x':
        return _f32(sx * K), sy, _f32(tx * K), ty
    return _f32(sx * K), _f32(sy * K), _f32(tx * K), _f32(ty * K)


# A scrolling band of tiles (the enso top background) is long enough for 16:9
# but starts at the old left edge; it is moved left by half a tile. The 1/32
# marks the move so it can be undone (no stock value has it).
_ROW_MARK = 1 / 32


def _rows(h, sh, b):
    """{tile set: (width, [(matrix, tx)])} for bands of equal tiles side by side."""
    rw, rh = h['res']
    if rw < 600 or rh > STRIP_H:
        return {}
    by_grp = {}
    for s in sh:
        by_grp.setdefault(s['grp'], []).append(s)
    # frames of one band list the same tiles: every group that uses a tile
    # matrix must use exactly the same set
    sets = {g: frozenset(s['mat'] for s in ss) for g, ss in by_grp.items()}
    users = {}
    for g, ms in sets.items():
        for m in ms:
            users.setdefault(m, set()).add(ms)
    rows = {}
    for g, ss in by_grp.items():
        if len(ss) < 3 or len({(s['w'], s['h']) for s in ss}) != 1:
            continue
        w = ss[0]['w']
        mats = [s['mat'] for s in ss]
        if (w < 128 or len(set(mats)) != len(mats) or sets[g] in rows
                or any(users[m] != {sets[g]} for m in mats)):
            continue
        v = sorted((_mvals(b, h, m), m) for m in mats)
        if any(x[0][0] != 1 or x[0][1] != 1 or x[0][4] or x[0][5] for x in v):
            continue
        if len({x[0][3] for x in v}) != 1 or len(ss) * w < 2 * rw:
            continue
        txs = [x[0][2] for x in v]
        if any(abs(txs[i + 1] - txs[i] - w) > 0.5 for i in range(len(txs) - 1)):
            continue
        rows[sets[g]] = (w, [(m, x[0][2]) for x, m in zip(v, [y[1] for y in v])])
    return rows


def _marked(x):
    return (x * 32) % 2 == 1


# Parts moved by hand: ones that wait just outside the 4:3 edge and would show
# in the wider view, and corner parts that go to the new corner.
# {file: {matrix: (stock tx, move)}}; stock tx to within half a pixel.
PARKED = {
    'time_counter.swg': {72: (580.0, 106.0)},       # timer to the top right
    'course_select.swg': {3: (540.0, 106.0)},      # the timer's dark disc there
    'indicator_1P.swg': {28: (-122.0, -108.0)},     # 1P bar, top left
    'indicator_2P.swg': {29: (122.0, 108.0)},
    'title_0.swg': {8: (-4.0, -102.0),             # 10th badge, bottom left
                    98: (612.0, 106.0)},           # the icon row, bottom right
    'title_attract.swg': {39: (-4.0, -102.0)},
}


def _plan(b: bytes, name: str, on: bool, flat=None):
    """{matrix index: new (sx, sy, tx, ty)} to widen (on) or undo (off).
    `flat(bitmap)` says whether every row of that bitmap is one colour."""
    flat = flat or (lambda i: False)
    h, sh = shapes(b)
    if h is None:
        return None, {}
    if name.startswith(RAINBOW):
        return h, _rainbow_plan(b, h, sh, on)
    plan = {}
    rows = _rows(h, sh, b)
    in_row = set()
    for w, tiles in rows.values():
        shift = -(w / 2) - _ROW_MARK
        in_row.update(m for m, _ in tiles)
        if on and not any(_marked(tx) for _, tx in tiles):
            for m, tx in tiles:
                sx, sy, _tx, ty, *_ = _mvals(b, h, m)
                plan[m] = (sx, sy, _f32(tx + shift), ty)
        elif not on and all(_marked(tx) for _, tx in tiles):
            for m, tx in tiles:
                sx, sy, _tx, ty, *_ = _mvals(b, h, m)
                plan[m] = (sx, sy, _f32(tx - shift), ty)
    for mi, (stock, move) in PARKED.get(name, {}).items():
        if mi < h['nmat']:
            sx, sy, tx, ty, *_ = _mvals(b, h, mi)
            if abs(tx - (stock if on else stock + move)) < 0.5:
                plan[mi] = (sx, sy, _f32(tx + move if on else tx - move), ty)
    by_mat = {}
    for s in sh:
        by_mat.setdefault(s['mat'], []).append(s)
    lane = name.startswith(LANE_SWGS)
    for mi, ss in by_mat.items():
        if mi in in_row or mi in plan:
            continue
        sx, sy, tx, ty, r1, r2 = _mvals(b, h, mi)
        if abs(r1) > 0.01 * abs(sx) or abs(r2) > 0.01 * abs(sy):
            continue                                   # rotated (a hair is fine)
        if lane and all((s['bw'], s['bh']) == LANE_BITMAP for s in ss):
            olds = {_f32(k) for k in _OLD_LANE_K}
            dx = LANE_X0 * (1 - LANE_K)
            if sx == _f32(LANE_K):
                stx = _unshift(tx, dx)
            else:
                stx = tx if (sx == 1.0 or sx in olds) else None
            if stx is None:
                continue
            if on and sx != _f32(LANE_K):
                plan[mi] = (_f32(LANE_K), sy, _f32(stx + dx), ty)
            elif not on and sx != 1.0:
                plan[mi] = (1.0, sy, stx, ty)
            continue
        if on:
            kinds = {_bg_kind(h, s, sx, sy, tx, ty, flat, name) for s in ss}
            if len(kinds) == 1 and None not in kinds:
                plan[mi] = _scaled(kinds.pop(), sx, sy, tx, ty)
        else:
            # undo only what `on` would have produced from the result
            for kind in ('x', 'xy'):
                ux, utx = _undo(sx), _undo(tx)
                uy, uty = (sy, ty) if kind == 'x' else (_undo(sy), _undo(ty))
                if None in (ux, uy, utx, uty):
                    continue
                if ({_bg_kind(h, s, ux, uy, utx, uty, flat, name) for s in ss} == {kind}
                        and _scaled(kind, ux, uy, utx, uty) == (sx, sy, tx, ty)):
                    plan[mi] = (ux, uy, utx, uty)
                    break
    for bi, f in ZOOM_BG.get(name, {}).items():
        for mi in {s['mat'] for s in sh if s['bmp'] == bi}:
            sx, sy, tx, ty = _mvals(b, h, mi)[:4]
            base = None
            if (sx, sy) == (1.0, 1.0):
                base = (tx, ty)
            elif (sx, sy) == (_f32(K), _f32(K)) and None not in (_undo(tx), _undo(ty)):
                base = (_undo(tx), _undo(ty))           # an earlier build's 4/3
            if on and base is not None:
                plan[mi] = (f, f, base[0] * f, base[1] * f)
            elif not on and (sx, sy) == (f, f):
                plan[mi] = (1.0, 1.0, tx / f, ty / f)
            elif not on and base is not None and (sx, sy) != (1.0, 1.0):
                plan[mi] = (1.0, 1.0) + base
            else:
                plan.pop(mi, None) if on and (sx, sy) == (f, f) else None
    if name in TL_ENLARGE:
        plan.update(_tl_enlarge_plan(b, h, name, on))
    if name in TL_SPREAD:
        plan.update(_tl_spread_plan(b, h, name, on))
    if name in TL_SHIFT:
        plan.update(_tl_shift_plan(b, h, name, on))
    for bi, f in STRETCH_X.get(name, {}).items():
        # (another layout of the same name has a whole picture there instead)
        for mi in {s['mat'] for s in sh if s['bmp'] == bi and s['bw'] < h['res'][0]}:
            sx, sy, tx, ty = _mvals(b, h, mi)[:4]
            if on and sx == 1.0:
                plan[mi] = (_f32(f), sy, _f32(tx * f), ty)
            elif not on and sx == _f32(f) and _undo(tx, f) is not None:
                plan[mi] = (1.0, sy, _undo(tx, f), ty)
    if name in PANEL:
        bi, stx, ntx, right = PANEL[name]
        nsx = _f32((right - ntx) / (right - stx))
        for mi in {s['mat'] for s in sh if s['bmp'] == bi}:
            if any(s['mat'] == mi and s['bmp'] != bi for s in sh):
                continue
            sx, sy, tx, ty = _mvals(b, h, mi)[:4]
            if on and (sx, tx) == (1.0, stx):
                plan[mi] = (nsx, sy, ntx, ty)
            elif not on and (sx, tx) == (nsx, ntx):
                plan[mi] = (1.0, sy, stx, ty)
    if name in REFIT:
        bis, stx, nsx, ntx = REFIT[name]
        nsx, ntx = _f32(nsx), _f32(ntx)
        for mi in {s['mat'] for s in sh if s['bmp'] in bis}:
            if any(s['mat'] == mi and s['bmp'] not in bis for s in sh):
                continue
            sx, sy, tx, ty = _mvals(b, h, mi)[:4]
            if on and (sx, tx) == (1.0, stx):
                plan[mi] = (nsx, sy, ntx, ty)
            elif not on and (sx, tx) == (nsx, ntx):
                plan[mi] = (1.0, sy, stx, ty)
    ground = GROUND.get(name, ())
    for bi in ground:
        for mi in {s['mat'] for s in sh if s['bmp'] == bi}:
            if mi in plan or any(s['mat'] == mi and s['bmp'] not in ground for s in sh):
                continue
            sx, sy, tx, ty = _mvals(b, h, mi)[:4]
            if on and (sx, sy) == (1.0, 1.0):
                plan[mi] = (_f32(K), _f32(K), _f32(tx * K), ty)
            elif not on and (sx, sy) == (_f32(K), _f32(K)) and _undo(tx) is not None:
                plan[mi] = (1.0, 1.0, _undo(tx), ty)
    for bi in BAR_LEFT.get(name, ()):
        for mi in {s['mat'] for s in sh if s['bmp'] == bi}:
            bw = next(s['bw'] for s in sh if s['bmp'] == bi)
            sx, sy, tx, ty = _mvals(b, h, mi)[:4]
            if on and sx == 1.0:
                plan[mi] = (BAR_SX, sy, tx - bw * (BAR_SX - 1), ty)
            elif not on and sx == BAR_SX:
                plan[mi] = (1.0, sy, tx + bw * (BAR_SX - 1), ty)
    return h, plan


def _uncentre(v: float, c: float) -> float | None:
    """The float32 that `_f32(K * (x - c) + c)` turned into `v` (shortest)."""
    g = _f32((v - c) / K + c)
    bits = struct.unpack('<i', struct.pack('<f', g))[0]
    xs = [struct.unpack('<f', struct.pack('<i', bits + d))[0] for d in range(-64, 65)]
    xs += [_f32(round(g, n)) for n in range(5)]    # near 0 the steps are too fine
    cands = [(_digits(x), abs(x - g), x) for x in xs if _f32(K * (x - c) + c) == v]
    return min(cands)[2] if cands else None


def _root_depth_mats(b, depths):
    """(the matrices the root's `depths` use, those its other depths use)."""
    from ..graphics.swg_timeline import Timeline
    try:
        tl = Timeline(b)
    except (ValueError, struct.error, IndexError):
        return None, None
    if len(tl.roots) != 1:
        return None, None
    root = tl.roots[0]
    mine, others = set(), set()
    for f in range(len(tl.frames[root])):
        for o in tl.display(root, f):
            (mine if o['depth'] in depths else others).add(o['mat'])
    return mine, others


def _tl_enlarge_plan(b, h, name, on):
    depths, (probe, stock) = TL_ENLARGE[name]
    if probe >= h['nmat'] or _mvals(b, h, probe)[0] != (stock if on else _f32(stock * K)):
        return {}
    mine, others = _root_depth_mats(b, depths)
    if not mine or probe not in mine or mine & others:
        return {}
    cx, cy = h['res'][0] / 2, h['res'][1] / 2
    plan = {}
    for mi in mine:
        sx, sy, tx, ty, r1, r2 = _mvals(b, h, mi)
        if r1 or r2:
            return {}                     # turned: not a plain placement
        if on:
            plan[mi] = (_f32(sx * K), _f32(sy * K),
                        _f32(K * (tx - cx) + cx), _f32(K * (ty - cy) + cy))
        else:
            back = (_undo(sx), _undo(sy), _uncentre(tx, cx), _uncentre(ty, cy))
            if None in back:
                return {}
            plan[mi] = back
    return plan


def _tl_spread_plan(b, h, name, on):
    from ..graphics.swg_timeline import Timeline, SHAPE
    depths, (probe, stock) = TL_SPREAD[name]
    if probe >= h['nmat'] or _mvals(b, h, probe)[2] != (stock if on else _f32(stock * K)):
        return {}
    try:
        tl = Timeline(b)
    except (ValueError, struct.error, IndexError):
        return {}
    if len(tl.roots) != 1:
        return {}
    root = tl.roots[0]
    sprites = {o['char'] for f in range(len(tl.frames[root]))
               for o in tl.display(root, f) if o['depth'] in depths
               and tl.chars[o['char']][0] != SHAPE}
    users = {}
    for sp in tl.frames:
        for f in range(len(tl.frames[sp])):
            for o in tl.display(sp, f):
                users.setdefault(o['mat'], set()).add(sp)
    shape_mats = {m for c, (k, _p) in enumerate(tl.chars) if k == SHAPE
                  for _bm, m, _w, _h in tl.shape(c)}
    plan = {}
    for mi, us in users.items():
        if not us <= sprites or mi in shape_mats:
            continue
        sx, sy, tx, ty, *_ = _mvals(b, h, mi)
        if tx <= 0:
            continue
        ntx = _f32(tx * K) if on else _undo(tx)
        if ntx is None:
            return {}
        plan[mi] = (sx, sy, ntx, ty)
    return plan if probe in plan else {}


def _tl_shift_plan(b, h, name, on):
    depths, dx, (probe, stock) = TL_SHIFT[name]
    if probe >= h['nmat']:
        return {}
    tx = _mvals(b, h, probe)[2]
    now = next((d for d in (0, dx, *_OLD_SHIFTS)
                if tx == (_f32(stock + d) if d else stock)), None)
    want = dx if on else 0
    if now is None or now == want:
        return {}
    mine, others = _root_depth_mats(b, depths)
    if not mine or probe not in mine or mine & others:
        return {}
    plan = {}
    for mi in mine:
        sx, sy, tx, ty, *_ = _mvals(b, h, mi)
        base = _unshift(tx, now) if now else tx
        if base is None:
            return {}
        plan[mi] = (sx, sy, _f32(base + want) if want else base, ty)
    return plan


def widen_swg(b: bytes, name: str, on: bool = True, flat=None) -> bytes:
    """`b` widened for 16:9 (on) or put back (off); unchanged if nothing applies."""
    h, plan = _plan(b, name, on, flat)
    if not plan:
        return b
    out = bytearray(b)
    for mi, (sx, sy, tx, ty) in plan.items():
        o = _mat_off(h, mi)
        struct.pack_into('<f', out, o, sx)
        struct.pack_into('<f', out, o + 20, sy)
        struct.pack_into('<2f', out, o + 48, tx, ty)
    if name.startswith(RAINBOW):
        _rainbow_shapes(out)
    return bytes(out)


def is_swg_widened(b: bytes, name: str, flat=None) -> bool:
    return bool(_plan(b, name, False, flat)[1])


def rows_flat(nut: bytes) -> bool:
    """Whether every pixel row of a TIM2 picture is a single colour."""
    from taiko2x6.graphics import tim2
    try:
        _w, _h, rgba = tim2.decode_tim2(nut)[0]
    except Exception:
        return False
    return bool((rgba == rgba[:, :1, :]).all())


def flat_lookup(read_nut):
    """A `flat(bitmap)` for widen_swg: `read_nut(i)` gives bitmap i's TIM2
    bytes (or None)."""
    cache = {}

    def flat(i):
        if i not in cache:
            data = read_nut(i)
            cache[i] = bool(data) and rows_flat(data)
        return cache[i]
    return flat


# --------------------------------------------------------------------------- #
#  pictures carried on sideways
# --------------------------------------------------------------------------- #
# The player entry screen is a floor picture and a title band as wide as the
# old frame, plain colour at both sides but with drawing in the middle, so
# neither can be enlarged or stretched. Their side columns are carried on to
# EXTEND_W (the 16:9 frame is 853 wide), repeating every 3 columns so the
# floor's dotted edge keeps its pattern, and their shapes are widened as much.
# The archive group cannot grow, so the floor keeps only the rows above the
# bottom band (the rest are its plain colour) and the 8-bit band becomes
# 4-bit (16 colours look the same: a dark band with one title).
# {layout: {bitmap: Ext(...)}} (TIM2 image type 4 is 4-bit, 5 is 8-bit).
EXTEND_W = 896
_EXT_PAD = (EXTEND_W - 640) // 2


class Ext(tuple):
    """One picture carried on sideways: stock width, stock height, height
    kept, stock TIM2 image type, columns added at each side (one number, or
    left and right), the period its
    side columns repeat with (one, or left and right), how many edge
    columns (an outline) are replaced by that repeat too, and whether an
    8-bit picture made 4-bit is dithered (for gradients), and how far the
    picture is moved sideways."""
    __slots__ = ()

    def __new__(cls, w, h, kept_h, itype, pad=_EXT_PAD, period=3, inset=0,
                dither=False, dx=0):
        return tuple.__new__(cls, (w, h, kept_h, itype, pad, period, inset, dither, dx))

    w = property(lambda s: s[0])
    h = property(lambda s: s[1])
    kept_h = property(lambda s: s[2])
    itype = property(lambda s: s[3])
    pads = property(lambda s: s[4] if isinstance(s[4], tuple) else (s[4],) * 2)
    period = property(lambda s: s[5])
    inset = property(lambda s: s[6])
    dither = property(lambda s: s[7])
    dx = property(lambda s: s[8])
    wide = property(lambda s: s[0] + sum(s.pads))


# The music ranking (attract) town is three 480-wide strips shown 4/3 as big:
# 80 more columns at each side reach the 16:9 edges. Their 8-bit pictures
# become 4-bit so the archive group does not grow (the license screen's
# dusk copy dithered, for its gradients).
EXTEND = {'player_entry.swg': {1: Ext(640, 192, 152, 4), 3: Ext(640, 64, 64, 5)},
          'tutorial.swg': {64: Ext(640, 80, 80, 5)},        # the tutorial's title band
          'music_ranking.swg': {4: Ext(480, 192, 192, 4, 80, 3, 8),     # houses, wires
                                6: Ext(480, 152, 152, 5, 80, 91, 4),    # barbed wire
                                7: Ext(480, 272, 272, 5, 80, (40, 3), 6)},  # grass, fence
          # the same town at dusk, with gradients: dithered
          'attract_kenri.swg': {3: Ext(480, 192, 192, 5, 80, 3, 8, True),
                                4: Ext(480, 152, 152, 5, 80, 91, 4, True),
                                5: Ext(480, 272, 272, 5, 80, (40, 3), 6, True)},
          # the lane shown on the rainbow, 1P's and 2P's: as wide as the frame
          # and where the play screen then has it (PARTS_LEFT)
          'scene_change_rainbow.swg': {bi: Ext(640, 128, 128, 5, (96, 160), 1, 0, False, -26)
                                       for bi in (13, 29)}}


_EXTENDED_NUTS = {f'{n[:-4]}_{bi:05d}.nut' for n, spec in EXTEND.items() for bi in spec}


def _tim_indices(nut: bytes):
    """(layout, indices as h x w, CLUT bytes) of an indexed TIM2."""
    import numpy as np
    from taiko2x6.graphics import tim2
    lay = tim2.first_picture_layout(nut)
    w, h = lay['width'], lay['height']
    raw = np.frombuffer(nut, np.uint8, lay['image_size'], lay['img_start'])
    if lay['image_type'] == 4:
        idx = np.empty(w * h, np.uint8)
        idx[0::2], idx[1::2] = raw & 15, raw >> 4
    else:
        idx = raw.copy()
    clut = nut[lay['clut_start']:lay['clut_start'] + lay['clut_size']]
    return lay, idx.reshape(h, w), clut


def _tim_build(nut: bytes, idx, clut: bytes, image_type: int) -> bytes:
    """`nut` with its picture replaced (header sizes, colours, type, w, h)."""
    import numpy as np
    from taiko2x6.graphics import tim2
    lay = tim2.first_picture_layout(nut)
    h, w = idx.shape
    flat = np.ascontiguousarray(idx, np.uint8).reshape(-1)
    px = ((flat[1::2] << 4) | (flat[0::2] & 15)).astype(np.uint8).tobytes() \
        if image_type == 4 else flat.tobytes()
    base = lay['base']
    head = bytearray(nut[:lay['img_start']])
    hs = struct.unpack_from('<H', head, base + 12)[0]
    struct.pack_into('<III', head, base, hs + len(px) + len(clut), len(clut), len(px))
    struct.pack_into('<H', head, base + 14, len(clut) // 4)        # 32-bit CLUT
    head[base + 0x13] = image_type
    struct.pack_into('<HH', head, base + 0x14, w, h)
    return bytes(head) + px + clut + nut[lay['clut_start'] + lay['clut_size']:]


def _ext_cols(sp: Ext) -> list:
    """Source column of every column of the carried-on picture."""
    w, i = sp.w, sp.inset
    pl, pr = sp.period if isinstance(sp.period, tuple) else (sp.period,) * 2
    lo, hi = i, w - i - pr                      # the first column of each repeat
    return [lo + (x - lo) % pl if x < lo else hi + (x - hi) % pr if x >= w - i else x
            for x in range(-sp.pads[0], w + sp.pads[1])]


def extend_nut(nut: bytes, keep: Ext, on: bool = True) -> bytes:
    """An indexed TIM2 carried on to `keep`.wide and cut to its kept height
    (on), or put back (off). A 4-bit picture without an inset comes back
    exactly; an 8-bit one comes back 8-bit with the 16 colours it was given."""
    import numpy as np
    from taiko2x6.graphics import quantize, tim2
    sp = Ext(*keep)
    lay, idx, clut = _tim_indices(nut)
    w = lay['width']
    if on:
        if w != sp.w:
            return nut
        itype = lay['image_type']
        if itype != 4:                               # 8-bit: down to 16 colours
            used = np.unique(idx)
            if len(used) <= 16:                      # already (put back): keep them
                pal = tim2._unswizzle_clut256(
                    np.frombuffer(clut, np.uint8).reshape(-1, 4).copy())
                idx = np.searchsorted(used, idx).astype(np.uint8)
                clut = pal[used].tobytes()
            else:                                    # dithered where it is shown
                rgba = tim2.decode_tim2(nut)[0][2][:sp.kept_h, _ext_cols(sp)]
                idx, pal = quantize.quantize_rgba(rgba, 16, dither=sp.dither)
                clut = quantize.to_ps2_alpha(pal).astype(np.uint8).tobytes()
                clut += bytes(64 - len(clut))
                return _tim_build(nut, idx, clut, 4)
            clut += bytes(64 - len(clut))
            itype = 4
        return _tim_build(nut, idx[:sp.kept_h, _ext_cols(sp)], clut, itype)
    if w != sp.wide:
        return nut
    idx = idx[:, sp.pads[0]:sp.pads[0] + sp.w]
    if sp.h > idx.shape[0]:
        idx = np.vstack([idx] + [idx[-1:]] * (sp.h - idx.shape[0]))
    if sp.itype == 5 and lay['image_type'] == 4:
        pal = np.zeros((256, 4), np.uint8)
        pal[:len(clut) // 4] = np.frombuffer(clut, np.uint8).reshape(-1, 4)
        return _tim_build(nut, idx, tim2._unswizzle_clut256(pal).tobytes(), 5)
    return _tim_build(nut, idx, clut, lay['image_type'])


def _extend_swg(b: bytes, name: str, on: bool) -> bytes:
    """Bitmap sizes, shape sizes and matrices of EXTEND's pictures."""
    spec = EXTEND.get(name)
    h, sh = shapes(b)
    if not spec or h is None:
        return b
    out = bytearray(b)
    moved = set()                         # two pictures may share a matrix
    for bi, sp in spec.items():
        sp = Ext(*sp)
        if bi >= h['nbmp']:
            continue
        bo = h['bmp'] + 12 * bi
        bw, bh = struct.unpack_from('<2H', b, bo + 4)
        if (bw, bh) != ((sp.w, sp.h) if on else (sp.wide, sp.kept_h)):
            continue
        nw, nh = (sp.wide, sp.kept_h) if on else (sp.w, sp.h)
        struct.pack_into('<2H', out, bo + 4, nw, nh)
        mats = set()
        for s in sh:
            if s['bmp'] == bi:
                struct.pack_into('<2f', out, s['off'] + 28, nw, nh)
                mats.add(s['mat'])
        for mi in mats - moved:
            o = _mat_off(h, mi) + 48
            tx = struct.unpack_from('<f', out, o)[0]
            d = sp.dx - sp.pads[0]
            struct.pack_into('<f', out, o, tx + d if on else tx - d)
        moved |= mats
        # what is drawn over the picture (the lane's hit mark) moves with it
        grps = {s['grp'] for s in sh if s['bmp'] == bi}
        over = {s['mat'] for s in sh if s['grp'] in grps and s['bmp'] not in spec}
        for mi in (over if sp.dx else set()) - moved:
            o = _mat_off(h, mi) + 48
            tx = struct.unpack_from('<f', out, o)[0]
            struct.pack_into('<f', out, o, tx + sp.dx if on else tx - sp.dx)
            moved.add(mi)
    return bytes(out)


# --------------------------------------------------------------------------- #
#  enso_parts.bin: where the enso (play) screen puts each part
# --------------------------------------------------------------------------- #
# 36-byte records from header[9], header[2] of them: u32 layer, u32 0,
# u32 name (string offset), u32 SWG index, u32 flags, i32 x, i32 y,
# f32 sx, f32 sy. SWG names are a u32 table at header[13] into the strings at
# header[14]. Like the 16:9 arcade versions, the drum, lane and notes go to
# the left edge, the soul gauge, score and song title to the right edge and
# the dancers spread out.
PARTS_NAME = 'enso_parts.bin'
PARTS_LEFT = -26          # the hit mark to 120, as PyTaikoGreen has it
_OLD_LEFTS = (-96,)       # earlier builds: the drum at the left edge
PARTS_RIGHT = 106
_LEFT_PARTS = ('enso_lane', 'onp_', 'syousetsu', 'enso_number', 'enso_taiko_',
               'enso_1p_taiko', 'enso_2p_taiko', 'enso_tab_', 'fullcombo',
               '_fukidashi', 'renda_num', 'bachio', 'course_', 'don_0',
               'katsu_0', 'm_don', 'm_katsu', 'don_geki', 'katsu_geki',
               'm_don_geki', 'm_katsu_geki')
_RIGHT_PARTS = ('gage_', 'enso_score', 'enso_kyokumei')
_LANE_X = 104                       # the stock x of every enso_lane record


def _parts(b: bytes):
    h = struct.unpack_from('<15I', b, 0)
    n, rec, names, strings = h[2], h[9], h[13], h[14]
    if rec + 36 * n > names or names > strings or strings > len(b):
        raise WidescreenError('enso_parts.bin: unexpected layout')

    def text(o):
        e = b.index(b'\0', strings + o)
        return b[strings + o:e].decode('ascii', 'replace')
    nnames = (strings - names) // 4
    out = []
    for k in range(n):
        o = rec + 36 * k
        nm, idx = struct.unpack_from('<2I', b, o + 8)
        x, y = struct.unpack_from('<2i', b, o + 20)
        swg = (text(struct.unpack_from('<I', b, names + 4 * idx)[0])
               if idx < nnames else '')
        out.append(dict(off=o, part=text(nm), swg=swg, x=x, y=y))
    return out


def _part_dx(p, v1: bool = False, left: int = PARTS_LEFT) -> int:
    """How far part `p` moves from stock. `v1`: the first build's rules (it
    left the speech bubble in place and the branch text with the lane)."""
    if p['part'].startswith('ODORIKYARA'):          # dancers: spread by 4/3
        return round(320 + (p['x'] - 320) * 4 / 3) - p['x']
    if '_imo' in p['swg']:
        return 0                                     # full-screen animations
    if not v1:
        if p['swg'].endswith('_fukidashi'):
            return left                              # Don's speech bubble, with him
        if p['swg'].startswith('enso_lane_bunki'):
            return PARTS_RIGHT                       # branch text, at the lane's end
        if p['swg'].startswith('bachio'):
            return 0                                 # the big drum stays mid-right
    if p['swg'].startswith(_LEFT_PARTS):
        return left
    if p['swg'].startswith(_RIGHT_PARTS):
        return PARTS_RIGHT
    return 0


def _parts_state(recs):
    """(widened, the lane row's shift then)."""
    lanes = {p['x'] for p in recs if p['swg'] == 'enso_lane'}
    if lanes == {_LANE_X}:
        return False, 0
    for left in (PARTS_LEFT, *_OLD_LEFTS):
        if lanes == {_LANE_X + left}:
            return True, left
    raise WidescreenError(f'enso_parts.bin: lane at {sorted(lanes)}, not stock')


def _dancer_back(x: int) -> int:
    return round(320 + (x - 320) * 3 / 4)


def _built_v1(recs, left: int = PARTS_LEFT) -> bool:
    """Whether a widened enso_parts.bin was laid out by the first build."""
    return any(p['swg'].startswith('enso_lane_bunki')
               and p['x'] == _LANE_X + left for p in recs)


# The top (and 2P bottom) play backgrounds: 896-wide patterns that scroll
# 255 to the left and loop, so no shift covers 16:9 the whole loop. They are
# enlarged K about the left of the 16:9 frame (cropped below, behind the lane):
# 4/3 * (896 - 255) - 107 reaches 747.7.
_BG_PARTS = ('enso_1p_bg_', 'enso_2p_bg_')
BG_X = -107


def _is_bg(p) -> bool:
    return p['swg'].startswith(_BG_PARTS)


def move_parts(b: bytes, on: bool = True) -> bytes:
    """enso_parts.bin with the play-screen parts laid out for 16:9 (on), or
    back where they were (off). One laid out by an earlier build is redone."""
    recs = _parts(b)
    wide, left = _parts_state(recs)
    v1 = wide and _built_v1(recs, left)
    out = bytearray(b)
    for p in recs:
        x = p['x']
        if _is_bg(p):                     # by its own scale: earlier builds left it
            sx, sy = struct.unpack_from('<2f', b, p['off'] + 28)
            big = (sx, sy) == (_f32(K), _f32(K))
            x0 = x - BG_X if big else x
            x, k = (x0 + BG_X, _f32(K)) if on else (x0, 1.0)
            struct.pack_into('<2f', out, p['off'] + 28, k, k)
        else:
            if wide:                                 # back to stock first
                if p['part'].startswith('ODORIKYARA'):
                    x = _dancer_back(x)
                else:
                    x -= _part_dx(dict(p, x=x), v1, left)
            if on:
                x += _part_dx(dict(p, x=x))
        if x != p['x']:
            struct.pack_into('<i', out, p['off'] + 20, x)
    return bytes(out)


def widen_archive(archive, on: bool = True, log=print) -> int:
    """Stage every SWG of `archive` widened (or put back). Returns files changed."""
    n = 0
    for g in archive.layout.groups:
        entries = archive.layout.files_for_group(g)
        by_name = {e['name']: e for e in entries}
        for e in entries:
            if e['name'] == PARTS_NAME:
                data = archive.read_file(g, e)
                new = move_parts(data, on)
                if new != data:
                    archive.stage_replace(g['index'], e['index'], new)
                    n += 1
                continue
            if not e['name'].endswith('.swg'):
                continue
            stem = e['name'][:-4]

            def read_nut(i, g=g, stem=stem):
                ne = by_name.get(f'{stem}_{i:05d}.nut')
                return archive.read_file(g, ne) if ne else None
            data = archive.read_file(g, e)
            new = widen_swg(data, e['name'], on, flat_lookup(read_nut))
            new = _extend_swg(new, e['name'], on)
            if new != data:
                archive.stage_replace(g['index'], e['index'], new)
                n += 1
            for bi, keep in EXTEND.get(e['name'], {}).items():
                ne = by_name.get(f'{stem}_{bi:05d}.nut')
                if ne:
                    nut = archive.read_file(g, ne)
                    new = extend_nut(nut, keep, on)
                    if new != nut:
                        archive.stage_replace(g['index'], ne['index'], new)
                        n += 1
    log(f'{n} layouts {"widened" if on else "put back to 4:3"}')
    return n


def set_image_layouts(img, on: bool = True, partition: str | None = None,
                      tmpdir=None, log=print) -> int:
    """Widen (or put back) every SWG layout in the archive of `img`, written
    back undo-journaled after every changed file has been read back.
    DATA.000 keeps its size. Returns the number of layouts changed; PCSX2
    must be closed."""
    import tempfile
    from pathlib import Path
    from taiko2x6.exe import taiko_exe
    from taiko2x6.songs import omnimix_maker as OM
    partition = partition or taiko_exe.PARTITION
    with tempfile.TemporaryDirectory(prefix='t2x6_wide_', dir=tmpdir) as td:
        td = Path(td)
        lp, dp = OM.extract_partition(img, partition, td / 'in', log)
        arc = OM.open_pair(lp, dp)
        want = {}
        try:
            n = widen_archive(arc, on, log)
            if not n:
                return 0
            for g in arc.layout.groups:
                for e in arc.layout.files_for_group(g):
                    if (e['name'].endswith('.swg') or e['name'] == PARTS_NAME
                            or e['name'] in _EXTENDED_NUTS):
                        want[(g['name'], e['name'])] = arc.read_file(g, e)
            ol, od = td / 'list.bin', td / 'DATA.000'
            arc.save(ol, od, allow_relayout=True)
        finally:
            arc.close()
        check = OM.open_pair(ol, od)
        try:
            for g in check.layout.groups:
                for e in check.layout.files_for_group(g):
                    key = (g['name'], e['name'])
                    if key in want and check.read_file(g, e) != want[key]:
                        raise WidescreenError(f'{key[0]}/{key[1]} did not read back; '
                                              'nothing written')
        finally:
            check.close()
        if od.stat().st_size != Path(dp).stat().st_size:
            raise WidescreenError('DATA.000 would change size; nothing written')
        from taiko2x6 import history
        what = 'Widescreen layouts ' + ('on' if on else 'off')
        with history.operation('Game patches', what, [img]):
            OM.write_partition(img, partition, ol.read_bytes(), od.read_bytes(), log)
    return n
