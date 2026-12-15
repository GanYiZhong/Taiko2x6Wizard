"""song_tables: relocating Taiko 14's per-song record tables (synthetic image)."""
import hashlib
import struct

import pytest

from taiko2x6.exe import song_tables as S

SIZE = 0x2A8600 + 0x1000          # covers every site and the cave


def _w(buf, va):
    return struct.unpack_from("<I", buf, va - S.DELTA)[0]


def _put(buf, va, word):
    struct.pack_into("<I", buf, va - S.DELTA, word)


def _stock(monkeypatch):
    """An image holding the stock instruction at every site the patch reads."""
    buf = bytearray(SIZE)
    for va, w in S.IMM_SITES + S.BOUND_SITES:
        _put(buf, va, w)
    for (cva, cw), (bva, bw) in (S.SORT_VECTOR, S.RANK_VECTOR):
        _put(buf, cva, cw)
        _put(buf, bva, bw)
    for va, w, _ in S.RANK_SITES:
        _put(buf, va, w)
    lo, hi = S.RANK_FUNC
    _put(buf, lo, 0x27BDFC50)                 # addiu sp,sp,-0x3B0
    _put(buf, lo + 4, 0xFFBF03A0)             # sd ra,0x3A0(sp)
    _put(buf, lo + 8, 0x27B50350)             # addiu s5,sp,0x350
    _put(buf, lo + 12, 0xAFAA0360)            # sw t2,0x360(sp)
    _put(buf, lo + 16, 0x8FAC0040)            # lw t4,0x40(sp)  (array: untouched)
    _put(buf, hi - 4, 0x27BD03B0)             # addiu sp,sp,0x3B0
    for va, w, _ in S.HOOKS:
        _put(buf, va, w)
    _put(buf, S.ALLOC_VA, 0x24040000 | (0x4A90 + 4 * 331))
    _put(buf, S.TEX_CAP_VA, 0x24050000 | S.TEX_CAP_STOCK)
    _put(buf, S.TEX_MEM_VA, 0x3C04100C)       # lui a0,0x100C (stock heap)
    for va, stock, _new in S.MASK_SITES:
        _put(buf, va, stock)
    cave = bytes(range(256)) * 4
    buf[S.CAVE_VA - S.DELTA:S.CAVE_VA - S.DELTA + S.CAVE_LEN] = cave[:S.CAVE_LEN]
    monkeypatch.setattr(S, "CAVE_SHA1", hashlib.sha1(cave[:S.CAVE_LEN]).hexdigest())
    return bytes(buf)


def test_layout_fits():
    lay = S.layout(S.MAX_SONGS)
    assert lay["alloc"] <= 0xFFFF
    assert max(stock & 0xFFFF for _, stock in S.IMM_SITES) + lay["delta"] < 0x8000


def test_patch_records(monkeypatch):
    dec = _stock(monkeypatch)
    assert S.current_delta(dec) == 0 and not S.is_patched(dec)
    out = S.patch_records(dec, 331, log=lambda s: None)
    lay = S.layout(331)
    assert S.current_delta(out) == lay["delta"]
    for va, stock in S.IMM_SITES:
        assert _w(out, va) == (stock & 0xFFFF0000) | ((stock & 0xFFFF) + lay["delta"])
    for va, stock in S.BOUND_SITES:
        assert _w(out, va) & 0xFFFF == 331
    assert _w(out, S.SORT_VECTOR[0][0]) & 0xFFFF == 331
    assert _w(out, S.SORT_VECTOR[1][0]) & 0xFFFF == 12 * 331
    assert _w(out, S.RANK_VECTOR[0][0]) & 0xFFFF == S.RANK_IDS
    assert _w(out, S.ALLOC_VA) == 0x34040000 | lay["alloc"]
    assert S.alloc_owned(out)
    lo, hi = S.RANK_FUNC
    assert _w(out, lo) == 0x27BDFB50 and _w(out, hi - 4) == 0x27BD04B0
    assert _w(out, lo + 4) == 0xFFBF04A0 and _w(out, lo + 8) == 0x27B50450
    assert _w(out, lo + 12) == 0xAFAA0460 and _w(out, lo + 16) == 0x8FAC0040
    # hooks call into the cave
    for va, _stock_w, _label in S.HOOKS:
        target = (_w(out, va) & 0x3FFFFFF) << 2
        assert S.CAVE_VA <= target < S.CAVE_VA + S.CAVE_LEN
    # idempotent, and re-runnable with another ceiling
    assert S.patch_records(out, 331, log=lambda s: None) == out
    bigger = S.patch_records(out, 400, log=lambda s: None)
    assert S.current_delta(bigger) == S.layout(400)["delta"]
    assert _w(bigger, S.BOUND_SITES[0][0]) & 0xFFFF == 400
    assert _w(bigger, S.TEX_CAP_VA) == 0x24050000 | S.tex_capacity(400)
    assert _w(bigger, S.TEX_MEM_VA) == 0x3C040000 | ((S.TEX_MEM_FLAG | S.tex_memory(400)) >> 16)


def test_texture_capacity():
    # 3 select textures per song plus the rest of the game must fit
    assert S.tex_capacity(331) == S.TEX_CAP_STOCK
    for n in (440, 604, S.MAX_SONGS):
        cap = S.tex_capacity(n)
        assert cap >= 3 * n + S.TEX_CAP_SPARE and cap < 0x8000 and cap % 2 == 0
        # the texture heap grows with the count (stock: 0xC0000 B per 0x600)
        mem = S.tex_memory(n)
        assert mem * S.TEX_CAP_STOCK >= S.TEX_MEM_STOCK * cap and mem % 0x10000 == 0
    assert S.tex_memory(331) == S.TEX_MEM_STOCK
    assert S.tex_memory(604) == 0x140000


def test_keeps_larger_vector_capacity(monkeypatch):
    dec = bytearray(_stock(monkeypatch))
    _put(dec, S.SORT_VECTOR[0][0], 0x240F0000 | 371)
    out = S.patch_records(bytes(dec), 331, log=lambda s: None)
    assert _w(out, S.SORT_VECTOR[0][0]) & 0xFFFF == 371
    assert _w(out, S.SORT_VECTOR[1][0]) & 0xFFFF == 12 * 371


def test_refuses_other_builds(monkeypatch):
    dec = bytearray(_stock(monkeypatch))
    _put(dec, S.IMM_SITES[3][0], 0)          # a site that is not the instruction
    with pytest.raises(S.SongTablesError):
        S.patch_records(bytes(dec), 331, log=lambda s: None)
    with pytest.raises(S.SongTablesError):
        S.patch_records(_stock(monkeypatch), 210, log=lambda s: None)
    with pytest.raises(S.SongTablesError):
        S.patch_records(_stock(monkeypatch), S.MAX_SONGS + 1, log=lambda s: None)


def test_cave_code_shape():
    code, labels = S._cave(331, S.layout(331)["rec"])
    assert len(code) <= S.CAVE_LEN and len(code) % 4 == 0
    assert set(labels) == {"load", "save", "hist", "genre", "alloc"}
    words = struct.unpack("<%dI" % (len(code) // 4), code)
    jal = lambda f: 0x0C000000 | (f >> 2)                       # noqa: E731
    assert jal(S.F_LOAD) in words and jal(S.F_MEMSET) in words
    assert jal(S.F_MEMCPY) in words and jal(S.F_HIST) in words
    assert (0x08000000 | (S.F_SAVE >> 2)) in words              # save tail-calls


def test_genre_label_routine():
    """cave_genre: a2 = GENRE_BOARD[v0] for 0..15, v0 otherwise."""
    code, labels = S._cave(331, S.layout(331)["rec"])
    assert len(code) <= S.CAVE_LEN
    off = (labels["genre"] - S.CAVE_VA) // 4
    w = struct.unpack("<10I", code[4 * off:4 * off + 40])
    assert w[0] == 0x0040302D                                  # move a2, v0
    # decode the table address from lui/lbu and check the table bytes
    hi, lo = w[5] & 0xFFFF, w[7] & 0xFFFF
    addr = (hi << 16) + (lo - 0x10000 if lo & 0x8000 else lo) + 1   # + (1 + genre)
    tab = code[addr - S.CAVE_VA:addr - S.CAVE_VA + len(S.GENRE_BOARD)]
    assert tab == S.GENRE_BOARD

    def run(v0):
        return tab[v0] if 0 <= v0 < len(tab) else v0
    assert [run(g) for g in range(17)] == [0, 1, 2, 3, 4, 5, 6, 4, 0, 0, 6, 3, 2, 1, 5, 0, 16]
    genre_hooks = [h for h in S.HOOKS if h[2] == "genre"]
    assert len(genre_hooks) == 5 and all(h[1] == 0x0040302D for h in genre_hooks)


def test_header_masks():
    assert [(s, n) for _va, s, n in S.MASK_SITES] == [(0x3410FE10, 0x34100010),
                                                     (0x3410FE80, 0x34100000)]


class _Heap:
    """First fit over a list of free blocks, like the game's when it is full."""

    def __init__(self, *free):
        self.free = sorted(free)                    # (start, size)
        self.used = {}

    def alloc(self, n):
        n = (n + 63) & ~63
        fit = [b for b in self.free if b[1] >= n]
        if not fit:
            return 0
        at, size = min(fit, key=lambda b: b[1])     # best fit, as dlmalloc
        self.free.remove((at, size))
        if size > n:
            self.free.append((at + n, size - n))
        self.used[at] = n
        return at

    def release(self, at):
        self.free = sorted(self.free + [(at, self.used.pop(at))])
        out = []
        for b in self.free:
            if out and sum(out[-1]) == b[0]:
                out[-1] = (out[-1][0], out[-1][1] + b[1])
            else:
                out.append(b)
        self.free = out


def _run_alloc(heap, size):
    """Execute cave_alloc with memalign / free served by `heap`."""
    code, labels = S._cave(603, S.layout(603)["rec"])
    n = {v: k for k, v in S.R.items()}
    r = dict.fromkeys(S.R, 0)
    r.update(a0=64, a1=size, ra=0xDEAD0000, sp=0x1000, s0=11, s1=22, s2=33)
    mem, pc, npc = {}, labels["alloc"], labels["alloc"] + 4
    sx = lambda v: v - 0x10000 if v & 0x8000 else v
    for _ in range(20000):
        if pc in (S.F_MEMALIGN, S.F_FREE):
            if pc == S.F_MEMALIGN:
                assert r["a0"] == 64
                r["v0"] = heap.alloc(r["a1"])
            else:
                heap.release(r["a0"])
                r["v0"] = 0x5A5A
            for k in ("a0", "a1", "t0", "t9"):
                r[k] = 0x7777
            pc, npc = r["ra"], r["ra"] + 4
        if pc == 0xDEAD0000:
            assert (r["sp"], r["s0"], r["s1"], r["s2"]) == (0x1000, 11, 22, 33)
            return r["v0"]
        w = struct.unpack_from("<I", code, pc - S.CAVE_VA)[0]
        op, rs, rt, rd = w >> 26, n[w >> 21 & 31], n[w >> 16 & 31], n[w >> 11 & 31]
        imm, jump = sx(w & 0xFFFF), None
        if op == 0 and w & 63 in (0x21, 0x2D):
            v = (r[rs] + r[rt]) & 0xFFFFFFFF
            r[rd] = v - (1 << 32) if v >> 31 else v
        elif op == 0 and w & 63 == 0x2B:
            r[rd] = int(r[rs] < r[rt])
        elif op == 0 and w & 63 == 0x08:
            jump = r[rs]
        elif w == 0:
            pass
        elif op == 0x09:
            r[rt] = r[rs] + imm
        elif op == 0x0F:
            r[rt] = imm << 16
        elif op == 0x3F:
            mem[r[rs] + imm] = r[rt]
        elif op == 0x37:
            r[rt] = mem[r[rs] + imm]
        elif op in (2, 3):
            jump = (w & 0x3FFFFFF) << 2
            if op == 3:
                r["ra"] = pc + 8
        elif (op == 4 and r[rs] == 0) or (op == 5 and r[rs]) or (op == 7 and r[rs] > 0):
            jump = pc + 4 + 4 * imm
        else:
            assert op in (4, 5, 7), hex(w)
        r["zero"] = 0
        pc, npc = npc, (jump if jump is not None else npc + 4)
    raise AssertionError("did not return")


def test_big_groups_leave_the_largest_free_block():
    course, select, select_music = 8508480, 10365632, 3002368
    # the hang: 8.9 MB below, the rest of the RAM above
    lo, hi = (0x2754B48, 0x884DF0), (0x2FD9938, 0x3F80000 - 0x2FD9938)
    plain = _Heap(hi)                       # `lo` still holds the play screen
    plain.alloc(course)
    plain.free.append(lo)
    assert plain.alloc(select) == 0         # stock: spins forever

    heap = _Heap(hi)
    at = _run_alloc(heap, course)
    assert at and len(heap.used) == 1       # the filler was given back
    heap.used[lo[0]] = lo[1]
    heap.release(lo[0])
    assert heap.alloc(select) and heap.alloc(select_music)


def test_small_groups_and_a_full_heap_behave_as_memalign():
    heap = _Heap((0x1000000, 0x900000))
    assert _run_alloc(heap, S.BIG_GROUP - 1) == 0x1000000
    assert _run_alloc(_Heap((0x1000000, 0x900000)), 0x900000) == 0x1000000
    assert _run_alloc(_Heap((0x1000000, 0x700000)), 0x900000) == 0
