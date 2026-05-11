"""Cisco IOS-like interactive shell for Packet Tracer."""

import cmd
import os
import sys
from typing import Optional, List, Dict, Any

from ..api.controller import PTController
from ..core.pktfile import PktFile
from ..manager.launcher import launch_pt, find_pt_executable, get_saves_dir


class IOSShell(cmd.Cmd):
    """Interactive shell that mimics Cisco IOS CLI.

    Supports: enable/disable, configure terminal, show commands,
    and direct device CLI access via the PT API.
    """

    intro = """
┌──────────────────────────────────────────────────────┐
│      Cisco Packet Tracer CLI  v1.0.0                 │
│                                                      │
│  Type '?' for help.  'exit' to quit.                │
│  Type 'enable' for privileged mode.                 │
└──────────────────────────────────────────────────────┘
"""
    prompt = "PT> "

    def __init__(self, controller: PTController = None, pkt_path: str = None):
        super().__init__()
        self._controller = controller or PTController()
        self._privileged = False
        self._config_mode = False
        self._pkt_path = pkt_path
        self._pktfile: Optional[PktFile] = None
        self._current_device: Optional[str] = None
        self._devices: Dict[str, Any] = {}
        self._refresh_devices()

    def _refresh_devices(self):
        """Reload device list from file or API."""
        if self._pktfile:
            configs = self._pktfile.extract_configs()
            self._devices = {name: {"name": name, "config": cfg} for name, cfg in configs.items()}
        elif self._controller.connected:
            devs = self._controller.list_devices()
            self._devices = {d.get("name", d.get("id", "?")): d for d in devs}
        elif self._pkt_path and os.path.isfile(self._pkt_path):
            self._pktfile = PktFile(self._pkt_path)
            self._pktfile.unpack()
            configs = self._pktfile.extract_configs()
            self._devices = {name: {"name": name, "config": cfg} for name, cfg in configs.items()}

    @property
    def prompt(self):
        if self._config_mode:
            return "PT(config)# "
        if self._privileged:
            return "PT# "
        return "PT> "

    @prompt.setter
    def prompt(self, value):
        pass

    # ------------------------------------------------------------------
    # Core commands
    # ------------------------------------------------------------------
    def do_enable(self, arg):
        """Enter privileged EXEC mode."""
        self._privileged = True
        print("Entered privileged mode.")

    def do_disable(self, arg):
        """Exit privileged EXEC mode."""
        self._privileged = False
        self._config_mode = False
        print("Exited to user EXEC mode.")

    def do_configure(self, arg):
        """Enter configuration mode. Usage: configure terminal"""
        if not self._privileged:
            print("% Access denied. Use 'enable' first.")
            return
        if arg.strip() == "terminal":
            self._config_mode = True
            print("Enter configuration commands, one per line. End with 'end' or Ctrl+C.")
        else:
            print("Usage: configure terminal")

    def do_end(self, arg):
        """Exit configuration mode."""
        self._config_mode = False
        print("Exited configuration mode.")

    def do_exit(self, arg):
        """Exit the shell."""
        if self._config_mode:
            self._config_mode = False
            print("Exited configuration mode.")
        else:
            return True

    def do_quit(self, arg):
        """Exit the shell."""
        return self.do_exit(arg)

    # ------------------------------------------------------------------
    # Show commands
    # ------------------------------------------------------------------
    def do_show(self, arg):
        """Show system info. Usage: show [version|devices|device NAME|config|running-config]"""
        args = arg.strip().split()
        if not args:
            print("Incomplete command. Usage: show [version|devices|device|config]")
            return

        cmd = args[0].lower()
        if cmd == "version":
            self._cmd_show_version()
        elif cmd == "devices":
            self._cmd_show_devices()
        elif cmd == "device" and len(args) > 1:
            self._cmd_show_device(args[1])
        elif cmd in ("config", "running-config"):
            self._cmd_show_config()
        elif cmd == "links":
            self._cmd_show_links()
        else:
            print(f"Unknown show command: {arg}")

    def _cmd_show_version(self):
        print("Cisco Packet Tracer CLI  v1.0.0")
        pt_exe = find_pt_executable()
        if pt_exe:
            print(f"Packet Tracer: {pt_exe}")
        if self._controller.connected:
            v = self._controller.get_version()
            if v:
                print(f"PT Version: {v}")
        print(f"Devices loaded: {len(self._devices)}")

    def _cmd_show_devices(self):
        if not self._devices:
            print("No devices found. Open a .pkt file or connect to PT first.")
            return
        print(f"{'Name':<20} {'Type':<15} {'Config Size':>10}")
        print("-" * 47)
        for name, dev in self._devices.items():
            dtype = dev.get("type", "?")
            cfg_size = len(dev.get("config", ""))
            print(f"{name:<20} {dtype:<15} {cfg_size:>10}")

    def _cmd_show_device(self, name: str):
        if name not in self._devices:
            # Try case-insensitive
            matches = [n for n in self._devices if n.lower() == name.lower()]
            if matches:
                name = matches[0]
            else:
                print(f"Device '{name}' not found. Use 'show devices' to list.")
                return
        dev = self._devices[name]
        print(f"Device: {name}")
        print(f"Type:   {dev.get('type', '?')}")
        if self._pktfile:
            configs = self._pktfile.extract_configs()
            cfg = configs.get(name, "")
            print("\n--- Configuration ---")
            print(cfg[:5000] if cfg else "(empty)")

    def _cmd_show_config(self):
        if self._pktfile:
            configs = self._pktfile.extract_configs()
            for name, cfg in configs.items():
                print(f"! Device: {name}")
                print(cfg)
                print("!")
        elif self._controller.connected:
            for dev_id in self._devices:
                cfg = self._controller.get_device_config(dev_id)
                if cfg:
                    print(f"! Device: {dev_id}")
                    print(cfg)
                    print("!")
        else:
            print("No configuration available. Open a file or connect to PT.")

    def _cmd_show_links(self):
        if self._controller.connected:
            links = self._controller.list_links()
            for link in links:
                src = link.get("source", "?")
                dst = link.get("destination", "?")
                print(f"  {src}  <-->  {dst}")
        else:
            print("Not connected to Packet Tracer API.")

    # ------------------------------------------------------------------
    # File operations
    # ------------------------------------------------------------------
    def do_open(self, arg):
        """Open a .pkt/.pka file. Usage: open PATH"""
        path = arg.strip()
        if not path:
            print("Usage: open <filepath>")
            return
        if not os.path.isfile(path):
            print(f"File not found: {path}")
            return
        try:
            self._pktfile = PktFile(path)
            self._pkt_path = path
            if self._pktfile.unpack():
                print(f"Loaded: {path}")
                self._refresh_devices()
                info = self._pktfile.get_info()
                print(f"  Version: {info.get('version', 'unknown')}")
                print(f"  Devices: {info.get('device_count', 0)}")
            else:
                print("Failed to unpack file (unsupported format or version).")
        except Exception as e:
            print(f"Error opening file: {e}")

    def do_save(self, arg):
        """Save the current file. Usage: save [PATH]"""
        if not self._pktfile:
            print("No file is open. Use 'open' first.")
            return
        output_path = arg.strip() or self._pkt_path
        if self._pktfile.repack(output_path):
            print(f"Saved: {output_path}")
        else:
            print("Failed to save file.")

    def do_info(self, arg):
        """Show info about the currently loaded file."""
        if not self._pktfile:
            print("No file loaded.")
            return
        info = self._pktfile.get_info()
        for k, v in info.items():
            if k != "devices":
                print(f"  {k}: {v}")
        print("\n  Devices:")
        for d in info.get("devices", []):
            print(f"    - {d['name']} ({d['type']})")

    # ------------------------------------------------------------------
    # Device interaction (via API)
    # ------------------------------------------------------------------
    def do_device(self, arg):
        """Select a device. Usage: device NAME"""
        name = arg.strip()
        if not name:
            print(f"Current device: {self._current_device or 'none'}")
            return
        if name in self._devices or any(n.lower() == name.lower() for n in self._devices):
            matches = [n for n in self._devices if n.lower() == name.lower()]
            self._current_device = matches[0] if matches else name
            print(f"Selected device: {self._current_device}")
        else:
            print(f"Device '{name}' not found.")

    def do_send(self, arg):
        """Send a CLI command to the selected device via API. Usage: send COMMAND"""
        if not self._current_device:
            print("No device selected. Use 'device NAME' first.")
            return
        if not self._controller.connected:
            print("Not connected to PT API. Start Packet Tracer first.")
            return
        cmd = arg.strip()
        if not cmd:
            return
        output = self._controller.send_cli(self._current_device, cmd)
        if output:
            print(output)
        else:
            print("(no output)")

    # ------------------------------------------------------------------
    # Launcher
    # ------------------------------------------------------------------
    def do_launch(self, arg):
        """Launch Packet Tracer. Usage: launch [FILE]"""
        path = arg.strip() or None
        if launch_pt(path):
            print(f"Launched Packet Tracer" + (f" with {path}" if path else ""))
        else:
            print("Failed to launch Packet Tracer. Is it installed?")
            pt = find_pt_executable()
            if pt:
                print(f"Found at: {pt}")
            else:
                print("PT executable not found in known locations.")

    # ------------------------------------------------------------------
    # Shortcuts
    # ------------------------------------------------------------------
    def do_en(self, arg):
        """Shortcut for enable."""
        return self.do_enable(arg)

    def do_conf(self, arg):
        """Shortcut for configure terminal."""
        return self.do_configure("terminal")

    def do_la(self, arg):
        """Shortcut for launch."""
        return self.do_launch(arg)

    def do_sh(self, arg):
        """Shortcut for show."""
        return self.do_show(arg)

    # ------------------------------------------------------------------
    # Empty line, default, help
    # ------------------------------------------------------------------
    def emptyline(self):
        pass

    def default(self, line):
        # In config mode, treat unknown commands as config lines
        if self._config_mode:
            if self._current_device and self._controller.connected:
                output = self._controller.send_cli(self._current_device, line)
                if output:
                    print(output)
            else:
                print(f"[config] {line}  (not connected to device)")
            return
        print(f"Unknown command: {line}  Type '?' for help.")

    def do_help(self, arg):
        """Show help."""
        print("""
Available commands:
  enable / disable       Enter/exit privileged mode
  configure terminal     Enter configuration mode
  end                    Exit configuration mode
  show devices           List all devices
  show device NAME       Show device details
  show config            Show all device configurations
  show version           Show version info
  open PATH              Open a .pkt/.pka file
  save [PATH]            Save current file
  info                   Show file information
  device NAME            Select a device
  send COMMAND           Send command to selected device via API
  launch [FILE]          Launch Packet Tracer
  exit / quit            Exit the shell
""")
