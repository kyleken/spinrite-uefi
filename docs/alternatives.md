# Alternatives

Other ways to run SpinRite on, or for, a UEFI machine. Several of them are
better than this tool when they are available to you. They are listed
roughly from most to least preferable.

- [Switch on the CSM, if the PC has one](#switch-on-the-csm-if-the-pc-has-one)
- [SpinRite 6.2](#spinrite-62)
- [Move the drive to a PC with a BIOS](#move-the-drive-to-a-pc-with-a-bios)
- [This tool](#this-tool)
- [Installing ReBIOS by hand](#installing-rebios-by-hand)
- [The two-stick method](#the-two-stick-method)
- [CSMWrap](#csmwrap)
- [A virtual machine](#a-virtual-machine)
- [Comparison](#comparison)

## Switch on the CSM, if the PC has one

"UEFI system" covers two different things. Many PCs with UEFI firmware,
including most made before about 2020 and plenty of desktop motherboards
since, still contain a CSM: a real BIOS that the firmware can switch on.

Look in firmware setup, usually under *Boot*, for *CSM*, *Launch CSM*,
*Legacy Boot*, *Legacy Support*, or *Boot Mode: UEFI / Legacy / Both*. You
normally have to switch Secure Boot off before the option becomes available.

If it is there, switch it on, boot the SpinRite stick from its non-UEFI
entry, and you are running SpinRite the way GRC supports it. You do not need
this tool or ReBIOS. Switch the CSM off again afterwards if Windows was
installed in UEFI mode.

One catch: on some boards the CSM cannot be enabled while the display runs
from integrated graphics or from a graphics card without a legacy Video
BIOS. The option is greyed out, or the screen stays black. In that case,
read on.

## SpinRite 6.2

GRC [announced in November
2026](https://forums.grc.com/threads/spinrite-6-2-7-0-for-uefi-coming-soon.2523/)
that the first test release of what will become SpinRite 6.2 was booting on
UEFI-only machines, with mixed results across machines at that stage, and
that it would be followed by SpinRite 7. Steve Gibson has said on the
[Security Now podcast](https://twit.tv/posts/transcripts/security-now-1104-transcript)
that 6.2 will be a free upgrade for owners of SpinRite 6 and 6.1.

As of 7 December 2026 it had not been released. Check
[GRC's pre-release forum](https://forums.grc.com/forums/prerelease/) for the
current state.

When it is out, it is the right answer: made and tested by SpinRite's
author, with support. Use it and remove this tool's files from your stick.

## Move the drive to a PC with a BIOS

If the drive comes out of the machine, an older PC with a BIOS or a CSM will
run SpinRite on it without anything new:

- A SATA drive goes on any spare SATA port. This is the best case: SpinRite
  6.1 uses its own AHCI driver.
- An M.2 NVMe drive needs a machine with an M.2 slot, or a PCIe adapter card,
  and a BIOS that can see NVMe drives.
- A USB enclosure or dock works with any drive, but SpinRite then reaches it
  through the BIOS's USB support, which is slower.

This is proven and needs no firmware changes on the UEFI machine. It is not
an option for drives soldered to the board, which rules out many recent
laptops.

## This tool

ReBIOS on the SpinRite stick itself. One stick, one command, reversible. See
the [README](../README.md). Experimental; read
[safety.md](safety.md#the-risks).

## Installing ReBIOS by hand

Exactly what the tool does, minus the checks, the settings file, the notes,
and the undo:

1. Download `rebios.efi` from the
   [ReBIOS releases page](https://github.com/ReBIOS-Project/ReBIOS/releases).
2. Open the SpinRite stick in your file manager.
3. Create a folder named `EFI`. Inside it, create a folder named `BOOT`.
4. Copy `rebios.efi` into `EFI\BOOT`.
5. Rename it to `BOOTX64.EFI`.
6. Eject the stick safely.

ReBIOS's default is to boot the drive it was started from, so no settings
file is needed. To change settings later, create a text file named
`rebios.ini` next to `BOOTX64.EFI`; the options are in the
[ReBIOS README](https://github.com/ReBIOS-Project/ReBIOS#options).

To undo it, delete the `EFI` folder.

Make sure your file manager shows file extensions, or you may end up with
`BOOTX64.EFI.efi`. On Windows: Explorer > *View > Show > File name
extensions*.

## The two-stick method

Use this when the target PC's firmware will not offer the SpinRite stick as
a UEFI boot device even after `install`. Some firmware is particular about
how a stick is partitioned or formatted and ignores layouts it does not
like. The ReBIOS project publishes a ready-made stick image in a layout made
for UEFI firmware.

You need a second USB stick. Any small one will do; **everything on it is
erased**.

1. Download `rebios-usb.img` from the
   [ReBIOS releases page](https://github.com/ReBIOS-Project/ReBIOS/releases).
2. Write it to the second stick as a raw image:
   - Windows: [Rufus](https://rufus.ie/) or
     [balenaEtcher](https://etcher.balena.io/). Pick the image, pick the
     stick, write.
   - macOS and Linux: balenaEtcher, or
     `sudo dd if=rebios-usb.img of=/dev/sdX bs=4M` with the right device in
     place of `/dev/sdX`. `dd` overwrites whatever device you name without
     asking, so be certain.
3. Leave the SpinRite stick exactly as SpinRite made it. If you ran `install`
   on it, that does no harm.
4. Plug in **both** sticks.
5. Boot the ReBIOS stick's UEFI entry.
6. ReBIOS then boots the PC's other drives in this order: internal drives
   that have something to boot, then CDs, then USB drives. On a UEFI-only PC
   the internal drive normally has no legacy boot code, so the SpinRite stick
   is chosen. If something else starts, press **Esc** at SeaBIOS's prompt and
   pick the SpinRite stick from the menu.

To make it choose the SpinRite stick every time, edit
`EFI\BOOT\rebios.ini` on the ReBIOS stick and set `boot_drive` to part of the
SpinRite stick's model name, as ReBIOS lists it with `verbose = true`:

```ini
boot_drive = SanDisk Ultra
```

(Windows does not give the ReBIOS stick's partition a drive letter
automatically. Edit the file from Linux or macOS, or assign a letter with
`diskpart`.)

## CSMWrap

[CSMWrap](https://github.com/CSMWrap/CSMWrap) is the project ReBIOS replaced.
It starts SeaBIOS directly on the hardware, without a hypervisor, and so
needs neither virtualization nor an IOMMU. Its own README now marks it as
deprecated in favour of ReBIOS.

It is a poor fit for SpinRite on most UEFI-only machines for one reason: the
screen. Where the graphics hardware has no legacy Video BIOS, CSMWrap falls
back to a minimal one with which only text printed through BIOS calls is
shown. SpinRite draws by writing to video memory, so its screens do not
appear properly.

It may still be worth a try on a machine that has no IOMMU (so ReBIOS cannot
run) **and** a separate graphics card with a legacy Video BIOS. It installs
the same way: its EFI file goes on the stick as `EFI\BOOT\BOOTX64.EFI`.
`spinrite_uefi.py install --efi csmwrap.efi` will do that, noting that the
file is not ReBIOS.

## A virtual machine

Running the SpinRite stick inside VirtualBox, VMware, QEMU, or Hyper-V, with
a physical drive attached to the virtual machine, does boot SpinRite. It is
not recommended for real work:

- SpinRite sees the virtual machine's emulated disk controller, not the real
  one. Its direct hardware access, timing measurements, and error reporting
  describe the emulation.
- The host operating system is still running, still has the drive's
  controller, and may be using the drive.
- Attaching a raw physical disk to a virtual machine is easy to get wrong,
  and the wrong disk is one typing mistake away.

It is fine for looking at SpinRite's interface, and not for recovering a
drive.

## Comparison

| Route | Extra hardware | Firmware changes | SpinRite talks to real controller | Tested by GRC |
|---|---|---|---|---|
| CSM | None | Secure Boot off, CSM on | Yes | Yes |
| SpinRite 6.2 (when released) | None | Per GRC's instructions | Per GRC | Yes |
| Drive moved to a BIOS PC | An older PC | None on the UEFI PC | Yes | Yes |
| This tool (ReBIOS on the stick) | None | Secure Boot off, VT-x and IOMMU on | Yes, passed through | No |
| Two sticks | A second stick | Same as above | Yes, passed through | No |
| CSMWrap | Usually a graphics card with a Video BIOS | Secure Boot off, more | Yes | No |
| Virtual machine | None | None | No | No |
