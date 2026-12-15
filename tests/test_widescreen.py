"""Widescreen: the `taiko` projection switch and the SWG layout widening."""
import struct

import pytest

from taiko2x6.exe import taiko_exe as T
from taiko2x6.exe import widescreen as WS

QUIET = dict(log=lambda s: None)


def _exe():
    buf = bytearray(0x3A8000 - T.DELTA)
    for va, (old, _new) in list(WS._CODE.items()) + list(WS._RETIRED.items()):
        struct.pack_into("<I", buf, va - T.DELTA, old)
    struct.pack_into("<f", buf, WS._RIGHT_VA - T.DELTA, 640.0)
    for va in WS._ASPECT_VAS:
        struct.pack_into("<I", buf, va - T.DELTA, 0x3FAAAAAA)
    return bytes(buf)


def test_exe_on_off_round_trips():
    stock = _exe()
    on = WS.patch(stock, T.DELTA, **QUIET)
    assert WS.is_on(on, T.DELTA) and not WS.is_on(stock, T.DELTA)
    assert struct.unpack_from("<f", on, WS._RIGHT_VA - T.DELTA)[0] == WS.RIGHT
    assert struct.unpack_from("<f", on, 0x3A63A4 - T.DELTA)[0] == pytest.approx(16 / 9)
    # lui $t6,0xC2D5 loads exactly LEFT
    assert struct.unpack(">f", struct.pack(">I", 0xC2D50000))[0] == WS.LEFT
    assert WS.patch(on, T.DELTA, **QUIET) == on
    assert WS.unpatch(on, T.DELTA, **QUIET) == stock


def test_exe_refuses_other_code():
    b = bytearray(_exe())
    struct.pack_into("<I", b, 0x103164 - T.DELTA, 0x12345678)
    with pytest.raises(WS.WidescreenError):
        WS.patch(bytes(b), T.DELTA, **QUIET)


def _swg(res, bitmaps, shapes, mats):
    """A minimal SWG: header, bitmap table, shapes, matrices.
    shapes: (matrix, bitmap, w, h); mats: (sx, sy, tx, ty)."""
    bmp_off = 0x100
    shp_off = bmp_off + 12 * len(bitmaps)
    mat_off = shp_off + 40 * len(shapes)
    b = bytearray(mat_off + 64 * len(mats))
    b[:4] = b"SWG\0"
    struct.pack_into("<HHII", b, 0x50, *res, mat_off, len(mats))
    struct.pack_into("<II", b, 0x64, bmp_off, len(bitmaps))
    for i, (w, h) in enumerate(bitmaps):
        struct.pack_into("<4H", b, bmp_off + 12 * i, i, 0, w, h)
    for i, (m, bi, w, h) in enumerate(shapes):
        o = shp_off + 40 * i
        struct.pack_into("<5I", b, o, 1, 0, o + 40, m, bi)
        struct.pack_into("<2f", b, o + 32, w, h)
    for i, (sx, sy, tx, ty) in enumerate(mats):
        v = [0.0] * 16
        v[0], v[5], v[10], v[15], v[12], v[13] = sx, sy, 1.0, 1.0, tx, ty
        struct.pack_into("<16f", b, mat_off + 64 * i, *v)
    return bytes(b), mat_off


def _mat(b, mat_off, i):
    m = struct.unpack_from("<16f", b, mat_off + 64 * i)
    return m[0], m[5], m[12], m[13]


def test_background_enlarged_fill_widened_ui_left_alone():
    b, mo = _swg((640, 480), [(640, 480), (8, 8), (640, 40), (256, 256)],
                 [(0, 0, 640, 480), (1, 1, 8, 8), (2, 2, 640, 40), (3, 3, 256, 256)],
                 [(1, 1, -320, -240), (80, 60, -320, -240), (1, 1, -320, -20),
                  (1, 1, -128, -128)])
    w = WS.widen_swg(b, "x.swg")
    assert _mat(w, mo, 0) == pytest.approx((4 / 3, 4 / 3, -426.6667, -320), rel=1e-5)
    assert _mat(w, mo, 1) == pytest.approx((106.6667, 60, -426.6667, -240), rel=1e-5)
    assert _mat(w, mo, 2) == _mat(b, mo, 2)          # a banner, not a background
    assert _mat(w, mo, 3) == _mat(b, mo, 3)
    assert WS.widen_swg(w, "x.swg") == w             # once only
    assert WS.is_swg_widened(w, "x.swg") and not WS.is_swg_widened(b, "x.swg")
    assert WS.widen_swg(w, "x.swg", on=False) == b   # exactly back


def test_small_stage_and_shared_matrix_are_skipped():
    dancer, _ = _swg((128, 128), [(124, 153)], [(0, 0, 124, 153)],
                     [(1, 1, -62, -76.5)])
    assert WS.widen_swg(dancer, "d.swg") == dancer
    # matrix 0 is used by a background and by a small sprite: leave it
    b, _ = _swg((640, 480), [(640, 480), (64, 64)],
                [(0, 0, 640, 480), (0, 1, 64, 64)], [(1, 1, -320, -240)])
    assert WS.widen_swg(b, "x.swg") == b


def test_hand_typed_values_come_back_exactly():
    b, mo = _swg((640, 480), [(640, 480)], [(0, 0, 640, 480)],
                 [(1, 1, -319.65, -239.65)])
    w = WS.widen_swg(b, "x.swg")
    assert w != b and WS.widen_swg(w, "x.swg", on=False) == b


def test_lane_lengthened_from_its_left_end():
    b, mo = _swg((632, 352), [(544, 120), (168, 168)],
                 [(0, 0, 544, 120), (1, 1, 168, 168)],
                 [(1, 1, -272, -60), (1, 1, -84, -84)])
    w = WS.widen_swg(b, "enso_lane_hit.swg")
    sx, sy, tx, ty = _mat(w, mo, 0)
    assert (sx, sy, tx, ty) == pytest.approx((WS.LANE_K, 1, -272 - 6 * (WS.LANE_K - 1), -60))
    assert _mat(w, mo, 1) == _mat(b, mo, 1)
    assert WS.widen_swg(b, "other.swg") == b          # only the lane files
    assert WS.widen_swg(w, "enso_lane_hit.swg", on=False) == b


def test_not_an_swg_is_left_alone():
    assert WS.widen_swg(b"NUT\0" + bytes(200), "a.swg") == b"NUT\0" + bytes(200)
    assert WS.widen_swg(b"SWG\0" + bytes(10), "a.swg") == b"SWG\0" + bytes(10)


def test_widescreen_is_a_boot_switch():
    assert "widescreen" in T.BOOT_PATCHES
    on = T.set_boot_patches(_exe(), {"widescreen": True}, **QUIET)
    assert T.is_widescreen(on)


def test_one_colour_rows_only_widened():
    # a 640x40 title bar on a 480 stage: left alone unless its rows are flat
    b, mo = _swg((640, 480), [(640, 40)], [(0, 0, 640, 40)], [(1, 1, -320, -20)])
    assert WS.widen_swg(b, "x.swg") == b
    flat = lambda i: True  # noqa: E731
    w = WS.widen_swg(b, "x.swg", flat=flat)
    assert _mat(w, mo, 0) == pytest.approx((4 / 3, 1, -426.6667, -20), rel=1e-5)
    assert WS.widen_swg(w, "x.swg", on=False, flat=flat) == b


def test_band_picture_on_an_enso_strip_is_enlarged():
    b, mo = _swg((640, 184), [(640, 120)], [(0, 0, 640, 120)], [(1, 1, -320, -60)])
    w = WS.widen_swg(b, "dance_bg.swg")
    assert _mat(w, mo, 0) == pytest.approx((4 / 3, 4 / 3, -426.6667, -80), rel=1e-5)


def test_scrolling_band_moves_left_half_a_tile():
    bmp_off = 0x100
    rec = 0x100 + 12 * 3
    recs = bytearray()
    for f in range(3):
        recs += struct.pack("<I", 5)
        for m in range(5):
            o = rec + len(recs)
            recs += struct.pack("<4I3I2f", 0, o + 36, m, f, 0, 0, 0, 256.0, 160.0)
    mat_off = rec + len(recs)
    b = bytearray(mat_off + 64 * 5)
    b[:4] = b"SWG\0"
    struct.pack_into("<HHII", b, 0x50, 640, 144, mat_off, 5)
    struct.pack_into("<II", b, 0x64, bmp_off, 3)
    for i in range(3):
        struct.pack_into("<4H", b, bmp_off + 12 * i, i, 0, 256, 160)
    b[rec:mat_off] = recs
    for i in range(5):
        v = [0.0] * 16
        v[0] = v[5] = v[10] = v[15] = 1.0
        v[12], v[13] = -108 + 256 * i, -6
        struct.pack_into("<16f", b, mat_off + 64 * i, *v)
    b = bytes(b)
    w = WS.widen_swg(b, "enso_1p_bg_10.swg")
    assert [_mat(w, mat_off, i)[2] for i in range(5)] == \
        [-108 + 256 * i - 128.03125 for i in range(5)]
    assert WS.widen_swg(w, "enso_1p_bg_10.swg") == w
    assert WS.widen_swg(w, "enso_1p_bg_10.swg", on=False) == b


def test_rainbow_spread_and_its_tiles_widened_mascot_not():
    b, mo = _swg((640, 480), [(176, 104), (256, 256), (296, 180)],
                 [(0, 0, 176, 104), (1, 1, 256, 256), (2, 2, 296, 180)],
                 [(2, 2, -172, -102), (1, 1, -128, -128), (1, 1, -148, -90),
                  (1.5, 1.5, -188, 171)])                 # a timeline placement
    w = WS.widen_swg(b, "scene_change_rainbow.swg")
    h, sh = WS.shapes(w)
    # the width is how many texels are read: it stays, the matrix grows
    assert {s["bmp"]: s["w"] for s in sh} == {0: 176, 1: 256, 2: 296}
    assert _mat(w, mo, 0) == pytest.approx((8 / 3, 2, -229.3333, -102), rel=1e-5)
    assert _mat(w, mo, 1) == _mat(b, mo, 1)             # Don is not stretched
    assert _mat(w, mo, 2) == _mat(b, mo, 2)
    assert _mat(w, mo, 3) == pytest.approx((1.5, 1.5, -250.6667, 171), rel=1e-5)
    assert WS.widen_swg(w, "scene_change_rainbow.swg") == w
    assert WS.widen_swg(w, "scene_change_rainbow.swg", on=False) == b
    old = bytearray(w)                       # an earlier build raised the width
    struct.pack_into("<f", old, mo, 2.0)
    struct.pack_into("<f", old, sh[0]["off"] + 28, WS._f32(176 * WS.K))
    assert WS.widen_swg(bytes(old), "scene_change_rainbow.swg") == w
    assert WS.widen_swg(bytes(old), "scene_change_rainbow.swg", on=False) == b


def _with_timeline(b, nshapes, sprites):
    """`b` (from _swg) with a timeline: characters 0..nshapes-1 are its shapes
    (in order), then one sprite per entry of `sprites`, a list of frames, each
    a list of commands (tuples of ints; a keep's offsets are made by the
    callers from `_cmd_offsets`)."""
    b = bytearray(b)
    shp = [0x100 + 12 * struct.unpack_from("<I", b, 0x68)[0] + 40 * i
           for i in range(nshapes)]
    out = bytearray(b)
    sprite_offs = []
    for frames in sprites:
        table = []
        for cmds in frames:
            table.append((len(out), len(cmds)))
            for c in cmds:
                out += struct.pack(f"<{len(c)}i", *c)
        tab = len(out)
        for q, n in table:
            out += struct.pack("<2I", q, n)
        sprite_offs.append(len(out))
        out += struct.pack("<5I", 1, 0, 0, tab, len(frames))
    chars = len(out)
    for o in shp:
        out += struct.pack("<2I", 0, o)
    for o in sprite_offs:
        out += struct.pack("<2I", 5, o)
    struct.pack_into("<II", out, 0x7c, chars, nshapes + len(sprites))
    return bytes(out)


def test_timeline_read_from_its_commands():
    # frame 0 places the shape (matrix 1), frame 1 moves it (2), frame 2 keeps
    b2, mo = _swg((640, 480), [(64, 32)], [(0, 0, 64, 32)],
                  [(1, 1, -32, -16), (1, 1, 10, 20), (2, 2, 30, 40), (1, 1, 320, 240)])
    base = len(b2)
    p0 = base                                            # frame 0's place
    p1 = base + 20                                       # frame 1's move
    inner = [[(4, 0, 0, -1, 1)], [(2, p0, p1, 2)], [(0, p0, p1, p1)]]
    root = [[(4, 0, 1, -1, 3)]]                          # the sprite, centred
    b2 = _with_timeline(b2, 1, [inner, root])
    from taiko2x6.graphics.swg_timeline import Timeline
    t = Timeline(b2)
    assert t.roots == [2]
    assert [o["mat"] for f in range(3) for o in t.display(1, f)] == [1, 2, 2]
    assert t.placement_mats(2) == {3}
    q = t.quads(1)
    assert q[0][0] == 0 and q[0][1] == pytest.approx((2, 0, 30 + 320 - 64, 0, 2, 40 + 240 - 32))


def test_rainbow_root_placement_stays_at_the_centre():
    b, mo = _swg((640, 480), [(176, 104)], [(0, 0, 176, 104)],
                 [(2, 2, -172, -102), (1, 1, 30, 0), (1, 1, 320, 240)])
    inner = [[(4, 0, 0, -1, 1)]]
    b = _with_timeline(b, 1, [inner, [[(4, 0, 1, -1, 2)]]])
    name = "scene_change_rainbow.swg"
    w = WS.widen_swg(b, name)
    assert _mat(w, mo, 1) == pytest.approx((1, 1, 40, 0))         # inside: spread
    assert _mat(w, mo, 2) == (1, 1, 320, 240)                      # the root: kept
    assert WS.widen_swg(w, name) == w
    assert WS.widen_swg(w, name, on=False) == b
    old = bytearray(w)                                   # an earlier build's
    struct.pack_into("<f", old, mo + 64 * 2 + 48, WS._f32(320 * WS.K))
    assert WS.widen_swg(bytes(old), name) == w
    assert WS.widen_swg(bytes(old), name, on=False) == b


def _parts_file(recs):
    """A small enso_parts.bin: recs are (part, swg, x, y)."""
    swgs = sorted({r[1] for r in recs})
    strings = bytearray(b"\0")
    off = {}
    for t in [r[0] for r in recs] + swgs:
        if t not in off:
            off[t] = len(strings)
            strings += t.encode() + b"\0"
    rec = 64
    names = rec + 36 * len(recs)
    sb = names + 4 * len(swgs)
    h = [0] * 15
    h[2], h[9], h[13], h[14] = len(recs), rec, names, sb
    b = bytearray(sb + len(strings))
    struct.pack_into("<15I", b, 0, *h)
    for k, (part, swg, x, y) in enumerate(recs):
        struct.pack_into("<5I2i2f", b, rec + 36 * k, 8, 0, off[part],
                         swgs.index(swg), 0, x, y, 1.0, 1.0)
    for i, n in enumerate(swgs):
        struct.pack_into("<I", b, names + 4 * i, off[n])
    b[sb:] = strings
    return bytes(b)


def test_enso_parts_laid_out_like_the_wide_arcade_screens():
    b = _parts_file([("1PRE_N", "enso_lane", 104, 109),
                     ("1PONPUDON", "onp_don", 146, 154),
                     ("KANTANGE_JI", "gage_don_e", 261, 8),
                     ("ODORIKYARA01", "dance_x", 60, 436),
                     ("IMODON01", "m_don_imo", 0, 0),
                     ("DONHAIKEI01", "enso_1p_bg_01", 0, -14)])
    on = WS.move_parts(b)
    xs = [p["x"] for p in WS._parts(on)]
    assert xs == [78, 120, 367, -27, 0, -107]
    bg = WS._parts(on)[5]["off"]                       # the scrolling top band
    assert struct.unpack_from("<2f", on, bg + 28) == pytest.approx((4 / 3, 4 / 3))
    assert WS.move_parts(on) == on
    assert WS.move_parts(on, on=False) == b


def test_speech_bubble_with_don_branch_text_at_lane_end_first_build_redone():
    recs = [("1PRE_N", "enso_lane", 104, 109),
            ("1PBUNKIMOJI", "enso_lane_bunki", 104, 109),
            ("FUKIDASHI", "don_1p_fukidashi", -30, -60),
            ("2PFUKIDASHI", "katsu_2p_fukidashi", -30, 240),
            ("BACHIO", "bachio", 416, 218)]
    b = _parts_file(recs)
    on = WS.move_parts(b)
    assert [p["x"] for p in WS._parts(on)] == [78, 210, -56, -56, 416]
    first = _parts_file([("1PRE_N", "enso_lane", 8, 109),        # the first build
                         ("1PBUNKIMOJI", "enso_lane_bunki", 8, 109),
                         ("FUKIDASHI", "don_1p_fukidashi", -30, -60),
                         ("2PFUKIDASHI", "katsu_2p_fukidashi", -30, 240),
                         ("BACHIO", "bachio", 320, 218)])
    assert WS.move_parts(first) == on
    assert WS.move_parts(first, on=False) == b
    assert WS.move_parts(on, on=False) == b


def test_timer_goes_to_the_new_corner_and_back():
    mats = [(1, 1, -40, -40)] + [(1, 1, 0, 0)] * 71 + [(1, 1, 580.05, 42)]
    b, mo = _swg((640, 128), [(80, 80)], [(0, 0, 80, 80)], mats)
    w = WS.widen_swg(b, "time_counter.swg")
    assert _mat(w, mo, 72) == pytest.approx((1, 1, 686.05, 42))
    assert WS.widen_swg(w, "time_counter.swg") == w
    assert WS.widen_swg(w, "time_counter.swg", on=False) == b
    assert WS.widen_swg(b, "other.swg") == b


def test_fill_with_a_hair_of_skew_is_widened():
    b, mo = _swg((640, 480), [(16, 16)], [(0, 0, 16, 16)],
                 [(40.4475708, 30, -323.6, -238.5)])
    b = bytearray(b)
    struct.pack_into("<f", b, mo + 4, -0.19)           # m[1]
    b = bytes(b)
    w = WS.widen_swg(b, "player_entry.swg")
    assert _mat(w, mo, 0)[0] == pytest.approx(40.4475708 * 4 / 3, rel=1e-6)
    assert WS.widen_swg(w, "player_entry.swg", on=False) == b



def _tim2(idx, clut, itype):
    """A one-picture TIM2 like the game's: 80-byte header, 32-bit CLUT."""
    import numpy as np
    h, w = idx.shape
    flat = idx.astype(np.uint8).reshape(-1)
    px = ((flat[1::2] << 4) | (flat[0::2] & 15)).astype(np.uint8).tobytes() \
        if itype == 4 else flat.tobytes()
    head = bytearray(96)
    head[:8] = b"TIM2\x04\x00\x01\x00"
    struct.pack_into("<IIIHH", head, 16, 80 + len(px) + len(clut), len(clut), len(px),
                     80, len(clut) // 4)
    head[16 + 0x11], head[16 + 0x12], head[16 + 0x13] = 1, 3, itype
    struct.pack_into("<HH", head, 16 + 0x14, w, h)
    return bytes(head) + px + clut


def test_floor_carried_on_sideways_and_back_exactly():
    import numpy as np
    from taiko2x6.graphics import tim2
    idx = np.full((192, 640), 2, np.uint8)
    idx[4, 1::3] = 1                                  # a dotted edge
    idx[40:60, 100:200] = 3                           # drawing in the middle
    clut = bytes(range(64))
    nut = _tim2(idx, clut, 4)
    keep = WS.EXTEND["player_entry.swg"][1]
    on = WS.extend_nut(nut, keep, True)
    lay = tim2.first_picture_layout(on)
    assert (lay["width"], lay["height"]) == (WS.EXTEND_W, 152)
    _l, wide, _c = WS._tim_indices(on)
    assert (wide[:, WS._EXT_PAD:WS._EXT_PAD + 640] == idx[:152]).all()
    row = wide[4]
    assert all(row[i] == row[i + 3] for i in range(WS.EXTEND_W - 3))   # pattern kept
    assert WS.extend_nut(on, keep, True) == on
    assert WS.extend_nut(on, keep, False) == nut


def test_8bit_band_becomes_4bit_and_comes_back_8bit():
    import numpy as np
    from taiko2x6.graphics import tim2
    idx = np.full((64, 640), 7, np.uint8)
    idx[10:30, 20:300] = np.arange(280, dtype=np.uint8) % 5 + 9
    pal = np.zeros((256, 4), np.uint8)
    pal[:, 0], pal[:, 3] = np.arange(256), 128
    nut = _tim2(idx, tim2._unswizzle_clut256(pal).tobytes(), 5)
    keep = WS.EXTEND["player_entry.swg"][3]
    on = WS.extend_nut(nut, keep, True)
    lay = tim2.first_picture_layout(on)
    assert (lay["image_type"], lay["width"], lay["clut_size"]) == (4, WS.EXTEND_W, 64)
    a = tim2.decode_tim2(nut)[0][2]
    assert (tim2.decode_tim2(on)[0][2][:, WS._EXT_PAD:WS._EXT_PAD + 640] == a).all()
    off = WS.extend_nut(on, keep, False)
    assert tim2.first_picture_layout(off)["image_type"] == 5
    assert (tim2.decode_tim2(off)[0][2] == a).all()
    assert WS.extend_nut(off, keep, True) == on


def test_extended_shapes_widened_and_back():
    b, mo = _swg((640, 480), [(16, 16), (640, 192), (16, 16), (640, 64)],
                 [(0, 0, 16, 16), (1, 1, 640, 192), (3, 3, 640, 64)],
                 [(1, 1, 0, 0), (1, 1, -320, 48), (1, 1, 0, 0), (1, 1, -319.65, -31.65)])
    w = WS._extend_swg(b, "player_entry.swg", True)
    h, sh = WS.shapes(w)
    assert {(s["bmp"], s["w"], s["h"]) for s in sh if s["bmp"] in (1, 3)} == {
        (1, WS.EXTEND_W, 152), (3, WS.EXTEND_W, 64)}
    assert _mat(w, mo, 1)[2] == -448
    assert WS._extend_swg(w, "player_entry.swg", True) == w
    assert WS._extend_swg(w, "player_entry.swg", False) == b
    assert WS._extend_swg(b, "other.swg", True) == b


def test_ranking_town_strip_repeats_inside_its_outline():
    import numpy as np
    from taiko2x6.graphics import tim2
    sp = WS.Ext(480, 152, 152, 4, 80, 91, 4)
    idx = np.full((152, 480), 2, np.uint8)
    idx[:, :4] = idx[:, -4:] = 1                      # an outline at both edges
    idx[20:60, 4::91] = 3                             # a post every 91 columns
    on = WS.extend_nut(_tim2(idx, bytes(range(64)), 4), sp, True)
    lay = tim2.first_picture_layout(on)
    assert (lay["width"], lay["height"]) == (640, 152)
    _l, wide, _c = WS._tim_indices(on)
    assert 1 not in wide                              # the outline is not repeated
    assert (wide[:, 80 + 4:80 + 476] == idx[:, 4:476]).all()
    assert all((wide[30, x] == 3) == (x % 91 == (80 + 4) % 91) for x in range(640))
    assert WS.extend_nut(on, sp, True) == on
    assert WS.extend_nut(WS.extend_nut(on, sp, False), sp, True) == on
    cols = WS._ext_cols(WS.Ext(480, 272, 272, 5, 80, (40, 3), 6))
    assert cols[0:80] == [6 + (x - 6) % 40 for x in range(-80, 0)]
    assert cols[-80:] == [471 + (x - 471) % 3 for x in range(480, 560)]


def test_tutorial_scene_enlarged_and_lane_lengthened():
    scene = WS.ENLARGE["tutorial.swg"][0]
    bitmaps = [(64, 64)] * scene + [(640, 184), (544, 120)]
    b, mo = _swg((640, 480), bitmaps,
                 [(0, scene, 640, 184), (1, scene + 1, 544, 120), (2, 0, 64, 64)],
                 [(1, 1, -320, -92), (1, 1, -272, -60), (1, 1, -32, -32)])
    w = WS.widen_swg(b, "tutorial.swg")
    assert _mat(w, mo, 0) == pytest.approx((4 / 3, 4 / 3, -426.6667, -122.6667), rel=1e-5)
    assert _mat(w, mo, 1) == pytest.approx((WS.LANE_K, 1, -272 - 6 * (WS.LANE_K - 1), -60))
    assert _mat(w, mo, 2) == _mat(b, mo, 2)
    assert WS.widen_swg(w, "tutorial.swg") == w
    assert WS.widen_swg(w, "tutorial.swg", False) == b
    assert WS.widen_swg(b, "tutorial.swg", False) == b
    assert WS.widen_swg(b, "other.swg") == b                 # only that layout


def test_course_select_timer_disc_follows_the_timer():
    b, mo = _swg((640, 480), [(80, 80)] * 4, [(3, 3, 80, 80)],
                 [(1, 1, 0, 0)] * 3 + [(1, 1, 540, 2)])
    w = WS.widen_swg(b, "course_select.swg")
    assert _mat(w, mo, 3) == pytest.approx((1, 1, 646, 2))
    assert WS.widen_swg(w, "course_select.swg") == w
    assert WS.widen_swg(w, "course_select.swg", False) == b


def test_gradient_strip_dithered_after_it_is_carried_on():
    import numpy as np
    from taiko2x6.graphics import tim2
    sp = WS.Ext(480, 64, 64, 5, 80, 91, 0, True)
    idx = (np.arange(64, dtype=np.uint8)[:, None] * 3 + 10).repeat(480, 1)   # a gradient
    pal = np.zeros((256, 4), np.uint8)
    pal[:, 1], pal[:, 3] = np.arange(256), 128
    on = WS.extend_nut(_tim2(idx, tim2._unswizzle_clut256(pal).tobytes(), 5), sp, True)
    lay = tim2.first_picture_layout(on)
    assert (lay["image_type"], lay["width"]) == (4, 640)
    a = tim2.decode_tim2(on)[0][2].astype(int)
    # one dither over the whole width: every 8 columns have the same tone
    means = a[:, :, 1].mean(0).reshape(-1, 8).mean(1)
    assert means.max() - means.min() < 0.5
    assert WS.extend_nut(on, sp, True) == on
    assert WS.Ext(480, 1, 1, 4).dither is False


def test_announce_sky_strip_widened_sideways_about_its_centre():
    bmps = [(16, 16)] * 24 + [(16, 480)]
    b, mo = _swg((640, 480), bmps, [(0, 24, 16, 480), (1, 0, 16, 16)],
                 [(1, 1, -7.65, -240), (1, 1, -8, -8)])
    name = "announce_new_song.swg"
    w = WS.widen_swg(b, name, True)
    sx, sy, tx, ty = _mat(w, mo, 0)[:4]
    assert (sx, sy, ty) == (WS._f32(WS.K), 1.0, -240) and abs(tx + 7.65 * WS.K) < 1e-4
    assert _mat(w, mo, 1)[:4] == (1, 1, -8, -8)          # the others stay
    assert WS.widen_swg(w, name, True) == w
    assert WS.widen_swg(w, name, False) == b
    assert WS.widen_swg(b, "other.swg", True) == b


def test_mask_quads_cover_the_wide_screen():
    stock = _exe()
    on = WS.patch(stock, T.DELTA, **QUIET)
    w = lambda d, va: struct.unpack_from("<I", d, va - T.DELTA)[0]  # noqa: E731
    f = lambda d, va: struct.unpack_from("<f", d, va - T.DELTA)[0]  # noqa: E731
    assert f(on, 0x003A54B8) * 8 == 853.0                 # the mask clear's width
    for base in (0x0021C6E8, 0x0021C7CC):                # copy aside / back
        assert w(on, base + 0x08) == 0xAFA30000            # position x from $v1
        assert w(on, base + 0x04) == 0x3C03C2D5            # $v1 = -106.5
    mult = struct.unpack("<f", struct.pack("<I", 0x3FAA999A))[0]
    assert 640 * mult == pytest.approx(853, abs=0.01)
    assert f(on, 0x003A54C8) == 640.0 and f(on, 0x003A54D8) == 640.0   # uv kept
    assert WS.patch(on, T.DELTA, **QUIET) == on
    assert WS.unpatch(on, T.DELTA, **QUIET) == stock


def test_mask_quads_of_the_earlier_build_are_redone():
    stock = _exe()
    old = bytearray(stock)
    for va, word in [(0x0021C708, 0x3C03C2D5), (0x0021C710, 0x25ED0004),
                     (0x0021C734, 0xAFA30010), (0x003A54C8, 0x44554000),
                     (0x0021C7EC, 0x3C03C2D5), (0x0021C7F4, 0x25ED0004),
                     (0x0021C818, 0xAFA30010), (0x003A54D8, 0x44554000)]:
        struct.pack_into("<I", old, va - T.DELTA, word)
    old = bytes(old)
    assert WS.patch(old, T.DELTA, **QUIET) == WS.patch(stock, T.DELTA, **QUIET)
    assert WS.unpatch(old, T.DELTA, **QUIET) == stock


def test_song_title_bar_reaches_the_left_edge_right_end_kept():
    b, mo = _swg((640, 32), [(640, 32), (144, 32)],
                 [(0, 0, 640, 32), (1, 1, 144, 32)],
                 [(1, 1.125, 0, -2), (1, 1, -72, -16)])
    name = "enso_kyokumei_ac.swg"
    w = WS.widen_swg(b, name, True)
    sx, sy, tx, ty = _mat(w, mo, 0)[:4]
    assert (sx, sy, tx, ty) == (43 / 32, 1.125, -220, -2)
    assert tx + 640 * sx == 640                          # right end where it was
    assert _mat(w, mo, 1)[:4] == (1, 1, -72, -16)
    assert WS.widen_swg(w, name, True) == w
    assert WS.widen_swg(w, name, False) == b


def test_zoomed_out_sky_enlarged_past_4_3_and_back():
    b, mo = _swg((640, 480), [(16, 16)] * 6 + [(640, 480)], [(0, 6, 640, 480)],
                 [(1, 1, -320, -240)])
    name = "course_select.swg"
    w = WS.widen_swg(b, name, True)
    assert _mat(w, mo, 0)[:4] == (1.625, 1.625, -520, -390)
    assert WS.widen_swg(w, name, True) == w
    assert WS.widen_swg(w, name, False) == b
    old = WS.widen_swg(b, "other.swg", True)               # an earlier build's 4/3
    assert _mat(old, mo, 0)[0] == WS._f32(WS.K)
    assert WS.widen_swg(old, name, True) == w
    assert WS.widen_swg(old, name, False) == b


def test_timeline_row_moved_with_the_lane_and_back(monkeypatch):
    b, mo = _swg((640, 480), [(64, 32), (8, 8)], [(0, 0, 64, 32), (1, 1, 8, 8)],
                 [(1, 1, -32, -16), (1, 1, -4, -4), (1, 1, 146.5, 225),
                  (1, 1, 1.9, 237), (1, 1, 320, 240)])
    base = len(b)
    root = [[(4, 0, 0, -1, 2), (4, 1, 1, -1, 4)],         # the row, something else
            [(2, base, base + 40, 3), (0, base + 20, base + 20, base + 20)]]
    b = _with_timeline(b, 2, [root])
    monkeypatch.setitem(WS.TL_SHIFT, "row.swg", ((0,), -26, (2, 146.5)))
    w = WS.widen_swg(b, "row.swg")
    assert _mat(w, mo, 2)[2] == 120.5 and _mat(w, mo, 3)[2] == pytest.approx(-24.1)
    assert _mat(w, mo, 4) == _mat(b, mo, 4)                 # another depth's
    assert WS.widen_swg(w, "row.swg") == w
    assert WS.widen_swg(w, "row.swg", on=False) == b        # 1.9 exactly again


def test_one_colour_per_row_sky_stretched_past_both_edges(monkeypatch):
    b, mo = _swg((640, 184), [(8, 96)], [(0, 0, 8, 96)], [(1, 1, -3.6, -91.65)])
    monkeypatch.setitem(WS.STRETCH_X, "sky.swg", {0: 3 / 2})
    w = WS.widen_swg(b, "sky.swg")
    assert _mat(w, mo, 0) == pytest.approx((1.5, 1, -5.4, -91.65))
    assert WS.widen_swg(w, "sky.swg") == w
    assert WS.widen_swg(w, "sky.swg", on=False) == b


def test_full_width_placements_enlarged_about_the_stage_centre(monkeypatch):
    b, mo = _swg((640, 184), [(640, 184), (16, 16)], [(0, 0, 640, 184), (0, 1, 16, 16)],
                 [(1, 1, -319.65, -91.65), (1, 1, 319.65, 91.65), (1, 1, 320, 0),
                  (1, 1, 100, 50)])
    root = [[(4, 0, 0, -1, 1), (4, 1, 0, -1, 2), (4, 2, 0, -1, 3)]]
    b = _with_timeline(b, 2, [root])
    monkeypatch.setitem(WS.TL_ENLARGE, "bg.swg", ((0, 1), (1, 1.0)))
    w = WS.widen_swg(b, "bg.swg")
    assert _mat(w, mo, 1) == pytest.approx((4 / 3, 4 / 3, 319.5333, 91.5333), rel=1e-5)
    assert _mat(w, mo, 2) == pytest.approx((4 / 3, 4 / 3, 320, -30.6667), rel=1e-5)
    assert _mat(w, mo, 3) == _mat(b, mo, 3)                  # another depth's
    assert _mat(w, mo, 0) == _mat(b, mo, 0)                  # the shared shape's own
    assert WS.widen_swg(w, "bg.swg") == w
    assert WS.widen_swg(w, "bg.swg", on=False) == b          # 0 exactly again


def test_notes_slide_in_from_past_the_new_edge(monkeypatch):
    b, mo = _swg((640, 480), [(64, 64)], [(0, 0, 64, 64)],
                 [(1, 1, -32, -32), (1, 1, 540, 0), (1, 1, -91, 0), (1, 1, 147, 224)])
    base = len(b)
    notes = [[(4, 0, 0, -1, 1)], [(2, base, base + 20, 2)]]   # 540, then past the mark
    b = _with_timeline(b, 1, [notes, [[(4, 0, 1, -1, 3)]]])
    monkeypatch.setitem(WS.TL_SPREAD, "notes.swg", ((0,), (1, 540.0)))
    w = WS.widen_swg(b, "notes.swg")
    assert _mat(w, mo, 1)[2] == 720 and _mat(w, mo, 2)[2] == -91
    assert _mat(w, mo, 3) == _mat(b, mo, 3)                  # the root's placement
    assert WS.widen_swg(w, "notes.swg") == w
    assert WS.widen_swg(w, "notes.swg", on=False) == b


def test_ground_enlarged_downwards_with_its_top_kept(monkeypatch):
    b, mo = _swg((640, 480), [(640, 216)], [(0, 0, 640, 216)], [(1, 1, -320, -108)])
    monkeypatch.setitem(WS.GROUND, "g.swg", (0,))
    w = WS.widen_swg(b, "g.swg")
    assert _mat(w, mo, 0) == pytest.approx((4 / 3, 4 / 3, -426.6667, -108), rel=1e-5)
    assert WS.widen_swg(w, "g.swg") == w
    assert WS.widen_swg(w, "g.swg", on=False) == b


def test_drum_at_the_left_edge_by_an_earlier_build_moved_to_green():
    recs = [("1PRE_N", "enso_lane", 104, 109),
            ("1PBUNKIMOJI", "enso_lane_bunki", 104, 109),
            ("FUKIDASHI", "don_1p_fukidashi", -30, -60),
            ("BACHIO", "bachio", 416, 218)]
    b = _parts_file(recs)
    old = _parts_file([("1PRE_N", "enso_lane", 8, 109),
                       ("1PBUNKIMOJI", "enso_lane_bunki", 210, 109),
                       ("FUKIDASHI", "don_1p_fukidashi", -126, -60),
                       ("BACHIO", "bachio", 416, 218)])
    on = WS.move_parts(b)
    assert WS.move_parts(old) == on
    assert WS.move_parts(old, on=False) == b


def test_timeline_row_at_an_earlier_builds_shift_moved_again(monkeypatch):
    b, mo = _swg((640, 480), [(64, 32)], [(0, 0, 64, 32)],
                 [(1, 1, -32, -16), (1, 1, 146.5, 225)])
    b = _with_timeline(b, 1, [[[(4, 0, 0, -1, 1)]]])
    monkeypatch.setitem(WS.TL_SHIFT, "row.swg", ((0,), -26, (1, 146.5)))
    w = WS.widen_swg(b, "row.swg")
    old = bytearray(b)
    struct.pack_into("<f", old, mo + 64 + 48, 50.5)
    assert WS.widen_swg(bytes(old), "row.swg") == w
    assert WS.widen_swg(bytes(old), "row.swg", on=False) == b


def test_drum_panel_stretched_to_the_left_edge():
    b, mo = _swg((128, 128), [(128, 128), (128, 128)], [(1, 0, 128, 128), (0, 1, 128, 128)],
                 [(1, 1, 1, 0), (1, 1, 0, 0)])
    w = WS.widen_swg(b, "enso_1p_taiko.swg")
    sx, _sy, tx, _ty = _mat(w, mo, 0)
    assert tx == -70 and tx + sx * 119 == pytest.approx(120)   # bitmap column 119 stays at 120
    assert _mat(w, mo, 1) == _mat(b, mo, 1)                 # the drum itself
    assert WS.widen_swg(w, "enso_1p_taiko.swg") == w
    assert WS.widen_swg(w, "enso_1p_taiko.swg", on=False) == b


def test_game_over_curtain_stripes_span_the_wide_screen():
    # bitmaps 10/21/22/23 share matrix 0 (-322 stock); bitmap 0 is apart
    bm = [(128, 128)] * 24
    shapes = [(1, 0, 128, 128)] + [(0, i, 128, 128) for i in (10, 21, 22, 23)]
    b, mo = _swg((128, 128), bm, shapes, [(1, 1, -322, -124), (1, 1, -52, -76)])
    name = "gameover_curtain.swg"
    w = WS.widen_swg(b, name)
    sx, _sy, tx, _ty = _mat(w, mo, 0)
    left = 3 + 2 * (sx * 318 + tx)          # the resting stripes' visible columns
    right = 3 + 2 * (sx * 636.25 + tx)
    assert left <= -106.5 and right >= 746.5
    assert _mat(w, mo, 1) == _mat(b, mo, 1)
    assert WS.widen_swg(w, name) == w
    assert WS.widen_swg(w, name, on=False) == b


def test_rainbow_lane_strip_spans_the_frame_where_the_play_screen_has_it():
    name = "scene_change_rainbow.swg"
    spec = WS.EXTEND[name][13]
    assert spec.dx == WS.PARTS_LEFT
    assert 0 - spec.pads[0] + spec.dx <= -106.5 and 640 + spec.pads[1] + spec.dx >= 746.5
    bms = [(64, 64)] + [(8, 8)] * 12 + [(640, 128)] + [(8, 8)] * 15 + [(640, 128)]
    b, mo = _swg((640, 480), bms, [(0, 13, 640, 128), (0, 29, 640, 128)],
                 [(1, 1, -320, -64)])
    w = WS._extend_swg(b, name, True)
    assert _mat(w, mo, 0) == (1, 1, -320 - 96 - 26, -64)    # shared: moved once
    assert {s["w"] for s in WS.shapes(w)[1]} == {896}
    assert WS._extend_swg(w, name, True) == w
    assert WS._extend_swg(w, name, False) == b


def test_whole_picture_is_not_stretched_by_the_sky_rule_of_its_name():
    b, mo = _swg((640, 480), [(640, 480)], [(0, 0, 640, 480)], [(1, 1, -320, -240)])
    w = WS.widen_swg(b, "title_attract.swg")
    sx, sy = _mat(w, mo, 0)[:2]
    assert sx == sy == pytest.approx(4 / 3)
