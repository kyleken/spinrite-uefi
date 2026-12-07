"""End-to-end check of spinrite_uefi.py against a real, mounted FAT volume.

CI runs this on Linux, macOS, and Windows after making a small FAT volume
(see .github/workflows/ci.yml). It is the one test that goes through the
operating system's real volume lookups, a real FAT file system, and the real
ReBIOS download.

    python tests/integration_check.py /media/SPINRITE
    STICK=S:\\ python tests/integration_check.py

To try it by hand, point it at an EMPTY, scratch FAT volume. It writes dummy
SPINRITE.EXE, KERNEL.SYS, and COMMAND.COM files there, so do not aim it at a
real SpinRite stick.

Set SPINRITE_UEFI_TEST_EFI to a rebios.efi to skip the download.
"""

import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TOOL = os.path.join(HERE, os.pardir, "spinrite_uefi.py")
DUMMIES = ("SPINRITE.EXE", "KERNEL.SYS", "COMMAND.COM")
# What an operating system may drop on a volume by itself.
OS_NOISE = ("system volume information", ".fseventsd", ".trashes",
            ".spotlight-v100", "$recycle.bin")


def run(*argv):
    command = [sys.executable, TOOL] + list(argv)
    print("\n$ python spinrite_uefi.py " + " ".join(argv))
    result = subprocess.run(command, capture_output=True, text=True, timeout=300)
    print(result.stdout.rstrip())
    if result.stderr.strip():
        print(result.stderr.rstrip())
    return result


def check(condition, message):
    print("  [%s] %s" % (" ok " if condition else "FAIL", message))
    if not condition:
        sys.exit(1)


def listing(stick):
    return sorted(
        name for name in os.listdir(stick)
        if name.lower() not in OS_NOISE and not name.startswith("._")
    )


def main():
    stick = sys.argv[1] if len(sys.argv) > 1 else os.environ.get("STICK")
    if not stick:
        sys.exit("usage: integration_check.py MOUNTPOINT  (or set STICK)")
    check(os.path.isdir(stick), "%s is mounted" % stick)
    check(listing(stick) == [] or listing(stick) == sorted(DUMMIES),
          "the volume is empty (this script is for scratch volumes only)")

    for name in DUMMIES:
        with open(os.path.join(stick, name), "wb") as handle:
            handle.write(b"dummy file for the spinrite-uefi end-to-end check\r\n")
    before = listing(stick)
    boot = os.path.join(stick, "EFI", "BOOT")
    efi = os.environ.get("SPINRITE_UEFI_TEST_EFI")
    source = ["--efi", efi] if efi else []

    result = run("find")
    check(result.returncode == 0, "find exits 0")
    check(os.path.normcase(stick.rstrip("\\/")) in os.path.normcase(result.stdout),
          "find lists the volume by itself")
    check("not yet prepared" in result.stdout, "find says it is not prepared")

    # No path given: the tool has to find the volume and recognise it as FAT.
    result = run("install", "--yes", *source)
    check(result.returncode == 0, "install (auto-detected stick) exits 0")
    check("Note:" not in result.stdout, "install had nothing to warn about")
    check(os.path.isfile(os.path.join(boot, "BOOTX64.EFI")), "BOOTX64.EFI is there")
    check(os.path.isfile(os.path.join(boot, "rebios.ini")), "rebios.ini is there")
    check(os.path.isfile(os.path.join(stick, "UEFIBOOT.TXT")), "UEFIBOOT.TXT is there")
    with open(os.path.join(boot, "spinrite-uefi.json"), "rb") as handle:
        manifest = json.loads(handle.read().decode("utf-8"))
    check(manifest["efi_size"] == os.path.getsize(os.path.join(boot, "BOOTX64.EFI")),
          "the install record matches the file size")
    if not efi:
        check(bool(manifest["rebios_version"]),
              "the download identifies itself as ReBIOS %s" % manifest["rebios_version"])

    result = run("verify", stick)
    check(result.returncode == 0, "verify exits 0")
    check("FAIL" not in result.stdout, "verify reports no failure")
    check("file system is" in result.stdout, "verify recognised the file system")
    check("matches what was installed" in result.stdout, "verify compared the hash")

    result = run("find")
    check("UEFI boot files present" in result.stdout, "find now says it is prepared")

    result = run("install", stick, "--yes", *source)
    check(result.returncode == 0, "a second install exits 0")
    check(not os.path.exists(os.path.join(boot, "BOOTX64.BAK")),
          "a second install made no backup of its own file")

    result = run("remove", stick, "--yes")
    check(result.returncode == 0, "remove exits 0")
    for path in (os.path.join(boot, "BOOTX64.EFI"), os.path.join(boot, "rebios.ini"),
                 os.path.join(boot, "spinrite-uefi.json"),
                 os.path.join(stick, "UEFIBOOT.TXT")):
        check(not os.path.exists(path), "%s is gone" % os.path.relpath(path, stick))
    check(listing(stick) == before, "the volume lists as it did before: %s" % before)

    result = run("verify", stick)
    check(result.returncode == 1, "verify now exits 1")

    print("\nEnd-to-end check passed on %s." % sys.platform)


if __name__ == "__main__":
    main()
