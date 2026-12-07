"""Unit tests for spinrite_uefi.py.

Run from the repository root:

    python -m unittest discover -s tests -v

The tests use a temporary folder in place of a USB stick and a synthetic EFI
file in place of ReBIOS, so they need no stick, no network, and no admin
rights, and they run the same on Windows, macOS, and Linux.

Optional, through environment variables:

    SPINRITE_UEFI_TEST_EFI=path/to/rebios.efi   also test with a real ReBIOS
    SPINRITE_UEFI_NETWORK_TESTS=1               also test the real download
"""

import contextlib
import io
import json
import ntpath
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import types
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir))
import spinrite_uefi as t  # noqa: E402

REAL_EFI = os.environ.get("SPINRITE_UEFI_TEST_EFI")
NETWORK = os.environ.get("SPINRITE_UEFI_NETWORK_TESTS") == "1"
FAKE_VERSION = "9.9.9"


def fake_pe(machine=0x8664, magic=0x20B, subsystem=10, size=80000, tag=b""):
    """A file with just enough PE header to pass or fail inspect_efi()."""
    data = bytearray(size)
    data[0:2] = b"MZ"
    struct.pack_into("<I", data, 0x3C, 0x80)
    data[0x80:0x84] = b"PE\0\0"
    struct.pack_into("<H", data, 0x84, machine)
    struct.pack_into("<H", data, 0x80 + 24, magic)
    struct.pack_into("<H", data, 0x80 + 24 + 68, subsystem)
    data[0x400:0x400 + len(tag)] = tag
    return bytes(data)


def write_bytes(path, data):
    with open(path, "wb") as handle:
        handle.write(data)


def read_bytes(path):
    with open(path, "rb") as handle:
        return handle.read()


def read_json(path):
    return json.loads(read_bytes(path).decode("utf-8"))


def tree(root):
    """{relative path: contents} for files, {path + "/": None} for folders."""
    out = {}
    for base, dirs, files in os.walk(root):
        for name in files:
            path = os.path.join(base, name)
            out[os.path.relpath(path, root)] = read_bytes(path)
        for name in dirs:
            out[os.path.relpath(os.path.join(base, name), root) + "/"] = None
    return out


class Base(unittest.TestCase):
    """A temporary folder stands in for the stick; the volume lookups that
    would say "this is not FAT" or "this is the system drive" are replaced."""

    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.stick = os.path.join(self.tmp, "SPINRITE")
        os.mkdir(self.stick)
        # Lower case on purpose: FAT names are matched whatever their case.
        for name in ("spinrite.exe", "KERNEL.SYS", "COMMAND.COM", "AUTOEXEC.BAT"):
            write_bytes(os.path.join(self.stick, name), b"x" * 100)
        self.efi = os.path.join(self.tmp, "rebios.efi")
        self.efi_data = fake_pe(tag=b"ReBIOS-" + FAKE_VERSION.encode())
        write_bytes(self.efi, self.efi_data)

        # {volume root: file system}; what the tool believes is mounted.
        self.volumes = {self.stick: "vfat"}
        self.patch(t, "volume_info", self.fake_volume_info)
        self.patch(t, "candidate_roots", lambda: list(self.volumes))
        self.patch(t, "is_system_location", lambda root: False)

    def patch(self, target, name, value):
        patcher = mock.patch.object(target, name, value)
        patcher.start()
        self.addCleanup(patcher.stop)

    def fake_volume_info(self, root):
        real = os.path.normcase(os.path.realpath(root))
        for volume, fs_name in self.volumes.items():
            base = os.path.normcase(os.path.realpath(volume))
            if real == base or real.startswith(base + os.sep):
                return {"fs": fs_name, "label": os.path.basename(base),
                        "is_root": real == base}
        return {"fs": None, "label": None, "is_root": None}

    def run_tool(self, *argv, stdin=None, tty=True):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            if stdin is None:
                code = t.main(list(argv))
            else:
                fake = io.StringIO(stdin)
                fake.isatty = lambda: tty
                with mock.patch.object(sys, "stdin", fake):
                    code = t.main(list(argv))
        return code, out.getvalue()

    def install(self, *extra):
        return self.run_tool("install", self.stick, "--efi", self.efi, "--yes", *extra)

    def boot(self, *parts):
        return os.path.join(self.stick, "EFI", "BOOT", *parts)


class InstallVerifyRemove(Base):
    def test_roundtrip_leaves_stick_as_it_was(self):
        before = tree(self.stick)
        code, out = self.install()
        self.assertEqual(code, 0, out)
        self.assertEqual(read_bytes(self.boot("BOOTX64.EFI")), self.efi_data)

        manifest = read_json(self.boot("spinrite-uefi.json"))
        self.assertEqual(manifest["rebios_version"], FAKE_VERSION)
        self.assertEqual(manifest["efi_size"], len(self.efi_data))
        self.assertEqual(manifest["tool_version"], t.TOOL_VERSION)

        code, out = self.run_tool("verify", self.stick)
        self.assertEqual(code, 0, out)
        self.assertIn("ReBIOS " + FAKE_VERSION, out)
        self.assertNotIn("FAIL", out)

        code, out = self.run_tool("find")
        self.assertEqual(code, 0, out)
        self.assertIn("UEFI boot files present", out)

        code, out = self.run_tool("remove", self.stick, "--yes")
        self.assertEqual(code, 0, out)
        self.assertEqual(tree(self.stick), before)

    def test_files_are_dos_friendly(self):
        self.install()
        ini = read_bytes(self.boot("rebios.ini"))
        self.assertIn(b"boot_drive = self\r\n", ini)
        self.assertNotIn(b"\n", ini.replace(b"\r\n", b""), "CRLF line ends only")
        ini.decode("ascii")
        notes = read_bytes(os.path.join(self.stick, "UEFIBOOT.TXT"))
        text = notes.decode("ascii")
        self.assertIn("ReBIOS " + FAKE_VERSION, text)
        self.assertNotIn("\n", text.replace("\r\n", ""), "CRLF line ends only")
        for line in text.split("\r\n"):
            self.assertLessEqual(len(line), 78, "fits an 80-column DOS screen: " + line)

    def test_ini_only_enables_boot_drive(self):
        """Everything else in the default settings file is commented out."""
        self.install()
        lines = read_bytes(self.boot("rebios.ini")).decode("ascii").split("\r\n")
        active = [line for line in lines if line and not line.startswith(";")]
        self.assertEqual(active, ["boot_drive = self"])

    def test_install_twice_is_harmless(self):
        self.install()
        first = tree(self.stick)
        code, out = self.install()
        self.assertEqual(code, 0, out)
        self.assertEqual(tree(self.stick), first)
        self.assertFalse(os.path.exists(self.boot("BOOTX64.BAK")))

    def test_no_leftover_temporary_files(self):
        self.install()
        leftovers = [name for name in tree(self.stick) if name.endswith(".new")]
        self.assertEqual(leftovers, [])

    def test_upgrade_replaces_older_rebios_without_backup(self):
        old = os.path.join(self.tmp, "old.efi")
        write_bytes(old, fake_pe(tag=b"ReBIOS-0.1.0"))
        self.run_tool("install", self.stick, "--efi", old, "--yes")
        code, out = self.install()
        self.assertEqual(code, 0, out)
        self.assertFalse(os.path.exists(self.boot("BOOTX64.BAK")))
        self.assertEqual(read_json(self.boot("spinrite-uefi.json"))["rebios_version"],
                         FAKE_VERSION)
        self.assertEqual(read_bytes(self.boot("BOOTX64.EFI")), self.efi_data)

    def test_non_rebios_efi_is_installed_with_a_note(self):
        other = os.path.join(self.tmp, "other.efi")
        write_bytes(other, fake_pe())
        code, out = self.run_tool("install", self.stick, "--efi", other, "--yes")
        self.assertEqual(code, 0, out)
        self.assertIn("does not identify itself as ReBIOS", out)
        self.assertIsNone(read_json(self.boot("spinrite-uefi.json"))["rebios_version"])


class Prompting(Base):
    def test_autodetect_then_no_changes_nothing(self):
        code, out = self.run_tool("install", "--efi", self.efi, stdin="n\n")
        self.assertEqual(code, 1)
        self.assertIn("Nothing was changed", out)
        self.assertFalse(os.path.exists(os.path.join(self.stick, "EFI")))

    def test_autodetect_then_yes_installs(self):
        code, out = self.run_tool("install", "--efi", self.efi, stdin="y\n")
        self.assertEqual(code, 0, out)
        self.assertTrue(os.path.isfile(self.boot("BOOTX64.EFI")))

    def test_end_of_input_means_no(self):
        code, out = self.run_tool("install", "--efi", self.efi, stdin="")
        self.assertEqual(code, 1)
        self.assertFalse(os.path.exists(os.path.join(self.stick, "EFI")))

    def test_without_a_keyboard_yes_is_required(self):
        code, out = self.run_tool("install", self.stick, "--efi", self.efi,
                                  stdin="", tty=False)
        self.assertEqual(code, 2)
        self.assertIn("--yes", out)
        self.assertFalse(os.path.exists(os.path.join(self.stick, "EFI")))

    def test_remove_asks_too(self):
        self.install()
        code, out = self.run_tool("remove", self.stick, stdin="n\n")
        self.assertEqual(code, 1)
        self.assertTrue(os.path.isfile(self.boot("BOOTX64.EFI")))


class FindingTheStick(Base):
    def test_two_sticks_must_be_told_apart(self):
        other = os.path.join(self.tmp, "OTHER")
        os.mkdir(other)
        write_bytes(os.path.join(other, "SPINRITE.EXE"), b"")
        self.volumes[other] = "msdos"
        code, out = self.run_tool("install", "--efi", self.efi, "--yes")
        self.assertEqual(code, 2)
        self.assertIn("More than one", out)
        self.assertFalse(os.path.exists(os.path.join(self.stick, "EFI")))
        self.assertFalse(os.path.exists(os.path.join(other, "EFI")))

    def test_no_stick_found(self):
        self.volumes.clear()
        code, out = self.run_tool("install", "--efi", self.efi, "--yes")
        self.assertEqual(code, 2)
        self.assertIn("no mounted drive", out)
        code, out = self.run_tool("find")
        self.assertEqual(code, 1)

    def test_missing_path(self):
        code, out = self.run_tool("install", os.path.join(self.tmp, "nowhere"),
                                  "--efi", self.efi, "--yes")
        self.assertEqual(code, 2)
        self.assertIn("not a drive or folder", out)

    def test_find_reports_unprepared_stick(self):
        code, out = self.run_tool("find")
        self.assertEqual(code, 0)
        self.assertIn("not yet prepared", out)


class Refusals(Base):
    def assert_untouched(self):
        self.assertFalse(os.path.exists(os.path.join(self.stick, "EFI")))
        self.assertFalse(os.path.exists(os.path.join(self.stick, "UEFIBOOT.TXT")))

    def test_without_spinrite_exe(self):
        os.remove(os.path.join(self.stick, "spinrite.exe"))
        code, out = self.install()
        self.assertEqual(code, 2)
        self.assertIn("SPINRITE.EXE", out)
        self.assert_untouched()
        code, out = self.install("--force")
        self.assertEqual(code, 0, out)

    def test_non_fat_file_system(self):
        self.volumes[self.stick] = "exfat"
        code, out = self.install()
        self.assertEqual(code, 2)
        self.assertIn("exfat", out)
        self.assert_untouched()
        code, out = self.install("--force")
        self.assertEqual(code, 0, out)

    def test_folder_inside_a_drive(self):
        self.volumes.clear()
        self.volumes[self.tmp] = "vfat"
        code, out = self.install()
        self.assertEqual(code, 2)
        self.assertIn("folder inside a drive", out)
        self.assert_untouched()

    def test_unknown_file_system_only_warns(self):
        self.volumes.clear()
        code, out = self.install()
        self.assertEqual(code, 0, out)
        self.assertIn("could not tell which file system", out)

    def test_system_location_even_with_force(self):
        self.patch(t, "is_system_location", lambda root: True)
        for extra in ([], ["--force"]):
            code, out = self.install(*extra)
            self.assertEqual(code, 2)
            self.assertIn("not a USB stick", out)
            self.assert_untouched()

    def test_efi_system_partition_even_with_force(self):
        os.makedirs(os.path.join(self.stick, "EFI", "Microsoft", "Boot"))
        os.makedirs(self.boot())
        write_bytes(self.boot("BOOTX64.EFI"), b"windows boot manager")
        for extra in ([], ["--force"]):
            code, out = self.install(*extra)
            self.assertEqual(code, 2)
            self.assertIn("leaving it alone", out)
        self.assertEqual(read_bytes(self.boot("BOOTX64.EFI")), b"windows boot manager")
        code, out = self.run_tool("remove", self.stick, "--yes", "--force")
        self.assertEqual(code, 2)
        self.assertEqual(read_bytes(self.boot("BOOTX64.EFI")), b"windows boot manager")

    def test_bad_efi_files(self):
        cases = {
            "web page": b"<!DOCTYPE html>" + b" " * 100000,
            "truncated": b"MZ" + b"\0" * 100,
            "arm64": fake_pe(machine=0xAA64),
            "32-bit x86": fake_pe(machine=0x014C, magic=0x10B),
            "windows program": fake_pe(subsystem=3),
            "zeros": b"\0" * 100000,
            "bad pe offset": b"MZ" + b"\xff" * 100000,
        }
        for name, data in cases.items():
            with self.subTest(name):
                path = os.path.join(self.tmp, "bad.efi")
                write_bytes(path, data)
                code, out = self.run_tool("install", self.stick, "--efi", path, "--yes")
                self.assertEqual(code, 2, out)
                self.assert_untouched()

    def test_missing_efi_file(self):
        code, out = self.run_tool("install", self.stick, "--efi",
                                  os.path.join(self.tmp, "missing.efi"), "--yes")
        self.assertEqual(code, 2)
        self.assertIn("Could not read", out)

    def test_not_enough_free_space(self):
        usage = types.SimpleNamespace(total=10**9, used=10**9 - 1000, free=1000)
        self.patch(shutil, "disk_usage", lambda path: usage)
        code, out = self.install()
        self.assertEqual(code, 2)
        self.assertIn("free", out)
        self.assert_untouched()

    def test_write_protected_stick(self):
        with mock.patch.object(os, "makedirs", side_effect=PermissionError("read-only")):
            code, out = self.install()
        self.assertEqual(code, 2)
        self.assertIn("write-protected", out)


class ExistingFiles(Base):
    def test_foreign_boot_file_is_kept_and_put_back(self):
        # Lower-case folders, as some tools make them: they must be reused.
        os.makedirs(os.path.join(self.stick, "efi", "boot"))
        foreign = fake_pe(tag=b"somebody else's loader")
        write_bytes(os.path.join(self.stick, "efi", "boot", "bootx64.efi"), foreign)
        before = tree(self.stick)

        code, out = self.install()
        self.assertEqual(code, 0, out)
        self.assertIn("BOOTX64.BAK", out)
        efi_dirs = [n for n in os.listdir(self.stick) if n.lower() == "efi"]
        self.assertEqual(efi_dirs, ["efi"], "no second folder in another case")
        boot = os.path.join(self.stick, "efi", "boot")
        self.assertEqual(read_bytes(os.path.join(boot, "BOOTX64.BAK")), foreign)
        self.assertEqual(read_bytes(os.path.join(boot, "bootx64.efi")), self.efi_data)

        # A second install must not overwrite the backup with ReBIOS.
        code, out = self.install()
        self.assertEqual(code, 0, out)
        self.assertEqual(read_bytes(os.path.join(boot, "BOOTX64.BAK")), foreign)

        code, out = self.run_tool("remove", self.stick, "--yes")
        self.assertEqual(code, 0, out)
        self.assertIn("put back", out)
        lower = lambda listing: {k.lower(): v for k, v in listing.items()}  # noqa: E731
        self.assertEqual(lower(tree(self.stick)), lower(before))

    def test_edited_settings_survive_reinstall_and_remove(self):
        self.install()
        edited = read_bytes(self.boot("rebios.ini")).replace(b";verbose", b"verbose")
        write_bytes(self.boot("rebios.ini"), edited)

        code, out = self.install()
        self.assertEqual(code, 0, out)
        self.assertIn("Kept your edited", out)
        self.assertEqual(read_bytes(self.boot("rebios.ini")), edited)

        code, out = self.run_tool("remove", self.stick, "--yes")
        self.assertIn("kept rebios.ini", out)
        self.assertEqual(read_bytes(self.boot("rebios.ini")), edited)
        self.assertFalse(os.path.exists(self.boot("BOOTX64.EFI")))

        code, out = self.install("--reset-config")
        self.assertEqual(code, 0, out)
        self.assertIn(b";verbose", read_bytes(self.boot("rebios.ini")))

    def test_verify_before_install_fails(self):
        code, out = self.run_tool("verify", self.stick)
        self.assertEqual(code, 1)
        self.assertIn("missing", out)

    def test_verify_catches_a_damaged_boot_file(self):
        self.install()
        data = bytearray(read_bytes(self.boot("BOOTX64.EFI")))
        data[5000] ^= 0xFF
        write_bytes(self.boot("BOOTX64.EFI"), bytes(data))
        code, out = self.run_tool("verify", self.stick)
        self.assertEqual(code, 1)
        self.assertIn("has changed", out)
        # remove will not delete a file it does not recognise as its own
        code, out = self.run_tool("remove", self.stick, "--yes")
        self.assertIn("kept BOOTX64.EFI", out)
        self.assertTrue(os.path.isfile(self.boot("BOOTX64.EFI")))

    def test_verify_flags_non_fat(self):
        self.install()
        self.volumes[self.stick] = "ntfs"
        code, out = self.run_tool("verify", self.stick)
        self.assertEqual(code, 1)
        self.assertIn("UEFI needs FAT", out)

    def test_remove_without_record_needs_force(self):
        os.makedirs(self.boot())
        write_bytes(self.boot("BOOTX64.EFI"), b"copied by hand")
        code, out = self.run_tool("remove", self.stick, "--yes")
        self.assertEqual(code, 2)
        self.assertTrue(os.path.exists(self.boot("BOOTX64.EFI")))
        code, out = self.run_tool("remove", self.stick, "--yes", "--force")
        self.assertEqual(code, 0, out)
        self.assertFalse(os.path.exists(os.path.join(self.stick, "EFI")))

    def test_remove_leaves_other_files_in_efi_boot(self):
        self.install()
        write_bytes(self.boot("rebios-last.log"), b"a log ReBIOS wrote")
        code, out = self.run_tool("remove", self.stick, "--yes")
        self.assertEqual(code, 0, out)
        self.assertEqual(os.listdir(self.boot()), ["rebios-last.log"])


    def test_remove_takes_macos_sidecar_files_along(self):
        before = tree(self.stick)
        self.install()
        for path in (self.boot("._BOOTX64.EFI"), self.boot("._rebios.ini"),
                     self.boot("._spinrite-uefi.json"),
                     os.path.join(self.stick, "._UEFIBOOT.TXT")):
            write_bytes(path, b"AppleDouble")
        code, out = self.run_tool("remove", self.stick, "--yes")
        self.assertEqual(code, 0, out)
        self.assertEqual(tree(self.stick), before)


class InspectEfi(unittest.TestCase):
    def test_accepts_x64_uefi_application(self):
        self.assertIsNone(t.inspect_efi(fake_pe()))
        self.assertEqual(t.inspect_efi(fake_pe(tag=b"ReBIOS-0.14.3")), "0.14.3")

    def test_version_needs_three_numbers(self):
        self.assertIsNone(t.inspect_efi(fake_pe(tag=b"ReBIOS-next")))

    @unittest.skipUnless(REAL_EFI, "set SPINRITE_UEFI_TEST_EFI to a real rebios.efi")
    def test_real_rebios(self):
        self.assertRegex(t.inspect_efi(read_bytes(REAL_EFI)), r"^\d+\.\d+\.\d+$")


class Download(Base):
    def test_unreachable_server_explains_the_offline_route(self):
        with mock.patch.dict(os.environ,
                             {"SPINRITE_UEFI_URL": "http://127.0.0.1:9/rebios.efi"}):
            code, out = self.run_tool("install", self.stick, "--yes")
        self.assertEqual(code, 2)
        self.assertIn("--efi rebios.efi", out)
        self.assertFalse(os.path.exists(os.path.join(self.stick, "EFI")))

    def test_version_flag_builds_the_tagged_url(self):
        seen = []

        def fake_download(url):
            seen.append(url)
            return self.efi_data

        self.patch(t, "download", fake_download)
        for given in ("0.14.3", "v0.14.3"):
            code, out = self.run_tool("install", self.stick, "--yes", "--version", given)
            self.assertEqual(code, 0, out)
        self.assertEqual(seen, [t.REBIOS_REPO + "/releases/download/v0.14.3/rebios.efi"] * 2)

    def test_default_url_is_latest_release(self):
        seen = []
        self.patch(t, "download", lambda url: seen.append(url) or self.efi_data)
        with mock.patch.dict(os.environ):
            os.environ.pop("SPINRITE_UEFI_URL", None)
            code, out = self.run_tool("install", self.stick, "--yes")
        self.assertEqual(code, 0, out)
        self.assertEqual(seen, [t.REBIOS_REPO + "/releases/latest/download/rebios.efi"])

    @unittest.skipUnless(NETWORK, "set SPINRITE_UEFI_NETWORK_TESTS=1 to download ReBIOS")
    def test_real_download(self):
        with mock.patch.dict(os.environ):
            os.environ.pop("SPINRITE_UEFI_URL", None)
            code, out = self.run_tool("install", self.stick, "--yes")
            self.assertEqual(code, 0, out)
            version = read_json(self.boot("spinrite-uefi.json"))["rebios_version"]
            self.assertRegex(version, r"^\d+\.\d+\.\d+$")
            code, out = self.run_tool("install", self.stick, "--yes",
                                      "--version", "v0.0.999")
            self.assertEqual(code, 2, out)
            self.assertIn("no such file", out)


class PathHelpers(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def test_find_entry_ignores_case(self):
        write_bytes(os.path.join(self.tmp, "Kernel.Sys"), b"")
        found = t.find_entry(self.tmp, "KERNEL.SYS")
        self.assertEqual(os.path.basename(found), "Kernel.Sys")
        self.assertIsNone(t.find_entry(self.tmp, "COMMAND.COM"))
        self.assertIsNone(t.find_entry(os.path.join(self.tmp, "absent"), "X"))

    def test_resolve_reuses_existing_case(self):
        os.makedirs(os.path.join(self.tmp, "efi", "Boot"))
        resolved = t.resolve(self.tmp, "EFI", "BOOT", "BOOTX64.EFI")
        self.assertEqual(resolved, os.path.join(self.tmp, "efi", "Boot", "BOOTX64.EFI"))

    def test_write_file_replaces_and_verifies(self):
        path = os.path.join(self.tmp, "file.bin")
        t.write_file(path, b"one")
        t.write_file(path, b"two")
        self.assertEqual(read_bytes(path), b"two")
        self.assertEqual(os.listdir(self.tmp), ["file.bin"])

    def test_is_fat(self):
        for name in ("FAT", "FAT32", "vfat", "msdos", "fat16", "FAT12"):
            self.assertTrue(t.is_fat(name), name)
        for name in ("exFAT", "NTFS", "ext4", "apfs", "fuseblk", None):
            self.assertFalse(t.is_fat(name), name)


@unittest.skipUnless(os.name == "posix", "POSIX mount tables")
class PosixVolumes(unittest.TestCase):
    """volume_info() and candidate_roots() against a made-up mount table."""

    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.stick = os.path.join(self.tmp, "SPINRITE")
        self.big = os.path.join(self.tmp, "BIG")
        os.makedirs(os.path.join(self.stick, "sub"))
        os.mkdir(self.big)
        mounts = [("/", "ext4"), (self.stick, "vfat"), (self.big, "exfat")]
        patcher = mock.patch.object(t, "posix_mounts", lambda: list(mounts))
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_volume_info(self):
        self.assertEqual(t.volume_info(self.stick),
                         {"fs": "vfat", "label": "SPINRITE", "is_root": True})
        inside = t.volume_info(os.path.join(self.stick, "sub"))
        self.assertEqual((inside["fs"], inside["is_root"]), ("vfat", False))
        self.assertEqual(t.volume_info(self.big)["fs"], "exfat")
        # Not a mount point of its own: belongs to "/".
        self.assertEqual(t.volume_info(self.tmp)["fs"], "ext4")
        self.assertFalse(t.volume_info(self.tmp)["is_root"])

    def test_only_fat_volumes_are_searched(self):
        self.assertEqual(t.candidate_roots(), [self.stick])

    def test_system_locations(self):
        self.assertTrue(t.is_system_location("/"))
        self.assertTrue(t.is_system_location(os.path.expanduser("~")))
        self.assertFalse(t.is_system_location(self.stick))


class MountTableParsing(unittest.TestCase):
    def test_linux_escapes(self):
        self.assertEqual(t.unescape_mount("/media/me/MY\\040STICK"), "/media/me/MY STICK")
        self.assertEqual(t.unescape_mount("/plain"), "/plain")

    def test_macos_mount_output(self):
        sample = (
            "/dev/disk3s1s1 on / (apfs, sealed, local, read-only, journaled)\n"
            "devfs on /dev (devfs, local, nobrowse)\n"
            "/dev/disk4s1 on /Volumes/SPINRITE (msdos, local, nodev, nosuid, noowners)\n"
            "/dev/disk5s1 on /Volumes/My Stick (exfat, local, nodev, nosuid, noowners)\n"
        )
        result = types.SimpleNamespace(stdout=sample)
        with mock.patch.object(subprocess, "run", lambda *a, **k: result):
            mounts = t.mac_mounts()
        self.assertIn(("/Volumes/SPINRITE", "msdos"), mounts)
        self.assertIn(("/Volumes/My Stick", "exfat"), mounts)
        self.assertIn(("/", "apfs"), mounts)

    def test_macos_mount_command_missing(self):
        with mock.patch.object(subprocess, "run", side_effect=OSError("no mount")):
            self.assertEqual(t.mac_mounts(), [])


class WindowsLogic(unittest.TestCase):
    """The Windows branches, with ntpath standing in for os.path so that they
    run on any system. The Win32 calls themselves are covered by
    RealWindows below and by the end-to-end check in CI."""

    def setUp(self):
        volumes = {"E:\\": ("FAT32", "SPINRITE"), "F:\\": ("exFAT", "BIG"),
                   "C:\\": ("NTFS", "OS")}
        types_ = {"C:\\": 3, "E:\\": 2, "F:\\": 2, "D:\\": 5}
        for target, name, value in (
            (t.os, "name", "nt"),
            (t.os, "path", ntpath),
            (t.os, "sep", "\\"),
            (t, "windows_volume", lambda root: volumes.get(root, (None, None))),
            (t, "windows_drive_type", lambda root: types_.get(root, 1)),
        ):
            patcher = mock.patch.object(target, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_volume_info(self):
        self.assertEqual(t.volume_info("E:\\"),
                         {"fs": "FAT32", "label": "SPINRITE", "is_root": True})
        self.assertFalse(t.volume_info("E:\\sub")["is_root"])
        self.assertEqual(t.volume_info("F:\\")["fs"], "exFAT")

    def test_candidates_are_removable_and_fixed_drives(self):
        self.assertEqual(t.candidate_roots(), ["C:\\", "E:\\", "F:\\"])

    def test_system_drive(self):
        with mock.patch.dict(os.environ, {"SystemDrive": "C:"}):
            self.assertTrue(t.is_system_location("C:\\"))
            self.assertTrue(t.is_system_location("c:\\Users\\me"))
            self.assertFalse(t.is_system_location("E:\\"))

    def test_drive_letter_forms(self):
        with mock.patch.object(ntpath, "isdir", lambda path: path == "E:\\"):
            for form in ("E:", "e:", "E", "E:\\"):
                self.assertEqual(t.pick_stick(form), "E:\\", form)


@unittest.skipUnless(sys.platform == "win32", "Windows only")
class RealWindows(unittest.TestCase):
    """The real Win32 calls, against the drive Windows runs from."""

    def setUp(self):
        self.system = os.environ.get("SystemDrive", "C:") + "\\"

    def test_drive_type(self):
        self.assertEqual(t.windows_drive_type(self.system), 3)

    def test_volume_information(self):
        fs_name, _label = t.windows_volume(self.system)
        self.assertEqual(fs_name, "NTFS")

    def test_absent_drive_is_unknown_not_an_error(self):
        absent = next(letter + ":\\" for letter in "QRTUVWXYZ"
                      if not os.path.exists(letter + ":\\"))
        self.assertEqual(t.windows_volume(absent), (None, None))
        self.assertNotIn(t.windows_drive_type(absent), (2, 3))

    def test_volume_info_and_system_location(self):
        info = t.volume_info(tempfile.gettempdir())
        self.assertIsNotNone(info["fs"])
        self.assertFalse(info["is_root"])
        self.assertTrue(t.is_system_location(self.system))
        self.assertIn(self.system, t.candidate_roots())


@unittest.skipUnless(sys.platform == "darwin", "macOS only")
class RealMac(unittest.TestCase):
    def test_mount_table(self):
        mounts = dict(t.mac_mounts())
        self.assertIn("/", mounts)
        self.assertEqual(mounts["/"], "apfs")
        self.assertTrue(t.volume_info("/")["is_root"])


@unittest.skipUnless(sys.platform.startswith("linux"), "Linux only")
class RealLinux(unittest.TestCase):
    def test_mount_table(self):
        mounts = dict(t.linux_mounts())
        self.assertIn("/", mounts)
        self.assertTrue(t.volume_info("/")["is_root"])


class CommandLine(unittest.TestCase):
    """The script as a user starts it."""

    def run_script(self, *argv):
        script = os.path.join(os.path.dirname(os.path.abspath(t.__file__)),
                              "spinrite_uefi.py")
        return subprocess.run([sys.executable, script] + list(argv),
                              capture_output=True, text=True, timeout=60)

    def test_help(self):
        result = self.run_script("--help")
        self.assertEqual(result.returncode, 0)
        for word in ("install", "verify", "remove", "find"):
            self.assertIn(word, result.stdout)

    def test_tool_version(self):
        result = self.run_script("--tool-version")
        self.assertEqual(result.returncode, 0)
        self.assertIn(t.TOOL_VERSION, result.stdout)

    def test_no_command_is_a_usage_error(self):
        self.assertEqual(self.run_script().returncode, 2)


if __name__ == "__main__":
    unittest.main()
