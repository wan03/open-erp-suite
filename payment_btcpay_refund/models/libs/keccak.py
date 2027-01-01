# Copyright 2026 open-erp-suite contributors
# License GPL-3.0 or later (https://www.gnu.org/licenses/gpl).
"""Keccak-256 in pure Python, written from the published Keccak reference
(the Keccak-f[1600] permutation and the sponge with the pad10*1 rule).

Monero and Ethereum use the original Keccak padding (first padding bit in byte
value 0x01), not the SHA-3 padding of ``hashlib.sha3_256`` (0x06), so the
standard library cannot be used (spec section 1).
"""

_MASK = (1 << 64) - 1
_ROUNDS = 24


def _round_constants():
    """The 24 round constants of the iota step, from the reference's LFSR
    x^8 + x^6 + x^5 + x^4 + 1."""

    def rc_bit(t):
        if t % 255 == 0:
            return 1
        register = 1
        for _ in range(t % 255):
            register <<= 1
            if register & 0x100:
                register ^= 0x171
        return register & 1

    constants = []
    for round_index in range(_ROUNDS):
        value = 0
        for j in range(7):
            if rc_bit(j + 7 * round_index):
                value |= 1 << ((1 << j) - 1)
        constants.append(value)
    return constants


def _rotation_offsets():
    """The offsets of the rho step: (t + 1)(t + 2) / 2 along the walk
    (x, y) -> (y, 2x + 3y) that starts at (1, 0)."""
    offsets = [[0] * 5 for _ in range(5)]
    x, y = 1, 0
    for t in range(24):
        offsets[x][y] = ((t + 1) * (t + 2) // 2) % 64
        x, y = y, (2 * x + 3 * y) % 5
    return offsets


_RC = _round_constants()
_OFFSETS = _rotation_offsets()


def _rotl(value, shift):
    shift %= 64
    return ((value << shift) | (value >> (64 - shift))) & _MASK if shift else value


def _permute(lanes):
    """Keccak-f[1600] on 25 lanes indexed ``x + 5 * y``."""
    a = [[lanes[x + 5 * y] for y in range(5)] for x in range(5)]
    for round_constant in _RC:
        # theta
        c = [a[x][0] ^ a[x][1] ^ a[x][2] ^ a[x][3] ^ a[x][4] for x in range(5)]
        d = [c[(x - 1) % 5] ^ _rotl(c[(x + 1) % 5], 1) for x in range(5)]
        a = [[a[x][y] ^ d[x] for y in range(5)] for x in range(5)]
        # rho and pi
        b = [[0] * 5 for _ in range(5)]
        for x in range(5):
            for y in range(5):
                b[y][(2 * x + 3 * y) % 5] = _rotl(a[x][y], _OFFSETS[x][y])
        # chi
        a = [
            [b[x][y] ^ ((~b[(x + 1) % 5][y]) & b[(x + 2) % 5][y]) for y in range(5)]
            for x in range(5)
        ]
        # iota
        a[0][0] ^= round_constant
    return [a[i % 5][i // 5] for i in range(25)]


def keccak256(data):
    """The 32-byte Keccak-256 digest of ``data`` (bytes)."""
    rate = 136  # (1600 - 2 * 256) / 8
    padded = bytearray(data)
    padded.append(0x01)
    while len(padded) % rate:
        padded.append(0x00)
    padded[-1] |= 0x80
    lanes = [0] * 25
    for start in range(0, len(padded), rate):
        block = padded[start : start + rate]
        for i in range(rate // 8):
            lanes[i] ^= int.from_bytes(block[8 * i : 8 * i + 8], "little")
        lanes = _permute(lanes)
    return b"".join(lane.to_bytes(8, "little") for lane in lanes[:4])
