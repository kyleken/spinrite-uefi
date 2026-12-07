# Safety

What this tool writes, how it avoids the wrong drive, what it does and does
not verify about the software it downloads, and the risks you should weigh
before pointing the result at a drive you care about.

- [What the tool changes](#what-the-tool-changes)
- [What the tool never does](#what-the-tool-never-does)
- [Guards against the wrong drive](#guards-against-the-wrong-drive)
- [How files are written](#how-files-are-written)
- [The install record](#the-install-record)
- [What is verified about the download](#what-is-verified-about-the-download)
- [Checking the download yourself](#checking-the-download-yourself)
- [The risks](#the-risks)
- [A cautious first run](#a-cautious-first-run)
- [Secure Boot](#secure-boot)

## What the tool changes

On the stick, and nowhere else:

| Path | Action |
|---|---|
| `EFI\BOOT\BOOTX64.EFI` | Created, or replaced |
| `EFI\BOOT\rebios.ini` | Created; replaced only if you have not edited it, or with `--reset-config` |
| `EFI\BOOT\spinrite-uefi.json` | Created or replaced |
| `UEFIBOOT.TXT` | Created or replaced |
| `EFI\BOOT\BOOTX64.BAK` | Created only if a `BOOTX64.EFI` from somewhere else was already there |

On the computer you run it on: nothing. It does not install itself, keep a
cache, or write settings. The download is held in memory.

On the target PC: the tool never runs there. Booting the stick does not
change the PC's drives or firmware settings by itself. ReBIOS's documentation
says it keeps the emulated CMOS memory in a firmware variable, `ReBIOSCmos`,
which it writes only when the software it runs has changed CMOS settings.

## What the tool never does

- Format, partition, or write to a raw disk device.
- Ask for or need administrator or root rights.
- Touch `SPINRITE.EXE`, the DOS files, the boot sector, or anything else it
  did not create.
- Write anywhere outside the stick you confirmed.
- Send anything anywhere. Its only network activity is the one download from
  GitHub.

## Guards against the wrong drive

Before anything is written, `install` checks the target. Each check stops
the tool with an explanation.

| Check | Stops when | `--force` |
|---|---|---|
| System location | The target is the drive Windows runs from, or `/` or your home folder on macOS and Linux | Still refused |
| Another system's boot files | The target has an `EFI` folder containing folders other than `BOOT` (for example `EFI\Microsoft`), which is what a PC's own EFI system partition or another OS's installer stick looks like | Still refused |
| SpinRite present | There is no `SPINRITE.EXE` at the top of the target | Allowed, with a note |
| File system | The target is not FAT (FAT12, FAT16, FAT32) | Allowed, with a note |
| Top of a drive | The target is a folder inside a drive | Allowed, with a note |
| Free space | Less room than ReBIOS plus 1 MB | Still refused |

Then it shows you the drive it chose, with its label, file system, and size,
and waits for you to type `y`. Without a keyboard to ask, it refuses unless
`--yes` was given.

`remove` applies the first two checks as well, and by default deletes only
files whose SHA-256 matches what it recorded at install time.

## How files are written

Each file is written as `<name>.new`, flushed to the device, renamed over
the final name, and then read back and compared with what was meant to be
written. If the comparison fails, the tool stops and says the stick may be
failing. An interrupted run can leave a stray `.new` file but not a
half-written `BOOTX64.EFI` under its real name.

The text files (`rebios.ini`, `UEFIBOOT.TXT`) are plain ASCII with DOS line
endings, so they read correctly from DOS and from Notepad.

## The install record

`EFI\BOOT\spinrite-uefi.json` is how `verify` and `remove` know what
`install` did. Example:

```json
{
  "tool": "spinrite-uefi",
  "tool_version": "1.0.0",
  "installed": "2026-12-07",
  "rebios_version": "0.14.3",
  "source": "https://github.com/ReBIOS-Project/ReBIOS/releases/latest/download/rebios.efi",
  "efi_sha256": "<64 hex digits>",
  "efi_size": 1564672,
  "ini_sha256": "<64 hex digits>",
  "notes_sha256": "<64 hex digits>",
  "backup": null
}
```

| Field | Meaning |
|---|---|
| `tool`, `tool_version` | What wrote the record |
| `installed` | The date of the install, from the preparing computer's clock |
| `rebios_version` | The version ReBIOS reports about itself, or `null` if the EFI file did not identify itself as ReBIOS |
| `source` | The URL or local path the EFI file came from |
| `efi_sha256`, `efi_size` | The installed `BOOTX64.EFI` |
| `ini_sha256` | The `rebios.ini` as written; if yours differs, you have edited it, and it is left alone |
| `notes_sha256` | The `UEFIBOOT.TXT` as written |
| `backup` | The name an earlier `BOOTX64.EFI` was kept under, or `null` |

Deleting the record does no harm to the boot. `verify` then cannot compare
hashes, and `remove` needs `--force`.

## What is verified about the download

Be clear about the limits here.

**Checked:**

- The download comes from `github.com/ReBIOS-Project/ReBIOS` over HTTPS,
  with certificate checking on (Python's default).
- The file is a PE image for 64-bit x86 with the "EFI application"
  subsystem. A truncated file, an HTML error page, or a program for another
  kind of machine is rejected.
- The size is plausible (between 64 KB and 32 MB).
- After writing, the copy on the stick is identical to what was downloaded.

**Not checked:**

- **There is no signature check.** At the time of writing the ReBIOS project
  publishes no checksums or signatures with its releases, so there is
  nothing independent to check against. The tool trusts GitHub and the
  ReBIOS project's release process, as you would if you downloaded the file
  in a browser.
- Whether the file really is ReBIOS. The version is read from text inside
  the file, which shows what the file says about itself and nothing more.

The SHA-256 the tool prints is there so that *you* can compare it: against a
second download, against what someone else got for the same release, or
against the stick later.

## Checking the download yourself

To compare the tool's download with one you made in a browser:

```
# Windows (PowerShell)
Get-FileHash rebios.efi -Algorithm SHA256

# macOS
shasum -a 256 rebios.efi

# Linux
sha256sum rebios.efi
```

The result should equal the `SHA-256:` line `install` printed for the same
release, and the `efi_sha256` in the install record.

To build ReBIOS from source instead of trusting a release binary, follow the
"Building" section of the
[ReBIOS README](https://github.com/ReBIOS-Project/ReBIOS#building), then
install the result with `--efi`.

To pin a release you have already used successfully, pass `--version`.

## The risks

The installer is the low-risk part. The larger question is what happens
after the stick boots, and you should weigh that yourself.

**The boot path has not been verified by this project.** The installer is
tested on three operating systems. Running SpinRite through ReBIOS on real
hardware has not been tested by the author, who had neither a copy of
SpinRite nor a UEFI-only machine to test with. The arrangement is the one
ReBIOS documents for any legacy operating system, and its documentation
describes DOS software running under it, but "should work" is not "was seen
to work".

**ReBIOS sits between SpinRite and your drives.** It is a hypervisor, new in
October 2026 and changing every few days. SpinRite at its higher levels
rewrites every sector of a drive. A fault in how a controller's memory
access is translated could, in principle, corrupt what is written. No such
fault is known to this project; the point is that nobody here has looked.

**SpinRite's author has not tested SpinRite this way.** GRC is building its
own UEFI boot support for SpinRite 6.2 and testing it across many machines.
This tool gets none of that testing.

**Firmware changes have side effects.** Switching Secure Boot off can make
Windows ask for a BitLocker recovery key. Changing the storage mode can stop
Windows from starting until you change it back. Both are reversible and both
are covered in [firmware-setup.md](firmware-setup.md), but only if you
prepared.

What follows from that:

- If the drive holds anything you cannot afford to lose, **back it up
  first**. That is sound advice before any SpinRite run on a drive you are
  worried about, and more so here.
- If your firmware has a CSM, use that instead.
- If you can wait for SpinRite 6.2, wait.
- If the drive can be moved to an older PC with a BIOS, that is the proven
  route.

## A cautious first run

On each new machine:

1. **Test the boot with a harmless stick first.** Prepare a BootAble stick
   with `--force` ([how](usage.md#testing-a-pc-before-you-rely-on-it)) and
   check that it reaches a DOS prompt.
2. **Boot the SpinRite stick and look before you run anything.** Are all the
   drives listed? Are their models and sizes right?
3. **Run Level 1 first.** It only reads. If possible, try it first on a
   drive you do not care about, or a spare.
4. **Compare with something you trust.** If Level 1 reports problems on a
   drive that SMART and your operating system consider healthy, suspect the
   arrangement before the drive.
5. **Only then** consider a level that writes, with a backup in hand.
6. **Tell this project what happened**, either way.

## Secure Boot

ReBIOS is not signed with a key that PC firmware trusts, so Secure Boot has
to be off while you use the stick. That weakens the PC's protection against
boot-level malware for as long as it stays off, so switch it back on when
you are finished.

Signing ReBIOS with your own key and enrolling that key in your firmware is
possible, and would let Secure Boot stay on, but it is outside what this
tool does.
