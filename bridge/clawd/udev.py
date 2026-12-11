"""Optional udev rule giving the person at the computer access to Clawd's USB port (Linux).

Without it, Linux only lets root and the dialout group open /dev/ttyACM*. The rule is
narrower than dialout: it matches this one Clawd (by its USB serial number) and uses
the standard `uaccess` tag, the one Linux already uses for webcams, sound cards and
security keys, so only the user logged in at the screen gets access, and only while
logged in. It also tells ModemManager not to probe Clawd as a modem.
"""
import os
import subprocess
import sys
from pathlib import Path

RULE_FILE = Path("/etc/udev/rules.d/70-clawd.rules")  # before 73-seat-late, which applies uaccess
VID, PID = 0x303A, 0x1001  # ESP32-C3 built-in USB serial


def applies():
    return sys.platform.startswith("linux")


def nixos():
    return Path("/etc/NIXOS").exists()


def installed():
    return RULE_FILE.exists()


def clawd_ports():
    """[(device path, USB serial number)] for every ESP32-C3 plugged in."""
    try:
        from serial.tools import list_ports
    except ImportError:
        return []
    return [(p.device, p.serial_number) for p in list_ports.comports()
            if p.vid == VID and p.pid == PID and p.serial_number]


def rule_line(serial):
    return (f'SUBSYSTEM=="tty", ATTRS{{idVendor}}=="{VID:04x}", ATTRS{{idProduct}}=="{PID:04x}", '
            f'ATTRS{{serial}}=="{serial}", TAG+="uaccess", ENV{{ID_MM_DEVICE_IGNORE}}="1"')


def rule_text(serial):
    return (
        "# Clawd, the desk buddy for Claude Code: https://github.com/alexpill/clawd\n"
        "# Lets the user logged in at this screen use the Clawd with this serial number over\n"
        "# USB (standard `uaccess` tag), and keeps ModemManager from probing it as a modem.\n"
        "# Installed by `clawd setup`. Remove with `clawd uninstall`, or:\n"
        f"#   sudo rm {RULE_FILE} && sudo udevadm control --reload\n"
        f"{rule_line(serial)}\n"
    )


def nixos_snippet(serial):
    # extraRules would land in 99-local.rules, too late for uaccess: ship a 70- file instead.
    return (
        "services.udev.packages = [\n"
        "  (pkgs.writeTextDir \"etc/udev/rules.d/70-clawd.rules\" ''\n"
        f"    {rule_line(serial)}\n"
        "  '')\n"
        "];"
    )


INSTALL_CMDS = [
    ["sudo", "tee", str(RULE_FILE)],
    ["sudo", "udevadm", "control", "--reload"],
    ["sudo", "udevadm", "trigger", "--action=change", "--subsystem-match=tty",
     f"--property-match=ID_VENDOR_ID={VID:04x}"],
]
REMOVE_CMDS = [
    ["sudo", "rm", "-f", str(RULE_FILE)],
    ["sudo", "udevadm", "control", "--reload"],
]


def show(cmds):
    return "\n".join("    " + " ".join(c) + (" < (the file above)" if c[1] == "tee" else "") for c in cmds)


def _run(cmds, text=None):
    for cmd in cmds:
        r = subprocess.run(cmd, input=text if cmd[1] == "tee" else None, text=True,
                           stdout=subprocess.DEVNULL)
        if r.returncode != 0:
            return False, f"`{' '.join(cmd)}` failed"
    return True, None


def install(serial):
    return _run(INSTALL_CMDS, rule_text(serial))


def remove():
    return _run(REMOVE_CMDS)


def port_accessible(path):
    return os.access(path, os.R_OK | os.W_OK)


def manager_groups():
    """Groups of this user's systemd manager, which the service inherits, or None.

    It keeps the groups it started with: after `usermod -aG dialout`, a new
    terminal has dialout, the service does not until every session is closed."""
    for pid in filter(str.isdigit, os.listdir("/proc")):
        try:
            if os.stat(f"/proc/{pid}").st_uid != os.getuid():
                continue
            cmd = Path(f"/proc/{pid}/cmdline").read_bytes().split(b"\0")
            if not (cmd[0].endswith(b"/systemd") and b"--user" in cmd[1:]):
                continue
            for line in Path(f"/proc/{pid}/status").read_text().splitlines():
                if line.startswith("Groups:"):
                    return {int(g) for g in line.split()[1:]}
        except (OSError, IndexError):
            continue
    return None


def only_this_terminal(path):
    """True if this terminal opens the port through a group the service lacks."""
    gid = os.stat(path).st_gid
    groups = manager_groups()
    mine = set(os.getgroups()) | {os.getegid()}  # `newgrp dialout` only changes the egid
    return groups is not None and gid in mine and gid not in groups
