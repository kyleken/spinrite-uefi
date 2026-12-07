# Changelog

Notable changes to spinrite-uefi. Versions follow
[semantic versioning](https://semver.org/); the version is `TOOL_VERSION` in
`spinrite_uefi.py` and is recorded on every stick the tool prepares.

## 1.0.0 (2026-12-07)

First release.

- `install`: adds ReBIOS to an existing SpinRite boot stick as
  `EFI/BOOT/BOOTX64.EFI`, with a `rebios.ini`, an install record, and a
  `UEFIBOOT.TXT` of notes for the target PC.
  - Finds the stick by looking for `SPINRITE.EXE` on mounted drives.
  - Downloads the latest ReBIOS release, a chosen one (`--version`), or uses
    a local file (`--efi`).
  - Checks that the file is a 64-bit x86 UEFI application before writing it.
  - Refuses the system drive, EFI system partitions, non-FAT volumes, and
    drives without `SPINRITE.EXE` (`--force` relaxes the last two).
  - Writes through temporary files and reads everything back.
  - Keeps a `rebios.ini` the user has edited, and backs up a `BOOTX64.EFI`
    that came from somewhere else.
- `verify`: checks a prepared stick against its install record.
- `remove`: deletes only what `install` wrote and restores any backup.
- `find`: lists SpinRite sticks.
- Tested on Linux, macOS, and Windows by unit tests and an end-to-end run
  against a real FAT volume in CI.

Known limitation: booting SpinRite through ReBIOS on real hardware has not
been verified by this project. See `docs/safety.md`.
