# spinrite-uefi

[![CI](https://github.com/kyleken/spinrite-uefi/actions/workflows/ci.yml/badge.svg)](https://github.com/kyleken/spinrite-uefi/actions/workflows/ci.yml)

Makes a [SpinRite](https://www.grc.com/sr/spinrite.htm) 6.x boot stick start
on PCs that only have UEFI: no BIOS, and no CSM or "Legacy boot" option.

SpinRite 6.x is a DOS program, and DOS needs a PC BIOS. This tool adds
[ReBIOS](https://github.com/ReBIOS-Project/ReBIOS) to the USB stick that
SpinRite's own Windows program made. ReBIOS is an open-source UEFI application
that recreates a PC BIOS and passes the real hardware through, so SpinRite
still works on your real drives. The UEFI firmware starts ReBIOS from the
stick, and ReBIOS boots the stick's DOS and SpinRite.

```
python spinrite_uefi.py install
```

The tool only adds four small files. It never formats, repartitions, or writes
to a raw disk, it leaves SPINRITE.EXE and the DOS files alone, and
`python spinrite_uefi.py remove` takes everything off again.

> [!IMPORTANT]
> This is an unofficial community tool. It is not made, endorsed, or supported
> by Gibson Research Corporation (GRC) or by the ReBIOS project. You need your
> own licensed copy of SpinRite; this repository contains none of it.

## Status: read this first

| | |
|---|---|
| **The installer** | Tested. Unit tests plus an end-to-end run on a real FAT volume pass on Linux, macOS, and Windows in [CI](https://github.com/kyleken/spinrite-uefi/actions/workflows/ci.yml). |
| **The boot itself** | **Not yet verified by this project.** Nobody here has yet booted SpinRite through ReBIOS on real hardware and reported back. The design follows ReBIOS's documented method exactly, but treat it as experimental. |
| **ReBIOS** | Young third-party software: first released in October 2026 and updated every few days. It runs underneath SpinRite and between SpinRite and your drives. |
| **Official alternative** | GRC [announced in November 2026](https://forums.grc.com/threads/spinrite-6-2-7-0-for-uefi-coming-soon.2523/) that SpinRite 6.2 will boot on UEFI-only machines, as a free upgrade for SpinRite 6 and 6.1 owners. It was in testing as of 7 December 2026. **When it ships, use it instead of this.** |

Because the boot is unverified, make your first run on any machine a
read-only SpinRite Level 1 pass, and check that the drive list looks right
before you use a level that writes. If you try it, please
[open an issue](https://github.com/kyleken/spinrite-uefi/issues) saying what
machine you used and what happened, working or not.

## Do you need this at all?

Check these first, in order:

1. **Does the PC's firmware have a CSM, "Legacy boot", or "Legacy support"
   option?** Many PCs sold as "UEFI" still have one. Switch it on and the
   SpinRite stick boots the way it always has, with no extra software. This
   tool is for machines where that option does not exist.
2. **Has SpinRite 6.2 been released?** Check
   [GRC's forum](https://forums.grc.com/forums/prerelease/). If it has, use it.
3. Otherwise, read on.

## What the target PC needs

- 64-bit x86 UEFI firmware
- Hardware virtualization: Intel VT-x with EPT, or AMD-V with nested paging.
  PCs new enough to be UEFI-only have it.
- An IOMMU: Intel VT-d or AMD-Vi. ReBIOS refuses to start without one.
- In firmware setup: **Secure Boot off**, **virtualization on**, **IOMMU on**

> [!WARNING]
> If Windows on that PC uses BitLocker or "device encryption", get your
> recovery key or suspend BitLocker **before** you switch Secure Boot off.
> Windows usually asks for the key afterwards. See
> [docs/firmware-setup.md](docs/firmware-setup.md#bitlocker-do-this-first).

## Quick start

1. Make a SpinRite boot stick the normal way, with SpinRite's Windows program.
2. On any computer with [Python](https://www.python.org/downloads/) 3.8 or
   later, download
   [`spinrite_uefi.py`](https://raw.githubusercontent.com/kyleken/spinrite-uefi/main/spinrite_uefi.py)
   (it is a single file with no dependencies), plug the stick in, and run:

   ```
   python spinrite_uefi.py install
   ```

   On Windows, `py spinrite_uefi.py install` also works; on macOS and Linux,
   use `python3`. The tool finds the drive with SPINRITE.EXE on it, downloads
   the latest ReBIOS, checks it, shows what it will do, and asks before
   writing. To name the drive yourself: `install E:\`, `install
   /Volumes/SPINRITE`, or `install /media/you/SPINRITE`.
3. Eject the stick safely.
4. At the target PC, set the three firmware settings above, open the boot
   menu, and choose the stick's **UEFI** entry.

The stick still boots BIOS and CSM machines exactly as before.

What a run looks like:

```
$ python spinrite_uefi.py install
Downloading https://github.com/ReBIOS-Project/ReBIOS/releases/latest/download/rebios.efi

SpinRite stick:  E:\  ("SPINRITE", FAT32, 3.9 GB)
ReBIOS:          0.14.3, 1528 KB
SHA-256:         <the download's hash>

I will add EFI\BOOT\BOOTX64.EFI, rebios.ini and UEFIBOOT.TXT to the stick. Nothing else on it is changed.
Go ahead? [y/N] y

Done. ReBIOS 0.14.3 is on the stick.
Eject the stick safely before you pull it out.
```

## Commands

| Command | What it does |
|---|---|
| `install [STICK]` | Adds ReBIOS to the stick |
| `verify [STICK]` | Checks a prepared stick: files present, intact, FAT |
| `remove [STICK]` | Takes the added files off; the stick is as SpinRite made it |
| `find` | Lists the SpinRite sticks it can see |

Useful `install` options:

| Option | Use |
|---|---|
| `--efi rebios.efi` | Use a ReBIOS you downloaded yourself (no internet needed) |
| `--version v0.14.3` | Install a particular ReBIOS release instead of the latest |
| `--reset-config` | Replace an edited `rebios.ini` with the default |
| `--force` | Prepare a DOS stick without SPINRITE.EXE, such as GRC's free BootAble, to test a PC first |
| `--yes` | Do not ask for confirmation |

Every option, exit code, and environment variable is in
[docs/usage.md](docs/usage.md).

## What ends up on the stick

```
EFI/BOOT/BOOTX64.EFI          ReBIOS, under the name UEFI firmware looks for
EFI/BOOT/rebios.ini           ReBIOS settings (boot_drive = self)
EFI/BOOT/spinrite-uefi.json   install record, used by verify and remove
UEFIBOOT.TXT                  the firmware checklist, for when you are at the PC
```

## How it works

```mermaid
flowchart TD
    A["Power on: UEFI firmware"] --> B["Finds EFI/BOOT/BOOTX64.EFI on the stick: ReBIOS"]
    B --> C["ReBIOS starts a thin hypervisor (VT-x or AMD-V, plus the IOMMU)"]
    C --> D["SeaBIOS: the PC BIOS that DOS expects"]
    D --> E["The stick's own boot sector loads FreeDOS"]
    E --> F["SPINRITE.EXE"]
    F --> G["Your drives: real hardware, passed through"]
```

The stick SpinRite makes is already a FAT volume with a DOS boot sector. UEFI
firmware ignores the boot sector and looks for one file, `EFI/BOOT/BOOTX64.EFI`.
Putting ReBIOS there gives the firmware something to start; ReBIOS then
supplies the BIOS, and the stick's untouched boot sector does the rest.
[docs/how-it-works.md](docs/how-it-works.md) has the full account.

## Documentation

| Document | What is in it |
|---|---|
| [docs/usage.md](docs/usage.md) | Installing Python, every command and option, examples per operating system, exit codes |
| [docs/firmware-setup.md](docs/firmware-setup.md) | BitLocker, the three firmware settings and where vendors put them, boot-menu keys, putting things back |
| [docs/how-it-works.md](docs/how-it-works.md) | Why DOS cannot boot on UEFI, what ReBIOS does, how SpinRite reaches drives, what the installer does step by step |
| [docs/troubleshooting.md](docs/troubleshooting.md) | Problems by symptom, from the installer to the boot to SpinRite's drive list, and how to collect a ReBIOS log |
| [docs/safety.md](docs/safety.md) | Exactly what is written, the guards against the wrong drive, what is and is not verified about the download, the risks |
| [docs/alternatives.md](docs/alternatives.md) | CSM, SpinRite 6.2, installing by hand, the two-stick method, and other routes |
| [docs/faq.md](docs/faq.md) | Short answers to common questions |
| [docs/development.md](docs/development.md) | Code layout, running the tests, CI, how to contribute |
| [CHANGELOG.md](CHANGELOG.md) | Release history |

## No Python? Do it by hand

1. Download `rebios.efi` from the
   [ReBIOS releases page](https://github.com/ReBIOS-Project/ReBIOS/releases).
2. On the SpinRite stick, create the folder `EFI`, and inside it `BOOT`.
3. Copy `rebios.efi` into `EFI\BOOT` and rename it `BOOTX64.EFI`.

That is all ReBIOS needs. The tool adds the checks, the settings file, the
notes on the stick, and a clean way to undo it.

## Credits

- [ReBIOS](https://github.com/ReBIOS-Project/ReBIOS) by Mintsuki and
  contributors does the hard part. It is licensed GPL-2.0 and is downloaded
  from its own project when you run `install`; this repository does not
  include or redistribute it.
- [SeaBIOS](https://www.seabios.org/) is the BIOS that ReBIOS runs.
- SpinRite is a product and trademark of
  [Gibson Research Corporation](https://www.grc.com/). The name is used here
  only to say what this tool is for.

## License

`spinrite_uefi.py` and everything else in this repository:
[0BSD](LICENSE). Use it however you like, with no warranty.
