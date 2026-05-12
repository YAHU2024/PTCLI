"""Pure-Python Twofish-128 CBC implementation.

Minimal implementation for Packet Tracer file decryption.
Based on the Twofish specification (Schneier et al., 1998).
"""

import struct

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

# MDS matrix (4x4 over GF(2^8)), flattened row-major
# Original:
#   [0x01, 0xEF, 0x5B, 0x5B]
#   [0x5B, 0xEF, 0xEF, 0x01]
#   [0xEF, 0x5B, 0x01, 0xEF]
#   [0xEF, 0x01, 0xEF, 0x5B]
MDS = [
    0x01, 0xEF, 0x5B, 0x5B,
    0x5B, 0xEF, 0xEF, 0x01,
    0xEF, 0x5B, 0x01, 0xEF,
    0xEF, 0x01, 0xEF, 0x5B,
]

# q0 / q1 permutations (4-bit → 4-bit)
q0 = [
    0x8, 0x1, 0x7, 0xD, 0x6, 0xF, 0x3, 0x2,
    0x0, 0xB, 0x5, 0x9, 0xE, 0xC, 0xA, 0x4,
]

q1 = [
    0xE, 0xC, 0xB, 0x8, 0x1, 0x2, 0x3, 0x5,
    0xF, 0x4, 0xA, 0x6, 0x7, 0x0, 0x9, 0xD,
]


def _gf_mult(a: int, b: int) -> int:
    """Multiply two elements of GF(2^8) with modulus 0x14D."""
    p = 0
    for _ in range(8):
        if b & 1:
            p ^= a
        hi = a & 0x80
        a = (a << 1) & 0xFF
        if hi:
            a ^= 0x4D  # (0x14D >> 1)
        b >>= 1
    return p


def _h(input_: int, key: list) -> int:
    """The h-function: 8-bit input → 8-bit output using S-box key material."""
    x = [input_ & 0xF, input_ >> 4]

    # q0 and q1 on each nibble
    for k in key:
        x[0] = q0[x[0]] ^ x[1]
        x[1] = q1[x[1]] ^ x[0]
    x[0] = q1[q0[q0[x[0]] ^ x[1]] ^ x[0]]
    x[1] = q0[q1[q1[x[1]] ^ x[0]] ^ x[1]]

    return (x[1] << 4) | x[0]


def _gf_mult_vec(v: list, m: list) -> list:
    """Multiply a vector by the MDS matrix over GF(2^8)."""
    return [
        _gf_mult(v[0], m[0]) ^ _gf_mult(v[1], m[1]) ^ _gf_mult(v[2], m[2]) ^ _gf_mult(v[3], m[3]),
        _gf_mult(v[0], m[4]) ^ _gf_mult(v[1], m[5]) ^ _gf_mult(v[2], m[6]) ^ _gf_mult(v[3], m[7]),
        _gf_mult(v[0], m[8]) ^ _gf_mult(v[1], m[9]) ^ _gf_mult(v[2], m[10]) ^ _gf_mult(v[3], m[11]),
        _gf_mult(v[0], m[12]) ^ _gf_mult(v[1], m[13]) ^ _gf_mult(v[2], m[14]) ^ _gf_mult(v[3], m[15]),
    ]


def _rol(x: int, n: int) -> int:
    return ((x << n) | (x >> (32 - n))) & 0xFFFFFFFF


def _ror(x: int, n: int) -> int:
    return ((x >> n) | (x << (32 - n))) & 0xFFFFFFFF


class Twofish:
    """Twofish-128 cipher (128-bit key only)."""

    BLOCK_SIZE = 16

    def __init__(self, key: bytes):
        if len(key) != 16:
            raise ValueError("Only 128-bit keys are supported")
        # Split key into two 64-bit halves, then into 32-bit words
        mk = list(struct.unpack("<IIII", key))
        self._key_schedule(mk)

    def _key_schedule(self, mk: list):
        """Compute round subkeys and S-box keys from the master key."""
        # Key-dependent S-box keys
        sbox_keys = []
        for i in range(2):
            for j in range(2):
                sbox_keys.append(mk[(i * 2 + j) % 4])
        sbox_keys = [
            sbox_keys[0], sbox_keys[1], sbox_keys[2], sbox_keys[3],
        ]

        # Compute 40 round subkeys (each 32 bits)
        self._subkeys = []
        for i in range(40):
            a = _h(2 * i, sbox_keys)
            b = _h(2 * i + 1, sbox_keys)
            b = _rol(b, 8)
            self._subkeys.append((a + b) & 0xFFFFFFFF)
            self._subkeys.append((a + 2 * b) & 0xFFFFFFFF)

        # S-box keys for encryption/decryption
        self._sbox_keys = sbox_keys

    def _f(self, r0: int, r1: int, round_: int) -> tuple:
        """The g-function (F-function) for one round."""
        t0 = _h(r0 & 0xFF, self._sbox_keys)
        t1 = _h((r0 >> 8) & 0xFF, self._sbox_keys)
        t2 = _h((r0 >> 16) & 0xFF, self._sbox_keys)
        t3 = _h((r0 >> 24) & 0xFF, self._sbox_keys)

        # MDS multiply
        mds_out = _gf_mult_vec([t0, t1, t2, t3], MDS)

        # PHT + key addition
        a = (mds_out[0] | (mds_out[1] << 8) | (mds_out[2] << 16) | (mds_out[3] << 24))
        b = 0  # simplified for 128-bit key
        ks = self._subkeys[2 * round_:2 * round_ + 2]
        a = (a + ks[0]) & 0xFFFFFFFF
        b = (b + ks[1]) & 0xFFFFFFFF
        b = _rol(b, 8)

        f0 = (a + b) & 0xFFFFFFFF
        f1 = _rol((a + 2 * b) & 0xFFFFFFFF, 9)
        return f0, f1

    def encrypt_block(self, plaintext: bytes) -> bytes:
        """Encrypt a single 16-byte block."""
        w = list(struct.unpack("<IIII", plaintext))

        # Input whitening
        for i in range(4):
            w[i] ^= self._subkeys[i]

        # 16 rounds
        for r in range(16):
            f0, f1 = self._f(w[0], w[1], 2 * r + 8)
            w3_old = w[3]
            w[3] = _rol(w[3] ^ f1, 1)
            w[2] = _ror(w[2], 1) ^ f0
            w[2], w[3], w[0], w[1] = w[0], w[1], w[2], w[3]

        # Undo last swap
        w[0], w[1], w[2], w[3] = w[2], w[3], w[0], w[1]

        # Output whitening
        for i in range(4):
            w[i] ^= self._subkeys[4 + i]

        return struct.pack("<IIII", *w)

    def decrypt_block(self, ciphertext: bytes) -> bytes:
        """Decrypt a single 16-byte block."""
        w = list(struct.unpack("<IIII", ciphertext))

        # Undo output whitening
        for i in range(4):
            w[i] ^= self._subkeys[4 + i]

        # Undo last swap
        w[0], w[1], w[2], w[3] = w[2], w[3], w[0], w[1]

        # 16 rounds (in reverse)
        for r in range(15, -1, -1):
            w[0], w[1], w[2], w[3] = w[2], w[3], w[0], w[1]
            f0, f1 = self._f(w[0], w[1], 2 * r + 8)
            w[2] = _rol(w[2] ^ f0, 1)
            w[3] = _ror(w[3], 1) ^ f1

        # Undo input whitening
        for i in range(4):
            w[i] ^= self._subkeys[i]

        return struct.pack("<IIII", *w)

    def encrypt_cbc(self, data: bytes, iv: bytes) -> bytes:
        """Encrypt data in CBC mode (PKCS7-padded)."""
        # PKCS7 padding
        pad_len = 16 - (len(data) % 16)
        data = data + bytes([pad_len] * pad_len)

        result = bytearray()
        prev = iv
        for i in range(0, len(data), 16):
            block = bytes(a ^ b for a, b in zip(data[i:i + 16], prev))
            encrypted = self.encrypt_block(block)
            result.extend(encrypted)
            prev = encrypted
        return bytes(result)

    def decrypt_cbc(self, data: bytes, iv: bytes) -> bytes:
        """Decrypt data in CBC mode."""
        result = bytearray()
        prev = iv
        for i in range(0, len(data), 16):
            decrypted = self.decrypt_block(data[i:i + 16])
            result.extend(bytes(a ^ b for a, b in zip(decrypted, prev)))
            prev = data[i:i + 16]
        # PKCS7 unpad
        pad_len = result[-1]
        return bytes(result[:-pad_len])
