# How it works

Why a SpinRite stick will not boot on a UEFI-only PC, what ReBIOS does about
it, and exactly what this tool does to the stick.

- [The problem](#the-problem)
- [The idea](#the-idea)
- [The boot, step by step](#the-boot-step-by-step)
- [What ReBIOS is](#what-rebios-is)
- [How SpinRite reaches your drives](#how-spinrite-reaches-your-drives)
- [The screen and the keyboard](#the-screen-and-the-keyboard)
- [Why the stick still boots old PCs](#why-the-stick-still-boots-old-pcs)
- [What the installer does](#what-the-installer-does)
- [Design decisions](#design-decisions)

## The problem

SpinRite 6.x is a DOS program. The boot stick that SpinRite's Windows program
makes holds FreeDOS and `SPINRITE.EXE`. Starting it takes three things that a
PC BIOS provides:

1. **A way to boot.** The BIOS reads the first sector of the stick (the boot
   sector) into memory and jumps to it. That code loads FreeDOS.
2. **BIOS services.** DOS does not have its own disk, keyboard, or screen
   drivers. It calls the BIOS through software interrupts: INT 13h for disks,
   INT 10h for the screen, INT 16h for the keyboard.
3. **The hardware of an IBM PC.** DOS programs expect an interrupt
   controller, a timer chip, a keyboard controller, and a VGA card at fixed,
   well-known addresses.

UEFI replaces all of that. UEFI firmware does not run boot sectors; it loads
a program file from a FAT partition instead. It offers no INT 13h. For years,
firmware bridged the gap with a **CSM** (Compatibility Support Module): a
real BIOS tucked inside the UEFI firmware, switched on by a "Legacy boot"
option. PC makers have been removing the CSM since about 2020. A PC without one is called *UEFI class 3*, or "UEFI-only", and it
cannot boot DOS, so it cannot boot SpinRite 6.1.

Newer graphics hardware adds a second obstacle: it no longer carries the
legacy Video BIOS that provides a VGA text screen, and SpinRite draws its
screens by writing straight into VGA text memory.

## The idea

A CSM is software, so it can be supplied from outside the firmware. That is
what [ReBIOS](https://github.com/ReBIOS-Project/ReBIOS) is: a UEFI program
that, once started, puts a PC BIOS back.

UEFI firmware starts a removable drive by looking on its FAT partition for
one specific file:

```
\EFI\BOOT\BOOTX64.EFI
```

A SpinRite stick is already a FAT volume. It just does not have that file, so
UEFI firmware has nothing to start and does not offer the stick as a boot
device. Put ReBIOS on the stick under that name, and the firmware starts
ReBIOS; ReBIOS supplies the BIOS; and the BIOS boots the stick's DOS the
old way, from the boot sector that was there all along.

This tool puts that file there, safely, and that is all it does.

## The boot, step by step

```mermaid
sequenceDiagram
    participant FW as UEFI firmware
    participant RB as ReBIOS (BOOTX64.EFI)
    participant SB as SeaBIOS
    participant DOS as FreeDOS
    participant SR as SpinRite

    FW->>RB: finds and starts EFI/BOOT/BOOTX64.EFI on the stick
    RB->>RB: reads rebios.ini (boot_drive = self)
    RB->>RB: checks VT-x or AMD-V, and the IOMMU
    RB->>RB: starts its hypervisor, sets up the legacy devices
    RB->>SB: starts SeaBIOS inside it
    SB->>SB: finds the drives, sets up INT 13h, 10h, 16h
    SB->>DOS: runs the stick's boot sector
    DOS->>SR: the stick's startup files run SPINRITE.EXE
    SR->>SR: talks to SATA drives directly, to others through INT 13h
```

1. **Firmware.** You pick the stick's UEFI entry from the boot menu. The
   firmware loads `BOOTX64.EFI`, which is ReBIOS.
2. **ReBIOS reads its settings** from `rebios.ini` in the same folder. This
   tool writes one active setting, `boot_drive = self`, meaning "boot the
   drive I was started from". That is ReBIOS's default too; it is written
   out so that the file documents itself.
3. **ReBIOS checks the machine.** It needs hardware virtualization and an
   IOMMU. If either is missing or switched off, it prints what is wrong and
   returns to the firmware. Nothing has been changed at that point.
4. **ReBIOS starts its hypervisor** and creates the legacy devices a modern
   PC lacks.
5. **SeaBIOS runs.** SeaBIOS is the open-source BIOS used by QEMU and
   coreboot. It finds the drives and installs the BIOS services.
6. **SeaBIOS boots the stick.** ReBIOS considers a drive "legacy bootable"
   when its first sector ends with the boot signature `55 AA` and contains
   code. A SpinRite stick qualifies. SeaBIOS loads that sector and runs it.
7. **FreeDOS starts**, then SpinRite, as on any BIOS PC.

## What ReBIOS is

The short version, from its own documentation: ReBIOS runs SeaBIOS, and the
operating system SeaBIOS boots, under a minimal hypervisor that uses Intel
VT-x or AMD-V. The hypervisor passes the real hardware through and emulates
only what modern PCs no longer have.

Two points matter for SpinRite:

**It is not an emulator in the usual sense.** DOS and SpinRite run directly
on the real processor and drive the real disk controllers. There is no
virtual disk and no translation layer on the disk path. ReBIOS steps in only
for the pieces that are missing from a modern PC: the 8259 interrupt
controllers, the 8254 timer, the keyboard controller, the CMOS clock, and a
VGA when the graphics hardware has no legacy Video BIOS.

**Why it needs an IOMMU.** Disk controllers move data by reading and writing
memory themselves (DMA). Under a hypervisor, the memory addresses DOS sees
are not necessarily the machine's real ones. The IOMMU translates the
controllers' accesses so that they land where DOS expects. This is why
ReBIOS insists on VT-d or AMD-Vi.

ReBIOS replaced an earlier project, CSMWrap, which started SeaBIOS on the
bare hardware without a hypervisor. The difference that matters most here is
the screen: where CSMWrap had no legacy Video BIOS to use, only text printed
through BIOS calls appeared, and SpinRite writes to video memory directly.
ReBIOS emulates a complete VGA in that case.

ReBIOS is developed by Mintsuki and contributors and licensed GPL-2.0. This
tool downloads it from the ReBIOS project when you run `install`; it is not
part of this repository.

## How SpinRite reaches your drives

According to
[GRC](https://forums.grc.com/threads/spinrite-6-2-7-0-for-uefi-coming-soon.2523/),
SpinRite 6.1 has its own drivers for parallel ATA and for
SATA drives on AHCI controllers. It talks to those controllers directly and
does not go through the BIOS. For everything else, including NVMe and USB
drives, it uses the BIOS's INT 13h service.

Under ReBIOS that works out as:

| Drive | Path |
|---|---|
| SATA, controller in AHCI mode | SpinRite's own AHCI driver talks to the real controller. ReBIOS passes the controller through; the IOMMU keeps its DMA correct. |
| NVMe | SpinRite calls INT 13h; SeaBIOS's NVMe driver does the work. |
| USB | SpinRite calls INT 13h; ReBIOS and SeaBIOS drive the USB controller, as a BIOS's "legacy USB support" does. |
| SATA or NVMe behind RAID, Intel RST, or VMD | Not visible. Neither SeaBIOS nor SpinRite has a driver for those controller modes. See [firmware-setup.md](firmware-setup.md#storage-mode-raid-rst-and-vmd). |

This is the same division of labour as on a real BIOS PC. What differs is
whose BIOS it is: SeaBIOS, not the PC maker's.

This path is the part of the whole arrangement that **this project has not
yet verified on real hardware**. See [safety.md](safety.md#the-risks).

## The screen and the keyboard

**Screen.** If the PC has a graphics card with a legacy Video BIOS, ReBIOS
has SeaBIOS run it, and the screen behaves as on an old PC. Otherwise, which
is the usual case on UEFI-only machines with integrated graphics, ReBIOS
emulates a VGA and draws it on the firmware's framebuffer, scaled to the
screen. Its documentation says that text modes and direct writes to video
memory work as on a real VGA, which is what SpinRite needs.

By default the picture is stretched to fill the screen. `vga_scaling =
aspect` in `rebios.ini` shows it in a 4:3 shape instead.

**Keyboard.** ReBIOS drives the USB controllers until an operating system
takes them over, and presents a USB keyboard as a PS/2 keyboard. DOS never
takes them over, so the keyboard keeps working throughout.

## Why the stick still boots old PCs

Nothing that a BIOS uses is touched: not the boot sector, not the partition
table, not FreeDOS, not `SPINRITE.EXE`. A BIOS or CSM machine never looks in
the `EFI` folder. To DOS it is one more directory on the disk. The same stick
therefore boots both kinds of machine, each by its own route.

## What the installer does

`python spinrite_uefi.py install`, in order:

1. **Finds the stick.** With no path given, it looks through mounted drives
   for one with `SPINRITE.EXE` at the top.
2. **Checks the target.** It refuses the drive the operating system runs
   from, anything that looks like a computer's EFI system partition, a drive
   without `SPINRITE.EXE`, a file system that is not FAT, and a folder that is
   not the top of a drive. The details are in
   [safety.md](safety.md#guards-against-the-wrong-drive).
3. **Gets ReBIOS.** From
   `https://github.com/ReBIOS-Project/ReBIOS/releases/latest/download/rebios.efi`,
   or the file given with `--efi`.
4. **Inspects it.** It parses the file's PE header and requires a 64-bit x86
   UEFI application. It reads the ReBIOS version from the text inside the
   file. A web page or an error message saved in place of the download fails
   here.
5. **Checks free space** on the stick.
6. **Asks.** It shows the stick, the version, and the SHA-256 of the file,
   and waits for "y".
7. **Writes.** Each file is written under a temporary name, flushed to the
   stick, renamed into place, and read back and compared. A failing stick is
   caught here instead of at boot time.
8. **Records** what it did in `EFI\BOOT\spinrite-uefi.json`, so that `verify`
   can check the stick later and `remove` can undo exactly this and no more.

## Design decisions

**Files only.** Creating a boot stick from scratch means formatting a drive,
and a tool that formats drives can format the wrong one. SpinRite already
makes the stick. This tool only ever creates, replaces, and deletes its own
named files on an already-mounted volume, through the operating system's
ordinary file calls. It needs no administrator rights, and its worst case is
a stick with a few extra files.

**Build on ReBIOS; do not reimplement it.** A BIOS compatibility layer is a
hypervisor, a set of device emulations, and a BIOS. ReBIOS is a serious,
active project that does this and is tested against legacy operating
systems. A fresh implementation would be far less trustworthy, sitting
underneath a tool that people point at drives they care about.

**Download ReBIOS; do not bundle it.** ReBIOS fixes hardware-specific bugs
every few days. Fetching the current release at install time means the stick
gets those fixes, and this repository never ships a stale or modified copy.
`--version` and `--efi` are there for when you need a specific one.

**One file, no dependencies.** The tool is a single Python file that uses
only the standard library, so it can be read in one sitting and run anywhere
Python runs, with nothing to install.

**Refuse when unsure.** The checks err towards stopping. `--force` relaxes
the ones that have legitimate exceptions (a DOS stick without SpinRite) and
none of the ones that protect a computer's own boot files.

**Leave a record and a way back.** The install record makes `remove` exact:
it deletes only files whose contents it recognises as its own.
