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
}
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
    return all(_word(dec, va, delta) == new for va, (_old, new) in _CODE.items())


def _check(dec, delta):
    for va, (old, new) in _CODE.items():
        if _word(dec, va, delta) not in (old, new):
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
    b[_RIGHT_VA - delta:_RIGHT_VA - delta + 4] = _FRIGHT
    for va in _ASPECT_VAS:
        b[va - delta:va - delta + 4] = _A169
    log(f'{0x103160:08X}  2D projection 0..640 -> {LEFT}..{RIGHT}; '
        f'3D aspect 4:3 -> 16:9')
    return bytes(b)


def unpatch(dec: bytes, delta: int, log=print) -> bytes:
    _check(dec, delta)
    b = bytearray(dec)
    for va, (old, _new) in _CODE.items():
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
LANE_K = 1.2             # lane right end: 640 -> 748.8 (the new edge is 746.5)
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


def _undo(v: float) -> float | None:
    """The float32 that `_f32(x * K)` turned into `v`. Several can; the stock
    files were typed in by hand, so the one with the fewest digits wins."""
    c = _f32(v / K)
    bits = struct.unpack('<i', struct.pack('<f', c))[0]
    cands = []
    for d in range(-3, 4):
        x = struct.unpack('<f', struct.pack('<i', bits + d))[0]
        if _f32(x * K) == v:
            cands.append((_digits(x), abs(d), x))
    return min(cands)[2] if cands else None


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
    """(header, [shape]) where a shape is a dict: off, mat, bmp, w, h, bw, bh."""
    h = _header(b)
    if h is None:
        return None, []
    bm = [struct.unpack_from('<4H', b, h['bmp'] + 12 * i)[2:4]
          for i in range(h['nbmp'])]
    out, o = [], h['bmp'] + 12 * h['nbmp']
    while o + 40 <= h['mat']:
        a = struct.unpack_from('<5I', b, o)
        if (a[0] == 1 and a[1] == 0 and a[2] == o + 40 and a[3] < h['nmat']
                and a[4] < h['nbmp']):
            w, hh = struct.unpack_from('<2f', b, o + 32)
            bw, bh = bm[a[4]]
            out.append(dict(off=o, mat=a[3], bmp=a[4], w=w, h=hh, bw=bw, bh=bh))
            o += 40
        else:
            o += 4
    return h, out


def _mat_off(h, i):
    return h['mat'] + 64 * i


def _mvals(b, h, i):
    m = struct.unpack_from('<16f', b, _mat_off(h, i))
    return m[0], m[5], m[12], m[13], m[1], m[4]


def _bg_kind(h, s, sx, sy, tx, ty):
    """'fill' / 'image' for a layer that fills the stage width, else None."""
    rw, rh = h['res']
    if rw < 600:
        return None                     # a dancer or a mascot, not a screen
    W, H = s['w'] * sx, s['h'] * sy
    if not (0.95 * rw <= W <= 1.1 * rw and H >= 0.9 * rh):
        return None
    if abs(tx + W / 2) > 12:
        return None
    return 'fill' if min(s['bw'], s['bh']) <= FILL_MAX else 'image'


def _plan(b: bytes, name: str, on: bool):
    """{matrix index: new (sx, sy, tx, ty)} to widen (on) or undo (off)."""
    h, sh = shapes(b)
    if h is None:
        return None, {}
    by_mat = {}
    for s in sh:
        by_mat.setdefault(s['mat'], []).append(s)
    plan = {}
    lane = name.startswith('enso_lane')
    for mi, ss in by_mat.items():
        sx, sy, tx, ty, r1, r2 = _mvals(b, h, mi)
        if r1 or r2:
            continue                                   # rotated
        if lane and all((s['bw'], s['bh']) == LANE_BITMAP for s in ss):
            if on and sx == 1.0:
                plan[mi] = (_f32(LANE_K), sy, tx, ty)
            elif not on and sx == _f32(LANE_K):
                plan[mi] = (1.0, sy, tx, ty)
            continue
        if on:
            kinds = {_bg_kind(h, s, sx, sy, tx, ty) for s in ss}
            if kinds == {'fill'}:
                plan[mi] = (_f32(sx * K), sy, _f32(tx * K), ty)
            elif kinds == {'image'}:
                plan[mi] = (_f32(sx * K), _f32(sy * K), _f32(tx * K), _f32(ty * K))
        else:
            # undo only what `on` would have produced from the result
            for kind in ('fill', 'image'):
                ux, utx = _undo(sx), _undo(tx)
                uy, uty = (sy, ty) if kind == 'fill' else (_undo(sy), _undo(ty))
                if None in (ux, uy, utx, uty):
                    continue
                if {_bg_kind(h, s, ux, uy, utx, uty) for s in ss} == {kind}:
                    plan[mi] = (ux, uy, utx, uty)
                    break
    return h, plan


def widen_swg(b: bytes, name: str, on: bool = True) -> bytes:
    """`b` widened for 16:9 (on) or put back (off); unchanged if nothing applies."""
    h, plan = _plan(b, name, on)
    if not plan:
        return b
    out = bytearray(b)
    for mi, (sx, sy, tx, ty) in plan.items():
        o = _mat_off(h, mi)
        struct.pack_into('<f', out, o, sx)
        struct.pack_into('<f', out, o + 20, sy)
        struct.pack_into('<2f', out, o + 48, tx, ty)
    return bytes(out)


def is_swg_widened(b: bytes, name: str) -> bool:
    return bool(_plan(b, name, False)[1])


def widen_archive(archive, on: bool = True, log=print) -> int:
    """Stage every SWG of `archive` widened (or put back). Returns files changed."""
    n = 0
    for g in archive.layout.groups:
        for e in archive.layout.files_for_group(g):
            if not e['name'].endswith('.swg'):
                continue
            data = archive.read_file(g, e)
            new = widen_swg(data, e['name'], on)
            if new != data:
                archive.stage_replace(g['index'], e['index'], new)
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
                    if e['name'].endswith('.swg'):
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
