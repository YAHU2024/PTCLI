"""Packet Tracer .pkt/.pka file unpacker/packer.

Implements the PkaWizard (github.com/ferib/PkaWizard) unpacking pipeline
for PT 7.x files in pure Python. PT 8.0 uses a different encryption scheme
(CryptoPP) — for those files use the Network Controller API instead.
"""

import struct
import zlib
import os
import xml.etree.ElementTree as ET
from datetime import datetime
from typing import Optional, Tuple, Dict, Any


class PktFile:
    """Represents a Packet Tracer .pkt or .pka file."""

    # PT 8.0 encrypted files lack the Twofish-CBC structure.
    # After stage-1 of the 7.x pipeline, PT 8.0 buffers don't decrypt cleanly.

    def __init__(self, filepath: str):
        self.filepath = filepath
        with open(filepath, "rb") as f:
            self.buffer = bytearray(f.read())
        self._xml_content: Optional[bytes] = None
        self._xml_tree: Optional[ET.Element] = None
        self._version: Optional[str] = None
        self._pt_major: Optional[int] = None

    # ------------------------------------------------------------------
    # Stage 1: reverse + XOR with (len - (len * i))
    # ------------------------------------------------------------------
    def unpack_stage_one(self) -> bool:
        buf = self.buffer
        length = len(buf)
        k = length & 0xFF
        result = bytearray(length)

        for i in range(length):
            ch = buf[length - i - 1]
            a = (k * i) & 0xFF
            c = (length - a) & 0xFF
            c ^= ch
            result[i] = c

        self.buffer = result
        return True

    # ------------------------------------------------------------------
    # Stage 2: Twofish-128 CBC decrypt (fixed key / IV)
    # ------------------------------------------------------------------
    def unpack_stage_two(self) -> bool:
        try:
            from Crypto.Cipher import Twofish  # pycryptodome
        except ImportError:
            # Fallback: pure-Python Twofish
            return self._unpack_stage_two_pure()

        key = bytes([0x89] * 16)
        iv = bytes([0x10] * 16)
        cipher = Twofish.new(key=key, mode=Twofish.MODE_CBC, iv=iv)
        self.buffer = bytearray(cipher.decrypt(bytes(self.buffer)))
        return True

    def _unpack_stage_two_pure(self) -> bool:
        """Pure-Python Twofish decrypt fallback."""
        from ._twofish import Twofish

        key = bytes([0x89] * 16)
        iv = bytes([0x10] * 16)
        tf = Twofish(key)
        self.buffer = bytearray(tf.decrypt_cbc(bytes(self.buffer), iv))
        return True

    # ------------------------------------------------------------------
    # Stage 3: XOR each byte with (len - i)
    # ------------------------------------------------------------------
    def unpack_stage_three(self) -> bool:
        buf = self.buffer
        length = len(buf)

        for i in range(length):
            key = (length - i) & 0xFF
            buf[i] ^= key

        return True

    # ------------------------------------------------------------------
    # Stage 4: zlib decompress → XML
    # ------------------------------------------------------------------
    def unpack_stage_four(self) -> bool:
        buf = self.buffer
        # First 4 bytes = big-endian XML size
        xml_size = (buf[0] << 24) | (buf[1] << 16) | (buf[2] << 8) | buf[3]
        zlib_data = bytes(buf[4:])

        # Verify zlib header
        if len(zlib_data) < 2 or zlib_data[0] != 0x78:
            return False

        try:
            self._xml_content = zlib.decompress(zlib_data)
        except zlib.error:
            return False

        # Sanitize: replace control chars < 0x09 with '?'
        sanitized = bytearray(self._xml_content)
        for i in range(len(sanitized)):
            if sanitized[i] < 0x09:
                sanitized[i] = 0x3F

        self._xml_content = bytes(sanitized)
        try:
            self._xml_tree = ET.fromstring(self._xml_content.decode("utf-8", errors="replace"))
        except ET.ParseError:
            self._xml_tree = None

        return True

    # ------------------------------------------------------------------
    # PT version detection (before unpacking)
    # ------------------------------------------------------------------
    def detect_pt_version(self) -> int:
        """Heuristic: try to identify the PT version that created this file.

        Returns 7, 8, or 0 if unknown.

        After the full 7.x pipeline (stage 1→2→3), the first 4 bytes are
        a big-endian XML size, immediately followed by zlib magic 0x78 0x9C.
        We check for that pattern.
        """
        buf = self.buffer
        length = len(buf)

        # Need at least 32 bytes for a meaningful test
        if length < 32:
            return 0

        # Stage 1: reverse + XOR
        k = length & 0xFF
        test = bytearray(length)
        for i in range(length):
            ch = buf[length - i - 1]
            a = (k * i) & 0xFF
            c = (length - a) & 0xFF
            test[i] = c ^ ch

        # Stage 2: Twofish decrypt (try first 2 blocks = 32 bytes minimum)
        try:
            from Crypto.Cipher import Twofish
        except ImportError:
            from ._twofish import Twofish as _TF

            try:
                tf = _TF(bytes([0x89] * 16))
                # Raw CBC decrypt (no PKCS7 unpad — partial buffer)
                iv = bytes([0x10] * 16)
                decrypted = bytearray()
                prev = iv
                for j in range(0, 32, 16):
                    block = tf.decrypt_block(test[j:j + 16])
                    decrypted.extend(b ^ p for b, p in zip(block, prev))
                    prev = test[j:j + 16]
                decrypted = bytes(decrypted)
            except Exception:
                return 0
        else:
            try:
                key = bytes([0x89] * 16)
                iv = bytes([0x10] * 16)
                cipher = Twofish.new(key=key, mode=Twofish.MODE_CBC, iv=iv)
                decrypted = cipher.decrypt(bytes(test[:32]))
            except Exception:
                return 0

        # Stage 3: XOR with (unpadded_length - i) on decrypted chunk.
        # The unpadded length differs from file length by PKCS7 pad (1–16 bytes).
        # Try each possible unpadded length; valid zlib magic confirms the match.
        for pad in range(17):
            candidate_len = length - pad
            stage3 = bytearray(decrypted)
            for i in range(len(stage3)):
                stage3[i] ^= (candidate_len - i) & 0xFF
            # After stage 3: bytes 0-3 = XML size (big-endian), bytes 4-5 = zlib header
            # zlib magic: 0x78 0x9C (default compression) or 0x78 0x01 (no compression)
            if len(stage3) >= 6:
                if stage3[4] == 0x78 and stage3[5] in (0x01, 0x5E, 0x9C, 0xDA):
                    return 7

        return 8

    # ------------------------------------------------------------------
    # High-level unpack
    # ------------------------------------------------------------------
    def unpack(self) -> bool:
        """Run the full 4-stage unpacking pipeline. Returns True on success.

        For PT 7.x files, this extracts the XML content.
        For PT 8.0 files, this returns False (use the Network Controller API).
        """
        self._pt_major = self.detect_pt_version()
        if self._pt_major == 8:
            return False  # PT 8.0 encryption not yet reverse-engineered
        if self._pt_major == 0:
            return False  # Unknown format

        try:
            if not self.unpack_stage_one():
                return False
            if not self.unpack_stage_two():
                return False
            if not self.unpack_stage_three():
                return False
            if not self.unpack_stage_four():
                return False
        except Exception:
            return False
        return True

    def detect_format(self) -> str:
        """Return a human-readable format description."""
        ver = self._pt_major or self.detect_pt_version()
        if ver == 7:
            return "PT 7.x (Twofish-CBC → zlib → XML)"
        if ver == 8:
            return "PT 8.0 (CryptoPP encrypted — use API to interact)"
        return "unknown"

    # ------------------------------------------------------------------
    # XML access
    # ------------------------------------------------------------------
    @property
    def xml_text(self) -> Optional[str]:
        if self._xml_content:
            return self._xml_content.decode("utf-8", errors="replace")
        return None

    @property
    def xml_tree(self) -> Optional[ET.Element]:
        return self._xml_tree

    def get_version(self) -> Optional[str]:
        if self._xml_tree is None:
            return None
        v = self._xml_tree.get("VERSION")
        if v is None:
            el = self._xml_tree.find("VERSION")
            v = el.text if el is not None else None
        return v

    # ------------------------------------------------------------------
    # Repack
    # ------------------------------------------------------------------
    def repack(self, output_path: str) -> bool:
        """Repack XML back into an encrypted .pkt/.pka file."""
        if self._xml_content is None:
            return False

        # Stage 4 reverse: zlib compress + size header
        compressed = zlib.compress(self._xml_content)
        size_header = struct.pack(">I", len(self._xml_content))
        buf = bytearray(size_header + compressed)

        # Stage 3 reverse: XOR with (len - i)
        length = len(buf)
        for i in range(length):
            key = (length - i) & 0xFF
            buf[i] ^= key

        # Stage 2 reverse: Twofish encrypt
        try:
            from Crypto.Cipher import Twofish
        except ImportError:
            from ._twofish import Twofish as _TF

            tf = _TF(bytes([0x89] * 16))
            buf = bytearray(tf.encrypt_cbc(bytes(buf), bytes([0x10] * 16)))
        else:
            key = bytes([0x89] * 16)
            iv = bytes([0x10] * 16)
            cipher = Twofish.new(key=key, mode=Twofish.MODE_CBC, iv=iv)
            buf = bytearray(cipher.encrypt(bytes(buf)))

        # Stage 1 reverse: XOR + reverse
        length = len(buf)
        result = bytearray(length)
        k = length & 0xFF
        for i in range(length):
            ch = buf[i]
            a = (k * i) & 0xFF
            c = (length - a) & 0xFF
            ch ^= c
            result[length - i - 1] = ch

        with open(output_path, "wb") as f:
            f.write(result)
        return True

    def extract_configs(self) -> Dict[str, str]:
        """Extract device configurations from the XML.

        Returns a dict mapping device names to their config text.
        """
        if self._xml_tree is None:
            return {}

        configs = {}
        # Walk PACKETTRACER5 elements which contain device info
        for pt5 in self._xml_tree.iter("PACKETTRACER5"):
            name_el = pt5.find("NAME")
            config_el = pt5.find("CONFIG")
            if name_el is not None and config_el is not None:
                name = name_el.text or "unknown"
                config_text = config_el.text or ""
                configs[name] = config_text
        return configs

    def modify_config(self, device_name: str, new_config: str) -> bool:
        """Replace the configuration of a specific device."""
        if self._xml_tree is None:
            return False

        for pt5 in self._xml_tree.iter("PACKETTRACER5"):
            name_el = pt5.find("NAME")
            if name_el is not None and name_el.text == device_name:
                config_el = pt5.find("CONFIG")
                if config_el is not None:
                    config_el.text = new_config
                    self._xml_content = ET.tostring(self._xml_tree, encoding="utf-8")
                    return True
        return False

    def get_info(self) -> Dict[str, Any]:
        """Return a summary dict describing the file."""
        pt_ver = self._pt_major or self.detect_pt_version()
        info = {
            "file": self.filepath,
            "size": len(self.buffer),
            "pt_version": pt_ver,
            "format": self.detect_format(),
            "version": self.get_version(),
            "device_count": 0,
            "devices": [],
        }
        if self._xml_tree is not None:
            for pt5 in self._xml_tree.iter("PACKETTRACER5"):
                name_el = pt5.find("NAME")
                type_el = pt5.find("TYPE")
                if name_el is not None:
                    info["devices"].append(
                        {
                            "name": name_el.text or "?",
                            "type": type_el.text if type_el is not None else "?",
                        }
                    )
            info["device_count"] = len(info["devices"])
        return info
