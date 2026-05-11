"""ptcli — Cisco Packet Tracer Command Line Interface.

Usage:
  ptcli info FILE            Show .pkt/.pka file information
  ptcli unpack FILE [OUT]    Unpack .pkt/.pka to XML
  ptcli configs FILE         Extract device configs
  ptcli repack XML OUT       Repack XML into .pkt/.pka
  ptcli modify FILE DEV CFG  Modify device config in .pkt
  ptcli api                  API client subcommands
  ptcli launch [FILE]        Launch Packet Tracer
  ptcli saves                List saved .pkt files
  ptcli ios [FILE]           Interactive IOS-like shell
"""

import os
import sys
import json
from pathlib import Path
from typing import Optional

import click

from .core.pktfile import PktFile
from .manager.launcher import launch_pt, find_pt_executable, list_saves, get_saves_dir


# ---------------------------------------------------------------------------
# Help formatting
# ---------------------------------------------------------------------------
CONTEXT_SETTINGS = dict(help_option_names=["-h", "--help"])


@click.group(context_settings=CONTEXT_SETTINGS)
@click.version_option(version="1.0.0", prog_name="ptcli")
def main():
    """ptcli — Cisco Packet Tracer Command Line Interface.

    Manage .pkt/.pka files, interact with Packet Tracer devices,
    and run an interactive IOS-like shell.
    """


# ---------------------------------------------------------------------------
# info — display file metadata
# ---------------------------------------------------------------------------
@main.command("info")
@click.argument("file", type=click.Path(exists=True))
@click.option("--json", "as_json", is_flag=True, help="Output as JSON")
def cmd_info(file: str, as_json: bool):
    """Show information about a .pkt/.pka file."""
    pkt = PktFile(file)
    info = pkt.get_info()

    # Try unpack for 7.x files; show meta for 8.0
    if info["pt_version"] == 7:
        pkt.unpack()

    if as_json:
        click.echo(json.dumps(info, indent=2, ensure_ascii=False, default=str))
    else:
        click.secho(f"File:      {info['file']}", fg="green")
        click.echo(f"Size:      {info['size']:,} bytes")
        click.echo(f"Format:    {info['format']}")
        click.echo(f"Devices:   {info['device_count']}")
        if info.get("version"):
            click.echo(f"PT Ver:    {info['version']}")
        if info["devices"]:
            click.echo()
            for d in info["devices"]:
                click.echo(f"  [{d['type']}]  {d['name']}")

    if info["pt_version"] == 8:
        click.secho(
            "\nTip: PT 8.0 files use a different encryption. To interact with them:\n"
            "  1. Launch PT:        ptcli launch <file>\n"
            "  2. Use the API:      ptcli api devices\n"
            "  3. Or try the shell:  ptcli ios <file>",
            fg="yellow",
        )


# ---------------------------------------------------------------------------
# unpack — extract XML from .pkt/.pka
# ---------------------------------------------------------------------------
def _check_pt8(pkt: PktFile):
    """Show error and exit if this is a PT 8.0 file."""
    if pkt.detect_pt_version() == 8:
        click.secho(
            "Error: PT 8.0 files cannot be unpacked directly.\n"
            "Use the Network Controller API instead: ptcli api --help",
            fg="red",
        )
        sys.exit(1)


@main.command("unpack")
@click.argument("file", type=click.Path(exists=True))
@click.argument("output", type=click.Path(), required=False)
@click.option("--stdout", is_flag=True, help="Print XML to stdout")
def cmd_unpack(file: str, output: Optional[str], stdout: bool):
    """Unpack a .pkt/.pka file to XML (PT 7.x only)."""
    pkt = PktFile(file)
    _check_pt8(pkt)
    if not pkt.unpack():
        click.secho("Error: failed to unpack file.", fg="red")
        sys.exit(1)

    xml = pkt.xml_text
    if xml is None:
        click.secho("Error: no XML content extracted.", fg="red")
        sys.exit(1)

    if stdout or not output:
        click.echo(xml)
    else:
        Path(output).write_text(xml, encoding="utf-8")
        click.secho(f"XML written to: {output}", fg="green")


# ---------------------------------------------------------------------------
# configs — extract device configurations
# ---------------------------------------------------------------------------
@main.command("configs")
@click.argument("file", type=click.Path(exists=True))
@click.option("-d", "--device", default=None, help="Extract config for a specific device")
@click.option("-o", "--output", type=click.Path(), default=None, help="Output directory")
def cmd_configs(file: str, device: Optional[str], output: Optional[str]):
    """Extract device configurations from a .pkt/.pka file (PT 7.x only)."""
    pkt = PktFile(file)
    _check_pt8(pkt)
    if not pkt.unpack():
        click.secho("Error: failed to unpack file.", fg="red")
        sys.exit(1)

    configs = pkt.extract_configs()
    if not configs:
        click.secho("No device configurations found.", fg="yellow")
        return

    if device:
        # Fuzzy match
        matches = [n for n in configs if device.lower() in n.lower()]
        if not matches:
            click.secho(f"Device '{device}' not found.", fg="red")
            sys.exit(1)
        for name in matches:
            if output:
                out_path = Path(output) / f"{name}.cfg"
                out_path.parent.mkdir(parents=True, exist_ok=True)
                out_path.write_text(configs[name], encoding="utf-8")
                click.secho(f"  → {out_path}", fg="green")
            else:
                click.secho(f"! === {name} ===", fg="cyan")
                click.echo(configs[name])
    else:
        if output:
            out_dir = Path(output)
            out_dir.mkdir(parents=True, exist_ok=True)
            for name, cfg in configs.items():
                safe = "".join(c for c in name if c.isalnum() or c in "._- ")
                (out_dir / f"{safe.strip()}.cfg").write_text(cfg, encoding="utf-8")
            click.secho(f"Extracted {len(configs)} configs to: {output}", fg="green")
        else:
            for name, cfg in configs.items():
                click.secho(f"\n! ====== {name} ======", fg="cyan")
                click.echo(cfg)


# ---------------------------------------------------------------------------
# repack — rebuild .pkt/.pka from XML
# ---------------------------------------------------------------------------
@main.command("repack")
@click.argument("xml_file", type=click.Path(exists=True))
@click.argument("output", type=click.Path())
def cmd_repack(xml_file: str, output: str):
    """Repack an XML file back into a .pkt/.pka file."""
    pkt = PktFile.__new__(PktFile)  # skip __init__
    pkt._xml_content = Path(xml_file).read_bytes()
    pkt.buffer = bytearray()

    if pkt.repack(output):
        click.secho(f"Repacked: {output}", fg="green")
    else:
        click.secho("Error: repacking failed.", fg="red")
        sys.exit(1)


# ---------------------------------------------------------------------------
# modify — change device config in .pkt
# ---------------------------------------------------------------------------
@main.command("modify")
@click.argument("file", type=click.Path(exists=True))
@click.argument("device")
@click.argument("config_file", type=click.Path(exists=True))
@click.option("-o", "--output", type=click.Path(), default=None, help="Output path (default: overwrite)")
def cmd_modify(file: str, device: str, config_file: str, output: Optional[str]):
    """Modify a device's configuration in a .pkt/.pka file (PT 7.x only)."""
    pkt = PktFile(file)
    _check_pt8(pkt)
    if not pkt.unpack():
        click.secho("Error: failed to unpack file.", fg="red")
        sys.exit(1)

    new_config = Path(config_file).read_text(encoding="utf-8")

    # Fuzzy match device name
    configs = pkt.extract_configs()
    matches = [n for n in configs if device.lower() in n.lower()]
    if not matches:
        click.secho(f"Device '{device}' not found in file.", fg="red")
        sys.exit(1)
    target = matches[0]

    if pkt.modify_config(target, new_config):
        out_path = output or file
        if pkt.repack(out_path):
            click.secho(f"Modified '{target}' config → {out_path}", fg="green")
        else:
            click.secho("Error: repacking failed.", fg="red")
            sys.exit(1)
    else:
        click.secho(f"Failed to modify '{target}'.", fg="red")
        sys.exit(1)


# ---------------------------------------------------------------------------
# launch — start Packet Tracer
# ---------------------------------------------------------------------------
@main.command("launch")
@click.argument("file", type=click.Path(), required=False)
@click.option("--path-only", is_flag=True, help="Only print PT path, don't launch")
def cmd_launch(file: Optional[str], path_only: bool):
    """Launch Packet Tracer, optionally opening a .pkt file."""
    exe = find_pt_executable()
    if path_only:
        if exe:
            click.echo(exe)
        else:
            click.secho("Packet Tracer not found.", fg="yellow")
            sys.exit(1)
        return

    if exe is None:
        click.secho("Packet Tracer executable not found.", fg="red")
        click.echo("Search locations checked:")
        click.echo("  - C:\\Program Files\\Cisco Packet Tracer *")
        click.echo("  - C:\\Users\\<you>\\Cisco Packet Tracer 8.0")
        click.echo("  - PATH directories")
        sys.exit(1)

    if launch_pt(file):
        click.secho(f"Launched Packet Tracer", fg="green")
    else:
        click.secho("Failed to launch.", fg="red")
        sys.exit(1)


# ---------------------------------------------------------------------------
# saves — list saved .pkt files
# ---------------------------------------------------------------------------
@main.command("saves")
@click.option("--path-only", is_flag=True, help="Only print saves directory")
@click.option("--json", "as_json", is_flag=True, help="Output as JSON")
def cmd_saves(path_only: bool, as_json: bool):
    """List saved Packet Tracer files."""
    saves_dir = get_saves_dir()
    if path_only:
        if saves_dir:
            click.echo(saves_dir)
        else:
            click.secho("Saves directory not found.", fg="yellow")
            sys.exit(1)
        return

    if not saves_dir:
        click.secho("Saves directory not found.", fg="yellow")
        sys.exit(1)

    files = list_saves()
    if as_json:
        click.echo(json.dumps(files, indent=2, ensure_ascii=False, default=str))
    else:
        click.secho(f"Saves directory: {saves_dir}\n", fg="green")
        for f in files:
            import datetime

            dt = datetime.datetime.fromtimestamp(f["modified"])
            click.echo(f"  {f['name']:<40} {f['size']:>10,}B  {dt.strftime('%Y-%m-%d %H:%M')}")


# ---------------------------------------------------------------------------
# api — Network Controller API subcommands
# ---------------------------------------------------------------------------
@main.group("api")
def cmd_api():
    """Interact with Packet Tracer's Network Controller API.

    PT must be running with 'External Network Access' enabled
    (Menu → Preferences → Miscellaneous).
    """


@cmd_api.command("devices")
@click.option("--host", default="127.0.0.1", help="PT API host")
@click.option("--port", default=58000, help="PT API port")
def api_devices(host: str, port: int):
    """List devices in the current PT topology."""
    from .api.controller import PTController

    pt = PTController(host=host, port=port)
    if not pt.connected:
        click.secho("Cannot connect to Packet Tracer API.", fg="red")
        click.echo("Ensure PT is running and External Network Access is enabled.")
        sys.exit(1)

    devices = pt.list_devices()
    if not devices:
        click.echo("No devices found in the current topology.")
        return

    for d in devices:
        name = d.get("name", d.get("id", "?"))
        dtype = d.get("type", "?")
        click.secho(f"  [{dtype}] {name}", fg="green")


@cmd_api.command("send")
@click.argument("device")
@click.argument("command")
@click.option("--host", default="127.0.0.1", help="PT API host")
@click.option("--port", default=58000, help="PT API port")
def api_send(device: str, command: str, host: str, port: int):
    """Send a CLI command to a device via the PT API."""
    from .api.controller import PTController

    pt = PTController(host=host, port=port)
    if not pt.connected:
        click.secho("Cannot connect to Packet Tracer API.", fg="red")
        sys.exit(1)

    output = pt.send_cli(device, command)
    if output:
        click.echo(output)
    else:
        click.secho("No output (device not found or command failed).", fg="yellow")


@cmd_api.command("config")
@click.argument("device")
@click.option("--host", default="127.0.0.1", help="PT API host")
@click.option("--port", default=58000, help="PT API port")
def api_config(device: str, host: str, port: int):
    """Get running-config of a device via the PT API."""
    from .api.controller import PTController

    pt = PTController(host=host, port=port)
    if not pt.connected:
        click.secho("Cannot connect to Packet Tracer API.", fg="red")
        sys.exit(1)

    config = pt.get_device_config(device)
    if config:
        click.echo(config)
    else:
        click.secho("No config returned.", fg="yellow")


# ---------------------------------------------------------------------------
# ios — interactive IOS-like shell
# ---------------------------------------------------------------------------
@main.command("ios")
@click.argument("file", type=click.Path(), required=False)
@click.option("--host", default="127.0.0.1", help="PT API host")
@click.option("--port", default=58000, help="PT API port")
def cmd_ios(file: Optional[str], host: str, port: int):
    """Start an interactive Cisco IOS-like shell."""
    from .api.controller import PTController
    from .ios.shell import IOSShell

    pt = PTController(host=host, port=port)
    if file and not os.path.isfile(file):
        click.secho(f"File not found: {file}", fg="red")
        sys.exit(1)

    shell = IOSShell(controller=pt, pkt_path=file)
    try:
        shell.cmdloop()
    except KeyboardInterrupt:
        click.echo("\nExiting...")


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    main()
