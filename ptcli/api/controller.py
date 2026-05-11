"""Packet Tracer Network Controller API client.

PT 8.0+ includes a built-in REST API (port 58000 by default)
that allows external applications to:
- List devices and their properties
- Get/set device configurations
- Read link status
- Trigger simulation
"""

import requests
from typing import Optional, Dict, Any, List


class PTController:
    """Client for Packet Tracer's built-in Network Controller API."""

    DEFAULT_HOST = "127.0.0.1"
    DEFAULT_PORT = 58000

    def __init__(self, host: str = None, port: int = None):
        self.host = host or self.DEFAULT_HOST
        self.port = port or self.DEFAULT_PORT
        self.base_url = f"http://{self.host}:{self.port}"
        self.session = requests.Session()
        self.session.timeout = 5

    @property
    def connected(self) -> bool:
        """Check if PT is running and API is reachable."""
        try:
            r = self.session.get(f"{self.base_url}/api/version", timeout=2)
            return r.status_code == 200
        except requests.RequestException:
            return False

    def get_version(self) -> Optional[str]:
        """Get Packet Tracer version via API."""
        try:
            r = self.session.get(f"{self.base_url}/api/version")
            if r.status_code == 200:
                return r.json().get("version")
        except requests.RequestException:
            pass
        return None

    # ---- Device operations ----
    def list_devices(self) -> List[Dict[str, Any]]:
        """List all devices in the current topology."""
        try:
            r = self.session.get(f"{self.base_url}/api/devices")
            if r.status_code == 200:
                return r.json()
        except requests.RequestException:
            pass
        return []

    def get_device(self, device_id: str) -> Optional[Dict[str, Any]]:
        """Get details for a specific device."""
        try:
            r = self.session.get(f"{self.base_url}/api/devices/{device_id}")
            if r.status_code == 200:
                return r.json()
        except requests.RequestException:
            pass
        return None

    def get_device_config(self, device_id: str) -> Optional[str]:
        """Get running-config of a device."""
        try:
            r = self.session.get(f"{self.base_url}/api/devices/{device_id}/config")
            if r.status_code == 200:
                data = r.json()
                return data.get("config") or data.get("runningConfig")
        except requests.RequestException:
            pass
        return None

    def set_device_config(self, device_id: str, config: str) -> bool:
        """Push configuration to a device."""
        try:
            r = self.session.put(
                f"{self.base_url}/api/devices/{device_id}/config",
                json={"config": config},
            )
            return r.status_code in (200, 202)
        except requests.RequestException:
            return False

    def send_cli(self, device_id: str, command: str) -> Optional[str]:
        """Send a CLI command to a device and return output."""
        try:
            r = self.session.post(
                f"{self.base_url}/api/devices/{device_id}/cli",
                json={"command": command},
            )
            if r.status_code == 200:
                return r.json().get("output") or r.text
        except requests.RequestException:
            pass
        return None

    # ---- Link operations ----
    def list_links(self) -> List[Dict[str, Any]]:
        """List all links in the topology."""
        try:
            r = self.session.get(f"{self.base_url}/api/links")
            if r.status_code == 200:
                return r.json()
        except requests.RequestException:
            pass
        return []

    # ---- Simulation control ----
    def simulation_start(self) -> bool:
        """Start simulation."""
        try:
            r = self.session.post(f"{self.base_url}/api/simulation/start")
            return r.status_code in (200, 202)
        except requests.RequestException:
            return False

    def simulation_stop(self) -> bool:
        """Stop simulation."""
        try:
            r = self.session.post(f"{self.base_url}/api/simulation/stop")
            return r.status_code in (200, 202)
        except requests.RequestException:
            return False

    def simulation_status(self) -> Optional[str]:
        """Get simulation status."""
        try:
            r = self.session.get(f"{self.base_url}/api/simulation/status")
            if r.status_code == 200:
                return r.json().get("status")
        except requests.RequestException:
            pass
        return None
