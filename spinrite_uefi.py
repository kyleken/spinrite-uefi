#!/usr/bin/env python3
"""spinrite-uefi: make a SpinRite boot stick start on UEFI-only PCs.

SpinRite 6.x is a DOS program, and DOS needs a PC BIOS. This tool adds ReBIOS
(https://github.com/ReBIOS-Project/ReBIOS), an open-source UEFI application
that recreates a PC BIOS, to a SpinRite USB stick you have already made with
SpinRite's own Windows program. A UEFI-only PC then starts ReBIOS from the
stick, and ReBIOS boots the stick's DOS and SpinRite.

The tool only adds files. It never formats, repartitions, or writes to a raw
disk, and it does not touch SPINRITE.EXE or the DOS files:

    <stick>/EFI/BOOT/BOOTX64.EFI          ReBIOS, the name UEFI firmware looks for
    <stick>/EFI/BOOT/rebios.ini           ReBIOS settings
    <stick>/EFI/BOOT/spinrite-uefi.json   what this tool installed, for verify/remove
    <stick>/UEFIBOOT.TXT                  notes for when you are at the PC

Usage:
    python spinrite_uefi.py install [STICK]   add ReBIOS to the stick
    python spinrite_uefi.py verify  [STICK]   check a stick prepared earlier
    python spinrite_uefi.py remove  [STICK]   take the added files off again
    python spinrite_uefi.py find              list the SpinRite sticks it can see

STICK is the stick's drive or mount point (E:\\, /Volumes/SPINRITE,
/media/you/SPINRITE). Leave it out and the tool looks for a mounted drive
with SPINRITE.EXE on it.

Python 3.8 or later, no extra packages. Windows, macOS, and Linux.
Documentation: https://github.com/kyleken/spinrite-uefi
License: 0BSD.

This tool is not affiliated with Gibson Research Corporation or the ReBIOS
project. SpinRite is a trademark of Gibson Research Corporation.
"""

import argparse
import datetime
import hashlib
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import urllib.error
import urllib.request

TOOL_VERSION = "1.0.0"

TOOL_HOME = "https://github.com/kyleken/spinrite-uefi"

REBIOS_REPO = "https://github.com/ReBIOS-Project/ReBIOS"
URL_LATEST = REBIOS_REPO + "/releases/latest/download/rebios.efi"
URL_TAGGED = REBIOS_REPO + "/releases/download/{tag}/rebios.efi"

EFI_NAME = "BOOTX64.EFI"
INI_NAME = "rebios.ini"
MANIFEST_NAME = "spinrite-uefi.json"
BACKUP_NAME = "BOOTX64.BAK"
NOTES_NAME = "UEFIBOOT.TXT"

MAX_EFI_SIZE = 32 * 1024 * 1024
MIN_EFI_SIZE = 64 * 1024
SPARE_SPACE = 1024 * 1024

# What a FAT volume is called by Windows, Linux, and macOS.
FAT_NAMES = {"fat", "fat12", "fat16", "fat32", "vfat", "msdos"}

INI_TEXT = """\
; ReBIOS settings for this SpinRite stick, written by spinrite-uefi.
; Every setting: https://github.com/ReBIOS-Project/ReBIOS#options
; Lines that start with ";" are switched off.

; Boot the DOS on this same stick.
boot_drive = self

; Troubleshooting: show ReBIOS's messages and its list of drives at startup.
;verbose = true

; Troubleshooting: keep a log in memory, and write it to
; EFI\\BOOT\\rebios-last.log at the next start from this stick. After a hang,
; restart with the reset button rather than powering off, then boot the stick
; again.
;save_log = ram

; Show SpinRite's text screen in a 4:3 shape rather than stretched to fill a
; wide screen. Only applies where ReBIOS has to emulate the VGA.
;vga_scaling = aspect

; If the screen stays black or garbled, force the emulated VGA.
;vga_emulation = always
"""

NOTES_TEXT = """\
SPINRITE ON A UEFI-ONLY PC
==========================
This stick was prepared with spinrite-uefi {tool} on {date}.
It carries ReBIOS {rebios} ({repo})
as EFI\\BOOT\\BOOTX64.EFI. ReBIOS gives DOS the PC BIOS it needs.

BEFORE YOU CHANGE FIRMWARE SETTINGS
  If Windows on this PC uses BitLocker or "device encryption", have your
  recovery key to hand (or suspend BitLocker first). Windows will usually
  ask for the key after Secure Boot has been switched off.

IN THE PC'S FIRMWARE SETUP (often F2, Del, F10 or Esc at power-on)
  1. Secure Boot:                         OFF
  2. Virtualization (Intel VT-x / AMD SVM): ON
  3. IOMMU (Intel VT-d / AMD-Vi / "IOMMU"): ON

TO START SPINRITE
  Open the boot menu (often F12, F9, F8 or Esc) and pick this stick's
  "UEFI" entry. ReBIOS starts, then DOS and SpinRite as usual.

IF SOMETHING GOES WRONG
  - ReBIOS prints what it is missing (virtualization, IOMMU) and returns
    to the firmware. Fix that setting and try again.
  - The stick is not offered as a UEFI device: use the two-stick method
    in docs/alternatives.md at {home}
  - Nothing boots after ReBIOS starts: press Esc when SeaBIOS shows its
    prompt and pick the stick from its boot menu.
  - SpinRite does not list an internal drive: firmware set to RAID, RST
    or VMD storage mode hides drives from DOS. AHCI mode shows them, but
    Windows installed under the other mode may not start until you
    change it back.
  - For more detail, edit EFI\\BOOT\\rebios.ini and remove the ";" in
    front of "verbose = true".

WHEN YOU ARE DONE
  Switch Secure Boot back on, and put the storage mode back if you
  changed it, before starting Windows.
"""

CHECKLIST = """\
At the PC you want to run SpinRite on:
  1. If Windows there uses BitLocker or device encryption, get the recovery
     key first: Windows usually asks for it once Secure Boot is off.
  2. In firmware setup: Secure Boot OFF, virtualization (VT-x / SVM) ON,
     IOMMU (VT-d / AMD-Vi) ON.
  3. Open the boot menu and choose the stick's UEFI entry.
The same notes are on the stick as {notes}."""


class Problem(Exception):
    """Something the user has to sort out; printed without a traceback."""


def say(text=""):
    print(text)
    sys.stdout.flush()


# --------------------------------------------------------------------------
# Paths on the stick. FAT ignores case, but a test directory or an oddly
# mounted stick may not, so existing names are matched whatever their case.
# --------------------------------------------------------------------------

def find_entry(directory, name):
    """The entry of `directory` called `name`, case aside, or None."""
    try:
        entries = os.listdir(directory)
    except OSError:
        return None
    if name in entries:
        return os.path.join(directory, name)
    wanted = name.lower()
    for entry in entries:
        if entry.lower() == wanted:
            return os.path.join(directory, entry)
    return None


def resolve(root, *parts):
    """`root/parts...`, using the case of whatever already exists."""
    path = root
    for part in parts:
        path = find_entry(path, part) or os.path.join(path, part)
    return path


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


def read_file(path):
    with open(path, "rb") as handle:
        return handle.read()


def write_file(path, data):
    """Write through a temporary file, flush it to the stick, read it back."""
    temp = path + ".new"
    try:
        with open(temp, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp, path)
    except OSError as error:
        try:
            os.remove(temp)
        except OSError:
            pass
        raise Problem("Could not write %s: %s" % (path, error))
    if read_file(path) != data:
        raise Problem(
            "%s does not read back as written. The stick may be failing: "
            "try another one." % path
        )


def remove_quietly(path):
    try:
        os.remove(path)
        return True
    except FileNotFoundError:
        return False
    except OSError as error:
        raise Problem("Could not remove %s: %s" % (path, error))


def remove_with_sidecar(path):
    """Remove a file and the "._name" companion macOS may have put beside it
    on a FAT volume, which would otherwise keep its folder from being tidied."""
    removed = remove_quietly(path)
    directory, name = os.path.split(path)
    sidecar = os.path.join(directory, "._" + name)
    if os.path.isfile(sidecar):
        remove_quietly(sidecar)
    return removed


def flush_to_disk():
    if hasattr(os, "sync"):
        try:
            os.sync()
        except OSError:
            pass


# --------------------------------------------------------------------------
# What kind of volume a path is on.
# --------------------------------------------------------------------------

def windows_drive_type(root):
    """GetDriveType's answer for a drive root: 2 removable, 3 fixed, ..."""
    try:
        import ctypes

        return ctypes.windll.kernel32.GetDriveTypeW(ctypes.c_wchar_p(root))
    except Exception:
        return 0


def windows_volume(root):
    """(file system, label) of a Windows drive root, None where unknown."""
    try:
        import ctypes

        kernel32 = ctypes.windll.kernel32
        # SEM_FAILCRITICALERRORS: no "insert a disk" box for empty readers.
        previous = kernel32.SetErrorMode(1)
        try:
            label = ctypes.create_unicode_buffer(261)
            fs_name = ctypes.create_unicode_buffer(261)
            ok = kernel32.GetVolumeInformationW(
                ctypes.c_wchar_p(root), label, 261, None, None, None, fs_name, 261
            )
        finally:
            kernel32.SetErrorMode(previous)
        if not ok:
            return None, None
        return fs_name.value or None, label.value or None
    except Exception:
        return None, None


def unescape_mount(text):
    return re.sub(r"\\([0-7]{3})", lambda m: chr(int(m.group(1), 8)), text)


def linux_mounts():
    """[(mount point, file system)] from /proc/mounts."""
    mounts = []
    try:
        with open("/proc/mounts", "r", encoding="utf-8", errors="replace") as handle:
            for line in handle:
                fields = line.split()
                if len(fields) >= 3:
                    mounts.append((unescape_mount(fields[1]), fields[2]))
    except OSError:
        pass
    return mounts


def mac_mounts():
    """[(mount point, file system)] from the `mount` command."""
    mounts = []
    try:
        output = subprocess.run(
            ["mount"], capture_output=True, text=True, timeout=10
        ).stdout
    except (OSError, subprocess.SubprocessError):
        return mounts
    for line in output.splitlines():
        match = re.match(r"^.+? on (.+) \(([^,)]+)", line)
        if match:
            mounts.append((match.group(1), match.group(2)))
    return mounts


def posix_mounts():
    if sys.platform == "darwin":
        return mac_mounts()
    return linux_mounts()


def volume_info(root):
    """{"fs": name or None, "label": text or None, "is_root": bool or None}."""
    info = {"fs": None, "label": None, "is_root": None}
    if os.name == "nt":
        drive, tail = os.path.splitdrive(os.path.abspath(root))
        info["is_root"] = tail in ("\\", "/", "")
        if drive:
            info["fs"], info["label"] = windows_volume(drive + "\\")
        return info
    real = os.path.realpath(root)
    best = None
    for mount_point, fs_name in posix_mounts():
        mount_real = os.path.realpath(mount_point)
        if real == mount_real or real.startswith(mount_real.rstrip("/") + "/"):
            if best is None or len(mount_real) >= len(best[0]):
                best = (mount_real, fs_name)
    if best:
        info["fs"] = best[1]
        info["is_root"] = best[0] == real
        info["label"] = os.path.basename(real) or None
    return info


def is_fat(fs_name):
    return fs_name is not None and fs_name.lower() in FAT_NAMES


def describe_volume(root):
    info = volume_info(root)
    parts = []
    if info["label"]:
        parts.append('"%s"' % info["label"])
    if info["fs"]:
        parts.append(info["fs"].upper() if is_fat(info["fs"]) else info["fs"])
    try:
        usage = shutil.disk_usage(root)
        parts.append("%.1f GB" % (usage.total / 1e9) if usage.total >= 1e9
                     else "%d MB" % (usage.total // 10**6))
    except OSError:
        pass
    return ", ".join(parts)


# --------------------------------------------------------------------------
# Finding the stick.
# --------------------------------------------------------------------------

def has_spinrite(root):
    path = find_entry(root, "SPINRITE.EXE")
    return path is not None and os.path.isfile(path)


def candidate_roots():
    roots = []
    if os.name == "nt":
        for letter in "ABCDEFGHIJKLMNOPQRSTUVWXYZ":
            root = letter + ":\\"
            # 2: removable, 3: fixed (some USB sticks report as fixed).
            if windows_drive_type(root) in (2, 3):
                roots.append(root)
    else:
        # SpinRite makes FAT sticks; other volumes are only used when named.
        for mount_point, fs_name in posix_mounts():
            if is_fat(fs_name) and mount_point != "/":
                roots.append(mount_point)
    return roots


def find_sticks():
    found = []
    for root in candidate_roots():
        try:
            if os.path.isdir(root) and has_spinrite(root):
                found.append(root)
        except OSError:
            continue
    return found


def pick_stick(argument):
    """The stick's root directory, from the command line or by looking."""
    if argument:
        root = argument
        if os.name == "nt" and re.fullmatch(r"[A-Za-z]:?", root):
            root = root[0].upper() + ":\\"
        if not os.path.isdir(root):
            raise Problem(
                "%s is not a drive or folder I can open. Is the stick plugged "
                "in and mounted?" % argument
            )
        return os.path.abspath(root)
    sticks = find_sticks()
    if not sticks:
        raise Problem(
            "I found no mounted drive with SPINRITE.EXE on it.\n"
            "Plug in the boot stick that SpinRite's Windows program made, or "
            "name the drive yourself:\n"
            "    python spinrite_uefi.py install E:\\"
        )
    if len(sticks) > 1:
        lines = ["More than one drive has SPINRITE.EXE on it:"]
        lines += ["    %s  (%s)" % (s, describe_volume(s)) for s in sticks]
        lines.append("Name the one you mean, e.g.  python spinrite_uefi.py "
                     "install %s" % sticks[0])
        raise Problem("\n".join(lines))
    return sticks[0]


# --------------------------------------------------------------------------
# Is this a stick it is right to write to?
# --------------------------------------------------------------------------

def is_system_location(root):
    """Whether `root` is plainly not a USB stick: the drive Windows runs
    from, or the root or home directory elsewhere."""
    real = os.path.realpath(root)
    if os.name == "nt":
        system_drive = os.environ.get("SystemDrive", "C:").upper()
        return os.path.splitdrive(real)[0].upper() == system_drive
    return real == "/" or real == os.path.realpath(os.path.expanduser("~"))


def check_not_system_volume(root):
    """Refuse the OS's own drive and anything that looks like a PC's ESP."""
    if is_system_location(root):
        if os.name == "nt":
            raise Problem(
                "%s is the drive Windows runs from, not a USB stick." % root
            )
        raise Problem("%s is not a USB stick." % root)
    efi_dir = find_entry(root, "EFI")
    if efi_dir and os.path.isdir(efi_dir):
        others = [
            name for name in os.listdir(efi_dir)
            if name.lower() != "boot" and os.path.isdir(os.path.join(efi_dir, name))
        ]
        if others:
            raise Problem(
                "%s already holds boot files for something else (EFI%s%s).\n"
                "That looks like a computer's own EFI system partition or "
                "another boot stick, so I am leaving it alone."
                % (root, os.sep, others[0])
            )


def check_stick(root, force):
    """Raise Problem for a wrong target; return a list of warnings."""
    warnings = []
    check_not_system_volume(root)

    if not has_spinrite(root):
        message = (
            "There is no SPINRITE.EXE on %s, so it does not look like a "
            "SpinRite boot stick." % root
        )
        if not force:
            raise Problem(
                message + "\nMake the stick with SpinRite's Windows program "
                "first. To prepare another DOS boot stick anyway (GRC's free "
                "BootAble, for example), add --force."
            )
        warnings.append(message)

    for dos_file in ("KERNEL.SYS", "COMMAND.COM"):
        if find_entry(root, dos_file) is None:
            warnings.append(
                "%s is not on the stick. If this is not a FreeDOS stick made "
                "by SpinRite, that may be fine; otherwise re-create the stick."
                % dos_file
            )

    info = volume_info(root)
    if info["fs"] is None:
        warnings.append(
            "I could not tell which file system the stick uses. UEFI firmware "
            "needs it to be FAT (FAT12, FAT16 or FAT32)."
        )
    elif not is_fat(info["fs"]):
        message = (
            "The stick's file system is %s. UEFI firmware only has to read "
            "FAT, and SpinRite makes FAT sticks, so this is probably not the "
            "right drive." % info["fs"]
        )
        if not force:
            raise Problem(message + "\nAdd --force to use it anyway.")
        warnings.append(message)
    if info["is_root"] is False:
        message = (
            "%s is a folder inside a drive, not the top of one. UEFI firmware "
            "only looks for EFI\\BOOT at the top of the stick." % root
        )
        if not force:
            raise Problem(message + "\nGive the drive itself, or add --force.")
        warnings.append(message)
    return warnings


# --------------------------------------------------------------------------
# The ReBIOS binary.
# --------------------------------------------------------------------------

def inspect_efi(data):
    """Check that `data` is a 64-bit x86 UEFI application; return its ReBIOS
    version, or None if it does not identify itself as ReBIOS."""
    if len(data) < MIN_EFI_SIZE:
        raise Problem("The EFI file is only %d bytes: not a real ReBIOS." % len(data))
    if len(data) > MAX_EFI_SIZE:
        raise Problem("The EFI file is implausibly large (%d bytes)." % len(data))
    if data[:2] != b"MZ":
        if data.lstrip()[:1] in (b"<", b"{"):
            raise Problem(
                "The download is a web page, not the EFI file. Check your "
                "connection, or download rebios.efi yourself and pass it "
                "with --efi."
            )
        raise Problem("The EFI file does not start with a PE header (MZ).")
    pe_offset = struct.unpack_from("<I", data, 0x3C)[0]
    if pe_offset + 24 + 70 > len(data) or data[pe_offset:pe_offset + 4] != b"PE\0\0":
        raise Problem("The EFI file has no valid PE signature.")
    machine = struct.unpack_from("<H", data, pe_offset + 4)[0]
    optional = pe_offset + 24
    magic = struct.unpack_from("<H", data, optional)[0]
    subsystem = struct.unpack_from("<H", data, optional + 68)[0]
    if machine != 0x8664 or magic != 0x20B:
        raise Problem(
            "The EFI file is not built for 64-bit x86 PCs (machine %#06x)."
            % machine
        )
    if subsystem != 10:
        raise Problem(
            "The file is a 64-bit program but not a UEFI application "
            "(subsystem %d)." % subsystem
        )
    match = re.search(rb"ReBIOS-(\d+\.\d+\.\d+)", data)
    return match.group(1).decode("ascii") if match else None


def download(url):
    say("Downloading %s" % url)
    request = urllib.request.Request(
        url, headers={"User-Agent": "spinrite-uefi/" + TOOL_VERSION}
    )
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            chunks = []
            total = 0
            while True:
                chunk = response.read(65536)
                if not chunk:
                    break
                total += len(chunk)
                if total > MAX_EFI_SIZE:
                    raise Problem("The download is far larger than ReBIOS should be.")
                chunks.append(chunk)
    except urllib.error.HTTPError as error:
        if error.code == 404:
            raise Problem(
                "GitHub has no such file (%s). If you gave --version, check "
                "the tag at %s/releases" % (url, REBIOS_REPO)
            )
        raise Problem("The download failed: HTTP %d %s" % (error.code, error.reason))
    except (urllib.error.URLError, OSError) as error:
        reason = getattr(error, "reason", error)
        raise Problem(
            "The download failed: %s\n"
            "On a computer without internet access, download rebios.efi from\n"
            "    %s/releases\n"
            "on another one and pass it with  --efi rebios.efi" % (reason, REBIOS_REPO)
        )
    return b"".join(chunks)


def obtain_efi(args):
    """(data, source description, ReBIOS version or None)."""
    if args.efi:
        try:
            data = read_file(args.efi)
        except OSError as error:
            raise Problem("Could not read %s: %s" % (args.efi, error))
        source = os.path.abspath(args.efi)
    else:
        if args.version:
            tag = args.version if args.version.startswith("v") else "v" + args.version
            url = URL_TAGGED.format(tag=tag)
        else:
            url = os.environ.get("SPINRITE_UEFI_URL") or URL_LATEST
        data = download(url)
        source = url
    version = inspect_efi(data)
    return data, source, version


# --------------------------------------------------------------------------
# The manifest: what this tool put on the stick.
# --------------------------------------------------------------------------

def load_manifest(boot_dir):
    path = find_entry(boot_dir, MANIFEST_NAME)
    if path is None:
        return None
    try:
        manifest = json.loads(read_file(path).decode("utf-8"))
    except (OSError, ValueError):
        return None
    return manifest if isinstance(manifest, dict) else None


def confirm(question, assume_yes):
    if assume_yes:
        return True
    if not sys.stdin or not sys.stdin.isatty():
        raise Problem(
            "I need a yes to go on, and there is no keyboard to ask. Run the "
            "command again with --yes."
        )
    try:
        answer = input(question + " [y/N] ").strip().lower()
    except EOFError:
        return False
    return answer in ("y", "yes")


# --------------------------------------------------------------------------
# install
# --------------------------------------------------------------------------

def command_install(args):
    root = pick_stick(args.stick)
    warnings = check_stick(root, args.force)
    data, source, rebios_version = obtain_efi(args)
    digest = sha256_bytes(data)

    if rebios_version is None:
        warnings.append(
            "The EFI file does not identify itself as ReBIOS. It is a valid "
            "64-bit UEFI application, so I will install it as given."
        )

    try:
        free = shutil.disk_usage(root).free
    except OSError:
        free = None
    if free is not None and free < len(data) + SPARE_SPACE:
        raise Problem(
            "The stick has only %d KB free; ReBIOS needs about %d KB."
            % (free // 1024, (len(data) + SPARE_SPACE) // 1024)
        )

    boot_dir = resolve(root, "EFI", "BOOT")
    efi_path = resolve(boot_dir, EFI_NAME)
    ini_path = resolve(boot_dir, INI_NAME)
    old_manifest = load_manifest(boot_dir) if os.path.isdir(boot_dir) else None

    say()
    say("SpinRite stick:  %s  (%s)" % (root, describe_volume(root)))
    say("ReBIOS:          %s, %d KB" % (rebios_version or "unknown version",
                                        len(data) // 1024))
    say("SHA-256:         %s" % digest)
    for warning in warnings:
        say()
        say("Note: " + warning)
    say()
    say("I will add EFI%sBOOT%s%s, %s and %s to the stick. Nothing else on it "
        "is changed." % (os.sep, os.sep, EFI_NAME, INI_NAME, NOTES_NAME))
    if not confirm("Go ahead?", args.yes):
        say("Nothing was changed.")
        return 1

    try:
        os.makedirs(boot_dir, exist_ok=True)
    except OSError as error:
        raise Problem(
            "Could not create %s: %s\nIs the stick write-protected or mounted "
            "read-only?" % (boot_dir, error)
        )

    # Keep a boot file somebody else put there, once.
    backup = old_manifest.get("backup") if old_manifest else None
    if os.path.isfile(efi_path):
        existing = sha256_bytes(read_file(efi_path))
        ours = old_manifest is not None and existing == old_manifest.get("efi_sha256")
        if not ours and existing != digest:
            backup_path = resolve(boot_dir, BACKUP_NAME)
            if not os.path.exists(backup_path):
                shutil.copyfile(efi_path, backup_path)
                backup = BACKUP_NAME
                say("Kept the boot file that was already there as %s."
                    % BACKUP_NAME)

    write_file(efi_path, data)

    # Settings: write ours unless the user has edited theirs.
    ini_bytes = INI_TEXT.replace("\n", "\r\n").encode("ascii")
    ini_sha = sha256_bytes(ini_bytes)
    if os.path.isfile(ini_path) and not args.reset_config:
        current = sha256_bytes(read_file(ini_path))
        known = old_manifest.get("ini_sha256") if old_manifest else None
        if current in (ini_sha, known):
            write_file(ini_path, ini_bytes)
        else:
            ini_sha = known
            say("Kept your edited %s (use --reset-config to replace it)."
                % INI_NAME)
    else:
        write_file(ini_path, ini_bytes)

    today = datetime.date.today().isoformat()
    notes = NOTES_TEXT.format(
        tool=TOOL_VERSION, date=today, rebios=rebios_version or "(unknown version)",
        repo=REBIOS_REPO, home=TOOL_HOME,
    )
    notes_bytes = notes.replace("\n", "\r\n").encode("ascii")
    write_file(resolve(root, NOTES_NAME), notes_bytes)

    manifest = {
        "tool": "spinrite-uefi",
        "tool_version": TOOL_VERSION,
        "installed": today,
        "rebios_version": rebios_version,
        "source": source,
        "efi_sha256": digest,
        "efi_size": len(data),
        "ini_sha256": ini_sha,
        "notes_sha256": sha256_bytes(notes_bytes),
        "backup": backup,
    }
    write_file(
        resolve(boot_dir, MANIFEST_NAME),
        json.dumps(manifest, indent=2).encode("utf-8") + b"\n",
    )
    flush_to_disk()

    say()
    say("Done. ReBIOS %s is on the stick." % (rebios_version or ""))
    say("Eject the stick safely before you pull it out.")
    say()
    say(CHECKLIST.format(notes=NOTES_NAME))
    return 0


# --------------------------------------------------------------------------
# verify
# --------------------------------------------------------------------------

def command_verify(args):
    root = pick_stick(args.stick)
    say("Checking %s  (%s)" % (root, describe_volume(root)))
    failures = 0

    def result(ok, text):
        nonlocal failures
        if ok is None:
            say("  [ ?? ] " + text)
            return
        if not ok:
            failures += 1
        say("  [%s] %s" % (" ok " if ok else "FAIL", text))

    result(has_spinrite(root), "SPINRITE.EXE is on the stick")
    for dos_file in ("KERNEL.SYS", "COMMAND.COM"):
        present = find_entry(root, dos_file) is not None
        result(True if present else None,
               "%s (DOS) is on the stick" % dos_file if present
               else "%s not found: fine unless SpinRite made this stick" % dos_file)

    info = volume_info(root)
    if info["fs"] is None:
        result(None, "file system unknown (it must be FAT)")
    else:
        result(is_fat(info["fs"]), "file system is %s%s" % (
            info["fs"], "" if is_fat(info["fs"]) else ", but UEFI needs FAT"))
    if info["is_root"] is False:
        result(False, "this is a folder inside a drive, not the top of the stick")

    boot_dir = resolve(root, "EFI", "BOOT")
    efi_path = find_entry(boot_dir, EFI_NAME) if os.path.isdir(boot_dir) else None
    manifest = load_manifest(boot_dir) if os.path.isdir(boot_dir) else None
    if efi_path is None or not os.path.isfile(efi_path):
        result(False, "EFI%sBOOT%s%s is missing: run install" % (os.sep, os.sep, EFI_NAME))
    else:
        data = read_file(efi_path)
        try:
            version = inspect_efi(data)
            result(True, "%s is a 64-bit UEFI application%s" % (
                EFI_NAME, " (ReBIOS %s)" % version if version
                else ", though it does not say it is ReBIOS"))
        except Problem as problem:
            result(False, "%s: %s" % (EFI_NAME, problem))
        if manifest and manifest.get("efi_sha256"):
            intact = sha256_bytes(data) == manifest["efi_sha256"]
            result(intact, "%s matches what was installed%s" % (
                EFI_NAME, "" if intact else ": NO, it has changed; run install again"))
        else:
            result(None, "no install record, so the file cannot be compared")
    ini_path = find_entry(boot_dir, INI_NAME) if os.path.isdir(boot_dir) else None
    result(True if ini_path else None,
           "%s is present" % INI_NAME if ini_path
           else "%s is absent; ReBIOS will use its defaults" % INI_NAME)

    say()
    if failures:
        say("%d problem%s found." % (failures, "" if failures == 1 else "s"))
        return 1
    say("The stick is ready.")
    say()
    say(CHECKLIST.format(notes=NOTES_NAME))
    return 0


# --------------------------------------------------------------------------
# remove
# --------------------------------------------------------------------------

def command_remove(args):
    root = pick_stick(args.stick)
    check_not_system_volume(root)
    boot_dir = resolve(root, "EFI", "BOOT")
    manifest = load_manifest(boot_dir) if os.path.isdir(boot_dir) else None
    if manifest is None and not args.force:
        raise Problem(
            "There is no spinrite-uefi install record on %s, so I do not know "
            "which files are mine. Add --force to remove EFI%sBOOT%s%s and %s "
            "anyway." % (root, os.sep, os.sep, EFI_NAME, INI_NAME)
        )
    manifest = manifest or {}
    say("Removing the UEFI boot files from %s" % root)
    if not confirm("Go ahead?", args.yes):
        say("Nothing was changed.")
        return 1

    efi_path = find_entry(boot_dir, EFI_NAME)
    if efi_path and os.path.isfile(efi_path):
        mine = sha256_bytes(read_file(efi_path)) == manifest.get("efi_sha256")
        if mine or args.force:
            remove_with_sidecar(efi_path)
            say("  removed %s" % EFI_NAME)
        else:
            say("  kept %s: it is not the file I installed (--force removes it)"
                % EFI_NAME)

    ini_path = find_entry(boot_dir, INI_NAME)
    if ini_path and os.path.isfile(ini_path):
        mine = sha256_bytes(read_file(ini_path)) == manifest.get("ini_sha256")
        if mine or args.force:
            remove_with_sidecar(ini_path)
            say("  removed %s" % INI_NAME)
        else:
            say("  kept %s: you have edited it (--force removes it)" % INI_NAME)

    notes_path = find_entry(root, NOTES_NAME)
    if notes_path and os.path.isfile(notes_path):
        mine = sha256_bytes(read_file(notes_path)) == manifest.get("notes_sha256")
        if mine or args.force:
            remove_with_sidecar(notes_path)
            say("  removed %s" % NOTES_NAME)

    backup = manifest.get("backup")
    if backup:
        backup_path = find_entry(boot_dir, backup)
        target = resolve(boot_dir, EFI_NAME)
        if backup_path and not os.path.exists(target):
            os.replace(backup_path, target)
            say("  put back the boot file that was there before")

    manifest_path = find_entry(boot_dir, MANIFEST_NAME)
    if manifest_path:
        remove_with_sidecar(manifest_path)

    # Tidy the directories if nothing else lives in them.
    for directory in (boot_dir, os.path.dirname(boot_dir)):
        try:
            if os.path.isdir(directory) and not os.listdir(directory):
                os.rmdir(directory)
        except OSError:
            break
    flush_to_disk()
    say("Done. The stick is as SpinRite made it.")
    return 0


# --------------------------------------------------------------------------
# find
# --------------------------------------------------------------------------

def command_find(args):
    sticks = find_sticks()
    if not sticks:
        say("No mounted drive with SPINRITE.EXE on it.")
        return 1
    for stick in sticks:
        boot_dir = resolve(stick, "EFI", "BOOT")
        prepared = os.path.isdir(boot_dir) and find_entry(boot_dir, EFI_NAME)
        say("%s  (%s)  %s" % (
            stick, describe_volume(stick),
            "UEFI boot files present" if prepared else "not yet prepared"))
    return 0


def build_parser():
    parser = argparse.ArgumentParser(
        prog="spinrite_uefi.py",
        description="Make a SpinRite boot stick start on UEFI-only PCs by "
                    "adding ReBIOS to it. Only adds files; never formats.",
        epilog="Documentation: %s   ReBIOS: %s" % (TOOL_HOME, REBIOS_REPO),
    )
    parser.add_argument("--tool-version", action="version",
                        version="spinrite-uefi " + TOOL_VERSION)
    commands = parser.add_subparsers(dest="command", metavar="COMMAND")
    commands.required = True

    install = commands.add_parser("install", help="add ReBIOS to the stick")
    install.add_argument("stick", nargs="?", help="the stick's drive or mount point")
    install.add_argument("--efi", metavar="FILE",
                         help="use this rebios.efi instead of downloading one")
    install.add_argument("--version", metavar="TAG",
                         help="download this ReBIOS release (e.g. v0.14.2) "
                              "instead of the latest")
    install.add_argument("--reset-config", action="store_true",
                         help="replace an edited rebios.ini with the default")
    install.add_argument("--force", action="store_true",
                         help="go on without SPINRITE.EXE or a FAT file system")
    install.add_argument("--yes", "-y", action="store_true",
                         help="do not ask for confirmation")
    install.set_defaults(run=command_install)

    verify = commands.add_parser("verify", help="check a prepared stick")
    verify.add_argument("stick", nargs="?", help="the stick's drive or mount point")
    verify.set_defaults(run=command_verify)

    remove = commands.add_parser("remove", help="take the added files off again")
    remove.add_argument("stick", nargs="?", help="the stick's drive or mount point")
    remove.add_argument("--force", action="store_true",
                        help="remove the boot files even without an install "
                             "record or if they have changed")
    remove.add_argument("--yes", "-y", action="store_true",
                        help="do not ask for confirmation")
    remove.set_defaults(run=command_remove)

    find = commands.add_parser("find", help="list the SpinRite sticks it can see")
    find.set_defaults(run=command_find)
    return parser


def main(argv=None):
    # A volume label may hold characters the console cannot show.
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(errors="replace")
        except (ValueError, OSError):
            pass
    args = build_parser().parse_args(argv)
    try:
        return args.run(args)
    except Problem as problem:
        say()
        say("Stopped: %s" % problem)
        return 2
    except KeyboardInterrupt:
        say()
        say("Interrupted.")
        return 130


if __name__ == "__main__":
    sys.exit(main())
