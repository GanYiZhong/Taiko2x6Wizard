"""The animation timeline of an SWG layout: its characters, its sprites and
the commands each sprite frame runs, decoded from the archive data (all 1015
SWG files of Taiko 14 parse with these command lengths, every frame ending
where the next begins).

Header words used here (offsets from the file start):
  0x54/0x58  matrix table, count (64 bytes each, column major 4x4)
  0x5c/0x60  colour transforms, count (32 bytes: multiply rgba, add rgba)
  0x7c/0x80  character table, count: (kind, offset) pairs; kind 0 is a
             shape (u32 count, then 36-byte records: 0, end, matrix, bitmap,
             3 words, width, height), kind 5 a sprite, kind 4 a sound
A sprite is 5 words: layers, labels, ?, frame table, frame count; a frame is
(commands offset, command count). Commands, by their first word:
  4  place      depth, character, name (-1 none), matrix            20 bytes
  5  place      depth, character, name, matrix, colour              24
  0  keep       place command, matrix command, colour command       16
  1  recolour   place command, matrix command, colour               16
  2  move       place command, itself, matrix                       16
  3  move+col   place command, matrix, colour                       16
  6  action     script offset                                        8
  7  ?          depth, ?, offset                                    16
  8  sound      character                                            8
  9..13         (mask begin/end and the like: they follow an object)   4
An object not named in a frame is not drawn in it.
"""
from __future__ import annotations

import struct

_LEN = {0: 16, 1: 16, 2: 16, 3: 16, 4: 20, 5: 24, 6: 8, 7: 16, 8: 8}
SHAPE, SOUND, SPRITE = 0, 4, 5


def _u(b, o):
    return struct.unpack_from('<I', b, o)[0]


def op_len(op: int) -> int:
    if op in _LEN:
        return _LEN[op]
    if 9 <= op <= 13:
        return 4
    raise ValueError(f'unknown SWG command {op}')


def command(b: bytes, off: int) -> tuple:
    return struct.unpack_from(f'<{op_len(_u(b, off)) // 4}i', b, off)


class Timeline:
    def __init__(self, b: bytes):
        self.b = b
        tab, n = _u(b, 0x7c), _u(b, 0x80)
        self.chars = [struct.unpack_from('<2I', b, tab + 8 * i) for i in range(n)]
        self.mat_off, self.nmat = _u(b, 0x54), _u(b, 0x58)
        self.col_off, self.ncol = _u(b, 0x5c), _u(b, 0x60)
        self.frames = {}                  # sprite char -> [[(offset, command)]]
        self.frame_of = {}                # (sprite, command offset) -> frame
        for i, (kind, p) in enumerate(self.chars):
            if kind != SPRITE:
                continue
            ft, nf = _u(b, p + 12), _u(b, p + 16)
            fr = []
            for f in range(nf):
                q, c = struct.unpack_from('<2I', b, ft + 8 * f)
                cmds = []
                for _ in range(c):
                    cm = command(b, q)
                    cmds.append((q, cm))
                    self.frame_of[(i, q)] = f
                    q += op_len(cm[0])
                fr.append(cmds)
            self.frames[i] = fr
        placed = {cm[2] for fr in self.frames.values() for f in fr
                  for _q, cm in f if cm[0] in (4, 5)}
        self.roots = [i for i in self.frames if i not in placed]

    def display(self, sprite: int, frame: int) -> list[dict]:
        """The objects sprite `sprite` shows in `frame`: dicts of depth, char,
        name, mat, col (-1: none), place (the place command's offset) and
        flags (the 4-byte commands that follow it)."""
        fr = self.frames[sprite]
        out = []
        for q, cm in fr[min(frame, len(fr) - 1)]:
            op = cm[0]
            if op in (4, 5):
                out.append(dict(depth=cm[1], char=cm[2], name=cm[3], mat=cm[4],
                                col=cm[5] if op == 5 else -1, place=q, flags=[]))
            elif op in (0, 1, 2, 3):
                pl = command(self.b, cm[1])
                o = dict(depth=pl[1], char=pl[2], name=pl[3], mat=pl[4],
                         col=pl[5] if pl[0] == 5 else -1, place=cm[1], flags=[])
                if op in (0, 1):
                    mc = command(self.b, cm[2])
                    if mc[0] == 2:
                        o['mat'] = mc[3]
                    elif mc[0] == 3:
                        o['mat'] = mc[2]
                if op == 0:
                    cc = command(self.b, cm[3])
                    if cc[0] in (1, 3):
                        o['col'] = cc[3]
                elif op in (1, 3):
                    o['col'] = cm[3]
                if op == 2:
                    o['mat'] = cm[3]
                elif op == 3:
                    o['mat'] = cm[2]
                out.append(o)
            elif 9 <= op <= 13 and out:
                out[-1]['flags'].append(op)
        return out

    def placement_mats(self, sprite: int) -> set[int]:
        """Every matrix sprite `sprite` places or moves its objects with."""
        mats = set()
        for f in range(len(self.frames[sprite])):
            mats |= {o['mat'] for o in self.display(sprite, f)}
        return mats

    def matrix(self, i: int):
        m = struct.unpack_from('<16f', self.b, self.mat_off + 64 * i)
        return (m[0], m[4], m[12], m[1], m[5], m[13])     # a b tx c d ty

    def colour(self, i: int):
        if i < 0:
            return (1.0, 1.0, 1.0, 1.0), (0.0, 0.0, 0.0, 0.0)
        v = struct.unpack_from('<8f', self.b, self.col_off + 32 * i)
        return v[:4], v[4:]

    def shape(self, char: int) -> list[tuple]:
        """(bitmap, matrix, width, height) of each piece of shape `char`."""
        p = self.chars[char][1]
        out = []
        for k in range(_u(self.b, p)):
            o = p + 4 + 36 * k
            _z, _end, m, bm = struct.unpack_from('<4I', self.b, o)
            w, h = struct.unpack_from('<2f', self.b, o + 28)
            out.append((bm, m, w, h))
        return out

    def quads(self, frame: int, sprite: int | None = None, _t=None, _c=None,
              _depth=0) -> list[tuple]:
        """What is drawn `frame` frames after `sprite` (the root) appears:
        (bitmap, affine (a b tx c d ty), width, height, (mul, add), flags), back
        to front. Children play from when they are placed and loop; actions
        (stop, goto) are not run."""
        sprite = self.roots[0] if sprite is None else sprite
        t = _t or (1.0, 0.0, 0.0, 0.0, 1.0, 0.0)
        c = _c or ((1.0,) * 4, (0.0,) * 4)
        n = len(self.frames[sprite])
        out = []
        for o in self.display(sprite, frame % n):
            t2 = _mul(t, self.matrix(o['mat']))
            m, a = self.colour(o['col'])
            c2 = (tuple(x * y for x, y in zip(c[0], m)),
                  tuple(x * y + z for x, y, z in zip(c[1], m, a)))
            kind = self.chars[o['char']][0]
            if kind == SHAPE:
                for bm, sm, w, h in self.shape(o['char']):
                    out.append((bm, _mul(t2, self.matrix(sm)), w, h, c2, o['flags']))
            elif kind == SPRITE and _depth < 16:
                f0 = self.frame_of.get((sprite, o['place']), 0) if n > 1 else 0
                out += self.quads(max(0, frame - f0), o['char'], t2, c2, _depth + 1)
        return out


def _mul(p, q):
    a, b, tx, c, d, ty = p
    e, f, ux, g, h, uy = q
    return (a * e + b * g, a * f + b * h, a * ux + b * uy + tx,
            c * e + d * g, c * f + d * h, c * ux + d * uy + ty)


def render(quads, bitmaps: dict, size=(853, 480), origin=(106.5, 0.0),
           background=(0, 0, 0, 255)):
    """A PIL picture of `quads` (from Timeline.quads) drawn with `bitmaps`
    ({index: RGBA array}); game x = -origin[0] at the left edge. Masks are
    drawn like any other piece."""
    import numpy as np
    from PIL import Image
    img = Image.new('RGBA', size, background)
    for bm, (a, b, tx, c, d, ty), w, h, (mul, add), _fl in quads:
        if bm not in bitmaps or w <= 0 or h <= 0:
            continue
        px = Image.fromarray(bitmaps[bm])
        if px.size != (round(w), round(h)):
            px = px.resize((max(1, round(w)), max(1, round(h))))
        arr = np.asarray(px, dtype=np.float32) / 255
        arr = np.clip(arr * np.array(mul) + np.array(add), 0, 1)
        if arr[..., 3].max() <= 0:
            continue
        px = Image.fromarray((arr * 255).astype(np.uint8))
        det = a * d - b * c
        if abs(det) < 1e-9:
            continue
        tx, ty = tx + origin[0], ty + origin[1]
        inv = (d / det, -b / det, (b * ty - d * tx) / det,
               -c / det, a / det, (c * tx - a * ty) / det)
        img.alpha_composite(px.transform(size, Image.AFFINE, inv,
                                         resample=Image.BILINEAR))
    return img
