# Usage

Everything about running `spinrite_uefi.py`: getting Python, each command and
option, examples for each operating system, exit codes, and what the tool
prints.

- [Before you start](#before-you-start)
- [Getting Python](#getting-python)
- [Getting the tool](#getting-the-tool)
- [Naming the stick](#naming-the-stick)
- [install](#install)
- [verify](#verify)
- [remove](#remove)
- [find](#find)
- [Exit codes](#exit-codes)
- [Environment variables](#environment-variables)
- [Common tasks](#common-tasks)

## Before you start

You need:

1. **A SpinRite boot stick**, made the normal way with SpinRite's Windows
   program. The tool adds to that stick; it does not create one.
2. **A computer to prepare the stick on.** Any Windows, macOS, or Linux
   machine with Python 3.8 or later. It does not have to be the PC you want to
   run SpinRite on.
3. **An internet connection** on that computer, or a `rebios.efi` you
   downloaded elsewhere (see [Working offline](#working-offline)).

You do not need administrator or root rights. The tool writes ordinary files
to a mounted drive, the same as dragging files onto the stick.

## Getting Python

Check whether you already have it:

```
python --version
```

Any version from 3.8 up is fine. No extra packages are needed.

| System | If it is missing |
|---|---|
| Windows | Install from [python.org](https://www.python.org/downloads/windows/) or the Microsoft Store. The python.org installer also gives you the `py` launcher, so `py spinrite_uefi.py ...` works. |
| macOS | Install from [python.org](https://www.python.org/downloads/macos/), or `brew install python`. The command is `python3`. |
| Linux | It is almost certainly there as `python3`. Otherwise use your package manager, e.g. `sudo apt install python3`. |

In the examples below, write `python3` or `py` where your system wants it.

If you would rather not install Python at all, the
[by-hand method](alternatives.md#installing-rebios-by-hand) takes three steps.

## Getting the tool

The tool is the single file `spinrite_uefi.py`. Any of these works:

- Download
  [spinrite_uefi.py](https://raw.githubusercontent.com/kyleken/spinrite-uefi/main/spinrite_uefi.py)
  directly (right-click, "Save link as").
- Download the repository as a ZIP from the green **Code** button on GitHub.
- `git clone https://github.com/kyleken/spinrite-uefi`

Open a terminal (Command Prompt or PowerShell on Windows) in the folder that
holds the file.

## Naming the stick

Every command except `find` takes the stick as an optional argument: the
drive or mount point where the stick's files appear.

| System | Looks like |
|---|---|
| Windows | `E:\` (also accepted: `E:`, `E`, `e:`) |
| macOS | `/Volumes/SPINRITE` |
| Linux | `/media/you/SPINRITE` or `/run/media/you/SPINRITE` |

**Leave it out and the tool looks for the stick itself.** It searches mounted
drives for one with `SPINRITE.EXE` at the top:

- On Windows, every removable and fixed drive letter.
- On macOS and Linux, every mounted FAT volume.

If it finds exactly one, it uses it, and shows you which before asking to go
ahead. If it finds none or more than one, it stops and tells you to name the
drive.

On Linux the stick has to be mounted first. Desktop file managers do this when
you click the stick. On a system without one:

```
sudo mount -o uid=$(id -u),gid=$(id -g) /dev/sdX1 /mnt/stick
```

(replace `/dev/sdX1` with the stick's partition, as `lsblk` shows it).

## install

```
python spinrite_uefi.py install [STICK] [--efi FILE] [--version TAG]
                                [--reset-config] [--force] [--yes]
```

Adds ReBIOS to the stick. In order, it:

1. Finds the stick and checks it is a sensible target
   ([the checks](safety.md#guards-against-the-wrong-drive)).
2. Downloads `rebios.efi` from the ReBIOS project's latest GitHub release, or
   reads the file you gave with `--efi`.
3. Checks that the file is a 64-bit x86 UEFI application and reads its ReBIOS
   version ([what is verified](safety.md#what-is-verified-about-the-download)).
4. Checks the stick has room for it (about 2.5 MB).
5. Shows the stick, the ReBIOS version, and the file's SHA-256, and asks
   `Go ahead? [y/N]`.
6. Writes the files, reading each one back to confirm it was stored correctly.
7. Prints the firmware checklist for the target PC.

| Option | Meaning |
|---|---|
| `STICK` | The stick's drive or mount point. Optional; see [Naming the stick](#naming-the-stick). |
| `--efi FILE` | Install this `rebios.efi` instead of downloading one. Nothing is fetched from the network. |
| `--version TAG` | Download a particular ReBIOS release, e.g. `--version v0.14.3` (the `v` is optional). Without it, the latest release is used. Ignored when `--efi` is given. |
| `--reset-config` | Overwrite `rebios.ini` with the default even if you have edited it. Without this, an edited file is kept. |
| `--force` | Go ahead although the stick has no `SPINRITE.EXE`, is not FAT, or is a folder inside a drive. Use it for another DOS boot stick, such as one made by GRC's free BootAble. It does **not** override the refusal to write to the system drive or to an EFI system partition. |
| `--yes`, `-y` | Do not ask for confirmation. Required when there is no keyboard to ask, for example in a script. |

Running `install` again is safe. It replaces ReBIOS with the version you
asked for (this is how you upgrade), keeps a `rebios.ini` you have edited,
and rewrites the notes file.

If the stick already has an `EFI\BOOT\BOOTX64.EFI` that this tool did not put
there, it is kept as `EFI\BOOT\BOOTX64.BAK`, and `remove` puts it back.

### What it writes

| File | Contents |
|---|---|
| `EFI\BOOT\BOOTX64.EFI` | ReBIOS, byte for byte as downloaded |
| `EFI\BOOT\rebios.ini` | ReBIOS settings. Only `boot_drive = self` is active; troubleshooting settings are included but commented out. |
| `EFI\BOOT\spinrite-uefi.json` | The install record ([format](safety.md#the-install-record)) |
| `UEFIBOOT.TXT` | Plain-text notes for when you are at the target PC: firmware settings, how to start, what to try when something goes wrong. It fits an 80-column DOS screen, so `TYPE UEFIBOOT.TXT` works from DOS. |

## verify

```
python spinrite_uefi.py verify [STICK]
```

Checks a stick without changing it. Useful before you walk to the target PC,
or when a stick that used to work no longer does.

```
Checking E:\  ("SPINRITE", FAT32, 3.9 GB)
  [ ok ] SPINRITE.EXE is on the stick
  [ ok ] KERNEL.SYS (DOS) is on the stick
  [ ok ] COMMAND.COM (DOS) is on the stick
  [ ok ] file system is FAT32
  [ ok ] BOOTX64.EFI is a 64-bit UEFI application (ReBIOS 0.14.3)
  [ ok ] BOOTX64.EFI matches what was installed
  [ ok ] rebios.ini is present

The stick is ready.
```

| Mark | Meaning |
|---|---|
| `[ ok ]` | Checked and fine |
| `[FAIL]` | A problem that will stop the stick from working; the exit code is 1 |
| `[ ?? ]` | Could not be checked, or unusual but not necessarily wrong |

`BOOTX64.EFI matches what was installed` compares the file's SHA-256 with the
one recorded at install time. It catches a stick that has gone bad or a file
that something else has replaced.

## remove

```
python spinrite_uefi.py remove [STICK] [--force] [--yes]
```

Takes the added files off the stick and removes the `EFI\BOOT` and `EFI`
folders if they are then empty. Afterwards the stick is as SpinRite made it.

`remove` is careful about what it deletes:

- It deletes `BOOTX64.EFI` only if it is the file this tool installed (same
  SHA-256 as in the install record).
- It deletes `rebios.ini` only if you have not edited it.
- It leaves anything else in `EFI\BOOT` alone, such as a `rebios-last.log`
  that ReBIOS wrote.
- If `install` set aside an earlier `BOOTX64.EFI` as `BOOTX64.BAK`, it puts
  that back.

| Option | Meaning |
|---|---|
| `--force` | Delete `BOOTX64.EFI` and `rebios.ini` even if they have changed or there is no install record (for a stick prepared by hand). |
| `--yes`, `-y` | Do not ask for confirmation. |

## find

```
python spinrite_uefi.py find
```

Lists the SpinRite sticks the tool can see, and whether each already has UEFI
boot files:

```
E:\  ("SPINRITE", FAT32, 3.9 GB)  not yet prepared
```

## Exit codes

| Code | Meaning |
|---|---|
| 0 | Success |
| 1 | `verify` found a problem; `find` found no stick; or you answered "no" at the prompt |
| 2 | The tool stopped with an explanation (wrong drive, bad download, no room, ...), or the command line was wrong |
| 130 | Interrupted with Ctrl-C |

When the tool stops with code 2 it prints `Stopped:` followed by the reason,
and it has not written anything unless the message says so.

## Environment variables

| Variable | Effect |
|---|---|
| `SPINRITE_UEFI_URL` | Download `rebios.efi` from this URL instead of the ReBIOS project's latest release. For a mirror on a restricted network. The file gets the same checks. Ignored when `--efi` or `--version` is given. |
| `HTTPS_PROXY`, `HTTP_PROXY`, `NO_PROXY` | Honoured in the usual way, through Python's standard library. |

## Common tasks

### Upgrading ReBIOS

ReBIOS is released often. To put the newest one on a prepared stick, run
`install` again:

```
python spinrite_uefi.py install
```

Your edited `rebios.ini`, if any, is kept.

### Going back to an earlier ReBIOS

If a new ReBIOS release misbehaves on your machine:

```
python spinrite_uefi.py install --version v0.14.2
```

Release tags are listed on the
[ReBIOS releases page](https://github.com/ReBIOS-Project/ReBIOS/releases).

### Working offline

On a machine with internet access, download `rebios.efi` from the
[ReBIOS releases page](https://github.com/ReBIOS-Project/ReBIOS/releases).
Carry it over, then:

```
python spinrite_uefi.py install --efi rebios.efi
```

### Testing a PC before you rely on it

GRC's free BootAble utility (from [grc.com](https://www.grc.com/)) makes a
FreeDOS stick for exactly this purpose: finding out whether a machine can boot
DOS. Make a
BootAble stick, then:

```
python spinrite_uefi.py install E:\ --force
```

`--force` is needed because the stick has no `SPINRITE.EXE`. If that stick
reaches a DOS prompt on the target PC, a SpinRite stick prepared the same way
should too.

### Using it in a script

```
python spinrite_uefi.py install /media/you/SPINRITE --yes && \
python spinrite_uefi.py verify /media/you/SPINRITE
```

Both commands exit non-zero on failure.

### Changing ReBIOS settings

Edit `EFI\BOOT\rebios.ini` on the stick with any text editor. Lines that
start with `;` are switched off; remove the `;` to switch one on. The file
that `install` writes contains the settings most useful for troubleshooting.
The complete list is in the
[ReBIOS README](https://github.com/ReBIOS-Project/ReBIOS#options).

To get the default file back:

```
python spinrite_uefi.py install --reset-config
```
