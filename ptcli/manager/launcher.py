"""Packet Tracer process management — find, launch, and stop PT."""

import os
import struct
import subprocess
import sys
from pathlib import Path
from typing import Optional, List


# Common installation paths for Packet Tracer on Windows
_KNOWN_PATHS = [
    # Custom install location (common on D: drive)
    r"D:\Cisco Packet Tracer 8.0\bin\PacketTracer.exe",
    r"D:\Cisco Packet Tracer 8.0\PacketTracer.exe",
    # Standard locations
    r"C:\Program Files\Cisco Packet Tracer 8.0\bin\PacketTracer.exe",
    r"C:\Program Files\Cisco Packet Tracer 8.0\PacketTracer.exe",
    r"C:\Program Files (x86)\Cisco Packet Tracer 8.0\bin\PacketTracer.exe",
    r"C:\Program Files (x86)\Cisco Packet Tracer 8.0\PacketTracer.exe",
    # User directory
    r"C:\Users\{user}\Cisco Packet Tracer 8.0\bin\PacketTracer.exe",
    r"C:\Users\{user}\Cisco Packet Tracer 8.0\PacketTracer.exe",
    # Older versions
    r"C:\Program Files\Cisco Packet Tracer 7.3\bin\PacketTracer.exe",
    r"C:\Program Files\Cisco Packet Tracer 7.3\PacketTracer.exe",
    r"C:\Program Files (x86)\Cisco Packet Tracer 7.3\bin\PacketTracer.exe",
    # Cisco Networking Academy path
    r"C:\Program Files\Cisco Packet Tracer\bin\PacketTracer.exe",
]

_START_MENU_LNK = (
    r"C:\ProgramData\Microsoft\Windows\Start Menu\Programs\Cisco Packet Tracer\Cisco Packet Tracer.lnk"
)


def _parse_lnk_target(lnk_path: str) -> Optional[str]:
    """Extract target path from a Windows .lnk shortcut file."""
    try:
        with open(lnk_path, "rb") as f:
            data = f.read()
        flags = struct.unpack_from("<I", data, 0x14)[0]
        if not (flags & 0x02):  # HasLinkInfo
            return None
        offset = 76  # ShellLinkHeader size
        # Skip LinkTargetIDList if present
        if flags & 0x01:
            id_list_size = struct.unpack_from("<H", data, offset)[0]
            offset += 2 + id_list_size
        # LinkInfo
        link_info_start = offset
        link_info_size = struct.unpack_from("<I", data, offset)[0]
        offset += 4  # LinkInfoSize
        offset += 4  # LinkInfoHeaderSize
        offset += 4  # LinkInfoFlags
        offset += 4  # VolumeIDOffset
        local_base_path_offset = struct.unpack_from("<I", data, offset)[0]
        path_start = link_info_start + local_base_path_offset
        end = data.find(b"\x00", path_start)
        return data[path_start:end].decode("utf-8", errors="replace")
    except Exception:
        return None


def find_pt_executable() -> Optional[str]:
    """Search known paths for the Packet Tracer executable."""
    user = os.environ.get("USERNAME", "Unknown")

    # 1. Check known paths
    for template in _KNOWN_PATHS:
        path = template.format(user=user)
        if os.path.isfile(path):
            return path

    # 2. Parse Start Menu shortcut
    if os.path.isfile(_START_MENU_LNK):
        target = _parse_lnk_target(_START_MENU_LNK)
        if target and os.path.isfile(target):
            return target

    # 3. Search in PATH
    for p in os.environ.get("PATH", "").split(os.pathsep):
        candidate = os.path.join(p, "PacketTracer.exe")
        if os.path.isfile(candidate):
            return candidate

    # 4. Search common drive roots (limit depth for speed)
    for drive in ["D:\\", "C:\\"]:
        try:
            for root, dirs, files in os.walk(drive):
                depth = root.count(os.sep) - 1
                if depth > 4:
                    dirs.clear()
                    continue
                if "PacketTracer.exe" in files:
                    return os.path.join(root, "PacketTracer.exe")
        except PermissionError:
            continue

    return None


def get_saves_dir(pt_home: str = None) -> Optional[str]:
    """Find the Packet Tracer saves directory."""
    if pt_home is None:
        user = os.environ.get("USERNAME", "Unknown")
        candidates = [
            rf"C:\Users\{user}\Cisco Packet Tracer 8.0\saves",
            rf"C:\Users\{user}\Documents\Cisco Packet Tracer\saves",
            rf"C:\Users\{user}\Cisco Packet Tracer 7.3\saves",
        ]
        for c in candidates:
            if os.path.isdir(c):
                return c
    else:
        saves = os.path.join(pt_home, "saves")
        if os.path.isdir(saves):
            return saves
    return None


def list_saves(pt_home: str = None) -> List[dict]:
    """List all .pkt/.pka files in the saves directory."""
    saves_dir = get_saves_dir(pt_home)
    if not saves_dir:
        return []

    files = []
    for fn in sorted(os.listdir(saves_dir)):
        if fn.endswith((".pkt", ".pka", ".pkz")):
            full = os.path.join(saves_dir, fn)
            st = os.stat(full)
            files.append(
                {
                    "name": fn,
                    "path": full,
                    "size": st.st_size,
                    "modified": st.st_mtime,
                }
            )
    return files


def launch_pt(filepath: str = None) -> bool:
    """Launch Packet Tracer, optionally opening a specific file."""
    exe = find_pt_executable()
    if exe is None:
        return False

    args = [exe]
    if filepath and os.path.isfile(filepath):
        args.append(filepath)

    try:
        subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return True
    except Exception:
        return False
