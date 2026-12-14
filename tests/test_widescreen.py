"""Widescreen: the `taiko` projection switch and the SWG layout widening."""
import struct

import pytest

from taiko2x6.exe import taiko_exe as T
from taiko2x6.exe import widescreen as WS

QUIET = dict(log=lambda s: None)


def _exe():
    buf = bytearray(0x3A8000 - T.DELTA)
    for va, (old, _new) in WS._CODE.items():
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
    assert (sx, sy, tx, ty) == (pytest.approx(1.2), 1, -272, -60)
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


def test_rainbow_tiles_widened_mascot_not():
    b, mo = _swg((640, 480), [(256, 256), (296, 180)],
                 [(0, 0, 256, 256), (1, 1, 296, 180)],
                 [(1, 1, -128, -128), (1, 1, -148, -90)])
    w = WS.widen_swg(b, "scene_change_rainbow.swg")
    assert _mat(w, mo, 0) == pytest.approx((4 / 3, 1, -170.6667, -128), rel=1e-5)
    assert _mat(w, mo, 1) == _mat(b, mo, 1)
    assert WS.widen_swg(w, "scene_change_rainbow.swg", on=False) == b
