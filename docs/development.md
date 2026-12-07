# Development

How the code is laid out, how to run the tests, what CI does, and how to
contribute.

- [Repository layout](#repository-layout)
- [Principles](#principles)
- [Code tour](#code-tour)
- [Running the tests](#running-the-tests)
- [How the tests avoid needing a stick](#how-the-tests-avoid-needing-a-stick)
- [The end-to-end check](#the-end-to-end-check)
- [Continuous integration](#continuous-integration)
- [What is not tested](#what-is-not-tested)
- [Contributing](#contributing)
- [Releasing](#releasing)

## Repository layout

```
spinrite_uefi.py                 the tool: one file, standard library only
README.md                        overview and quick start
CHANGELOG.md                     release history
LICENSE                          0BSD
docs/
  usage.md                       commands, options, examples
  firmware-setup.md              settings on the target PC
  how-it-works.md                the boot chain and the installer's steps
  troubleshooting.md             problems by symptom
  safety.md                      what is written, guards, verification, risks
  alternatives.md                other routes, including doing it by hand
  faq.md                         short answers
  development.md                 this file
tests/
  test_spinrite_uefi.py          unit tests (unittest)
  integration_check.py           end-to-end check against a real FAT volume
.github/workflows/ci.yml         runs both on Linux, macOS, and Windows
```

## Principles

These constrain every change.

1. **Files only.** The tool never opens a raw device, formats, or
   partitions. It creates, replaces, and deletes its own named files on a
   mounted volume. If a feature would need more than that, it belongs in
   another tool.
2. **Refuse when unsure.** A check that sometimes stops a legitimate use is
   better than one that sometimes lets a wrong drive through. `--force` may
   relax checks that have honest exceptions. It must never relax the checks
   that protect a computer's own boot files.
3. **Undo exactly.** `remove` deletes only files whose contents the install
   record identifies. Anything the user changed or added stays.
4. **One file, no dependencies.** `spinrite_uefi.py` must run on a stock
   Python 3.8 with nothing installed, on Windows, macOS, and Linux.
5. **Plain messages.** Every stop explains what is wrong and what to do
   about it, in words a SpinRite owner who is not a programmer can act on.
   No tracebacks for foreseeable problems.
6. **Say what is not known.** The documentation states plainly which parts
   are tested and which are not. Keep it that way.

## Code tour

`spinrite_uefi.py`, top to bottom:

| Section | Functions | Purpose |
|---|---|---|
| Constants and texts | `INI_TEXT`, `NOTES_TEXT`, `CHECKLIST` | Everything written to the stick or printed as guidance. The stick's text files are ASCII and are converted to CRLF when written. |
| Paths on the stick | `find_entry`, `resolve`, `write_file`, `remove_quietly`, `remove_with_sidecar` | Case-insensitive lookup (FAT ignores case; a Linux test folder does not), write-then-verify, and deletion. |
| Volumes | `windows_drive_type`, `windows_volume`, `linux_mounts`, `mac_mounts`, `volume_info`, `is_fat`, `describe_volume` | What file system a path is on, whether it is the top of a volume, and its label. One implementation per operating system behind `volume_info`. |
| Finding the stick | `has_spinrite`, `candidate_roots`, `find_sticks`, `pick_stick` | Auto-detection and the handling of the `STICK` argument. |
| Target checks | `is_system_location`, `check_not_system_volume`, `check_stick` | The guards described in [safety.md](safety.md#guards-against-the-wrong-drive). |
| The EFI file | `inspect_efi`, `download`, `obtain_efi` | PE header validation, version detection, and the download. |
| Install record | `load_manifest` | Reading `spinrite-uefi.json`. |
| Commands | `command_install`, `command_verify`, `command_remove`, `command_find` | One function per subcommand. Each returns the process exit code. |
| Entry point | `build_parser`, `main` | Argument parsing; turns a `Problem` into a `Stopped:` message and exit code 2. |

Conventions:

- Foreseeable failures raise `Problem` with a complete, user-facing message.
  `main` prints it. Nothing else should reach the user as an exception.
- Functions that touch the operating system's volume information fail soft:
  they return `None` for "unknown", and the caller decides whether unknown
  is acceptable.
- Output goes through `say`, which flushes, so that prompts and progress
  interleave correctly when output is piped.

### How the EFI file is recognised

`inspect_efi` reads the PE headers directly with `struct`:

| Offset | Field | Required value |
|---|---|---|
| 0 | DOS signature | `MZ` |
| 0x3C | Offset of the PE header | within the file |
| PE + 0 | PE signature | `PE\0\0` |
| PE + 4 | Machine | `0x8664` (x86-64) |
| PE + 24 | Optional-header magic | `0x20B` (PE32+) |
| PE + 24 + 68 | Subsystem | `10` (EFI application) |

The ReBIOS version comes from the string `ReBIOS-<major>.<minor>.<patch>`
that ReBIOS embeds in its binary. A file that passes the header checks but
lacks that string is installed with a note; this is what lets `--efi` accept
another loader.

## Running the tests

From the repository root:

```
python -m unittest discover -s tests -v
```

That takes about a second and needs no stick, no network, and no special
rights. It behaves the same on all three operating systems.

Optional extras, through environment variables:

| Variable | Effect |
|---|---|
| `SPINRITE_UEFI_NETWORK_TESTS=1` | Also download the real ReBIOS from GitHub and check that a missing release is reported properly. |
| `SPINRITE_UEFI_TEST_EFI=path/to/rebios.efi` | Also run `inspect_efi` against a real ReBIOS binary. |

To check the minimum Python version statically:

```
pip install vermin
vermin spinrite_uefi.py
```

## How the tests avoid needing a stick

A temporary folder stands in for the stick. Three functions in the tool are
the seams where tests substitute their own answers:

| Seam | Replaced with | Why |
|---|---|---|
| `volume_info` | A lookup in the test's own table of "volumes" | So a temporary folder can pose as a FAT volume, an exFAT volume, or a folder inside one. |
| `candidate_roots` | The test's list of volumes | So auto-detection searches the temporary folders and not the machine's real drives. |
| `is_system_location` | "No" | Temporary folders live on the system drive on Windows, which the real check rightly refuses. |

The real implementations behind those seams are tested separately:

- `PosixVolumes` runs the real `volume_info` and `candidate_roots` against a
  made-up mount table.
- `MountTableParsing` feeds sample `mount` output to the macOS parser.
- `WindowsLogic` runs the Windows branches on any system by putting `ntpath`
  in place of `os.path`.
- `RealWindows`, `RealMac`, and `RealLinux` call the real operating-system
  interfaces, and are skipped elsewhere.

The synthetic EFI file from `fake_pe()` has just enough PE header to pass or
fail `inspect_efi`, with fields the tests can set wrong one at a time.

## The end-to-end check

`tests/integration_check.py` runs the tool as a user would, as a separate
process, against a real mounted FAT volume: `find`, `install` with
auto-detection and the real download, `verify`, a second `install`, `remove`,
and a final `verify`. It is the one test that exercises the operating
system's real volume lookups on a real FAT file system.

To run it by hand you need an **empty scratch FAT volume**. Do not point it
at a real SpinRite stick: it writes dummy `SPINRITE.EXE`, `KERNEL.SYS`, and
`COMMAND.COM` files.

Linux:

```
truncate -s 64M /tmp/stick.img
mkfs.vfat -n SPINRITE /tmp/stick.img
sudo mkdir -p /media/SPINRITE
sudo mount -o loop,uid=$(id -u),gid=$(id -g) /tmp/stick.img /media/SPINRITE
python tests/integration_check.py /media/SPINRITE
sudo umount /media/SPINRITE
```

macOS:

```
hdiutil create -size 64m -fs MS-DOS -volname SPINRITE /tmp/stick.dmg
hdiutil attach /tmp/stick.dmg
python3 tests/integration_check.py /Volumes/SPINRITE
hdiutil detach /Volumes/SPINRITE
```

Windows: create and attach a small FAT32 virtual disk with Disk Management
or `diskpart` (the CI workflow shows the `diskpart` script), then:

```
set STICK=S:\
python tests\integration_check.py
```

## Continuous integration

`.github/workflows/ci.yml` runs on every push and pull request that changes
something other than documentation.

| Job | Python |
|---|---|
| ubuntu-24.04 | 3.8, the oldest supported (newer runner images no longer offer it) |
| ubuntu-latest | 3.13 |
| windows-latest | 3.13 |
| macos-latest | 3.13 |

Each job:

1. Runs the unit tests with warnings as errors and the network tests on.
2. Creates a small FAT volume the native way: a loop-mounted image on Linux,
   a disk image on macOS, a virtual disk on Windows.
3. Runs the end-to-end check against it.

## What is not tested

- **The boot.** No test starts ReBIOS, DOS, or SpinRite. Doing so needs UEFI
  hardware or nested virtualization with an emulated IOMMU, and a SpinRite
  licence. This is the project's main gap; see
  [safety.md](safety.md#the-risks).
- **Real USB sticks.** CI uses disk images and virtual disks. The file
  system code path is the same, but hardware-specific behaviour (write
  protection, failing flash) is only simulated in unit tests.
- **The stick layout SpinRite produces.** The tests use a FAT volume with
  dummy files. Whether every UEFI firmware accepts the partition layout of a
  real SpinRite stick is unknown; the
  [two-stick method](alternatives.md#the-two-stick-method) is the fallback.

Reports from real use are the only way these gaps close.

## Contributing

Issues and pull requests are welcome. Especially useful:

- **Boot reports.** Machine model, firmware version, ReBIOS version,
  SpinRite version, what worked and what did not.
- **Firmware notes.** Where a vendor hides Secure Boot, VT-d, or the storage
  mode, for [firmware-setup.md](firmware-setup.md).
- **Corrections** to anything in the documentation that turned out wrong.

For code changes:

1. Keep to the [principles](#principles).
2. Add or update tests. A change to a guard needs a test that shows the
   guard still refuses what it should.
3. Run `python -W error -m unittest discover -s tests`.
4. Keep the tool compatible with Python 3.8: no `match`, no `X | Y` type
   unions, no library calls newer than 3.8.
5. If you change what is written to the stick or what a message says,
   update the documents that quote it.

Problems with ReBIOS itself belong with the
[ReBIOS project](https://github.com/ReBIOS-Project/ReBIOS/issues).

## Releasing

1. Update `TOOL_VERSION` in `spinrite_uefi.py`.
2. Add a section to `CHANGELOG.md`.
3. Update the example record in `docs/safety.md` if its fields changed.
4. Commit, wait for CI to pass, then tag: `git tag v1.2.3 && git push --tags`.
