# Troubleshooting

Problems by symptom, in the order you would meet them: preparing the stick,
getting the firmware to start it, ReBIOS, DOS, and SpinRite.

- [Preparing the stick](#preparing-the-stick)
- [The firmware will not start the stick](#the-firmware-will-not-start-the-stick)
- [ReBIOS starts, then stops](#rebios-starts-then-stops)
- [The screen](#the-screen)
- [DOS does not start](#dos-does-not-start)
- [SpinRite does not see a drive](#spinrite-does-not-see-a-drive)
- [The keyboard does not work](#the-keyboard-does-not-work)
- [Afterwards: Windows problems](#afterwards-windows-problems)
- [Getting a ReBIOS log](#getting-a-rebios-log)
- [Where to report what](#where-to-report-what)

## Preparing the stick

These are messages from `spinrite_uefi.py`. When it prints `Stopped:` it has
not written anything unless the message says otherwise.

### "I found no mounted drive with SPINRITE.EXE on it"

- Is the stick plugged in and showing in your file manager? On Linux it must
  be mounted; clicking it in the file manager does that.
- Is it the stick SpinRite's Windows program made? The tool looks for
  `SPINRITE.EXE` at the top of the drive.
- Name the drive yourself: `python spinrite_uefi.py install E:\`.

### "More than one drive has SPINRITE.EXE on it"

Name the one you mean, as the message shows.

### "There is no SPINRITE.EXE on ..."

You named a drive that is not a SpinRite stick. If that is deliberate (a
BootAble stick, or another DOS stick), add `--force`.

### "The stick's file system is exfat / ntfs / ..."

UEFI firmware is only required to read FAT. SpinRite makes FAT sticks, so
this usually means the wrong drive. If you reformatted the stick yourself,
make it again with SpinRite's Windows program.

### "... is the drive Windows runs from" / "... is not a USB stick"

You named your system drive, or your home folder. Name the stick.

### "... already holds boot files for something else"

The drive has an `EFI` folder with another system's boot files in it, such
as `EFI\Microsoft`. That is what a computer's own EFI system partition, or
an installer stick for another operating system, looks like. The tool will
not write there, even with `--force`. Use a stick that holds only SpinRite.

### "The download failed"

- Check the internet connection.
- Behind a proxy, set `HTTPS_PROXY`.
- Or download `rebios.efi` yourself from the
  [ReBIOS releases page](https://github.com/ReBIOS-Project/ReBIOS/releases)
  and use `--efi rebios.efi`.

### "The download is a web page, not the EFI file"

Something between you and GitHub answered instead of GitHub: a captive
portal (hotel or cafe Wi-Fi), a corporate filter, or a login page. Open a
browser, get properly online, and try again, or use `--efi`.

### "The EFI file is not built for 64-bit x86 PCs"

You passed the wrong file to `--efi`. It has to be ReBIOS's `rebios.efi`.

### "Could not create ...", "Could not write ..."

The stick is write-protected or mounted read-only.

- Some sticks and SD-card adapters have a lock switch.
- On Linux, a FAT volume with errors gets mounted read-only. Unmount it, run
  `sudo fsck.vfat -a /dev/sdX1`, and mount it again.
- On Linux, if the stick was mounted by root, your user may not be allowed
  to write. Mount it with `-o uid=$(id -u),gid=$(id -g)`.

### "... does not read back as written"

What was read back from the stick differs from what was written. The stick
is failing. Use another one.

### "The stick has only ... KB free"

ReBIOS needs about 2.5 MB. Remove something you added to the stick.

## The firmware will not start the stick

### The stick is not in the boot menu, or only as a non-UEFI entry

Work through these in order:

1. **Run `python spinrite_uefi.py verify`** on the preparing computer. It
   must say "The stick is ready".
2. **Secure Boot must be off.** With it on, many firmwares hide or refuse
   unsigned boot files without saying why.
3. **Try another USB port**, directly on the machine, not through a hub or
   dock. Some firmware only boots from certain ports.
4. **Look for a "USB boot" setting** in firmware setup and enable it. Some
   business laptops disable booting from USB by default.
5. **Use "boot from file"** if the firmware offers it (HP and some others
   do): browse to the stick and pick `EFI\BOOT\BOOTX64.EFI`.
6. **Use the two-stick method.** Some firmware is particular about how a
   stick is partitioned and will not look at SpinRite's layout. Put ReBIOS on
   a second stick of its own:
   [alternatives.md](alternatives.md#the-two-stick-method).

### "Secure Boot violation", "Invalid signature detected", or a red box

Secure Boot is still on. Switch it off
([firmware-setup.md](firmware-setup.md)).

### The PC boots straight into Windows

You did not get the boot menu. Use the key for your machine
([list](firmware-setup.md#getting-into-firmware-setup)), or from Windows hold
Shift while clicking Restart, then choose *Use a device*.

## ReBIOS starts, then stops

ReBIOS explains itself when it cannot run, then returns to the firmware.
Nothing on the PC has been changed when this happens. If the message goes by
too fast, switch on `verbose = true` in `rebios.ini`.

### It says it needs an IOMMU, or that the firmware reports none

Switch on VT-d (Intel) or IOMMU / AMD-Vi (AMD) in firmware setup. On AMD
boards, set it to *Enabled* explicitly; *Auto* can mean off.

If the setting does not exist, the machine may have no IOMMU, or its maker
has hidden it. ReBIOS cannot run there. See
[alternatives.md](alternatives.md).

### It says it cannot run here, or mentions virtualization

Switch on Intel Virtualization Technology (VT-x) or SVM Mode (AMD) in
firmware setup. Some firmware needs a full power-off, not only a restart,
before a change to this setting takes effect.

### It names the machine's integrated graphics

ReBIOS does not run on a few older Intel integrated graphics chips whose
VT-d support is faulty (its documentation names Broadwell, and Ironlake in
some processors). A UEFI-only machine is unlikely to be that old. If the
machine has a separate graphics card, connect the screen to that.

### It stops with an error after starting (a "panic", a register dump, a hang)

That is a ReBIOS bug or an incompatibility with your machine.

1. Run `python spinrite_uefi.py install` again to get the newest ReBIOS.
   Hardware-specific fixes are released every few days.
2. If the newest one is the problem, try the previous release with
   `--version`.
3. [Get a log](#getting-a-rebios-log) and report it to the ReBIOS project.

## The screen

### The screen stays black, or shows garbage, once ReBIOS has started

In `rebios.ini`, remove the `;` in front of:

```ini
vga_emulation = always
```

This makes ReBIOS use its own emulated VGA even where it would have tried
the graphics card's Video BIOS.

On Intel integrated graphics, if that does not help, add:

```ini
igpu_stolen_remap = false
```

### SpinRite's screen is stretched wide

Cosmetic. For a 4:3 picture, remove the `;` in front of:

```ini
vga_scaling = aspect
```

`vga_scaling = integer` gives the sharpest text, with borders.

### On a laptop with two graphics chips, or a desktop with a card

ReBIOS uses the display the firmware is showing its own screens on. Connect
the monitor to the output where you see the firmware's setup screen.

## DOS does not start

### SeaBIOS says "No bootable device", or tries the wrong drive

Press **Esc** when SeaBIOS shows its prompt, and pick the stick from the
list.

If the stick is not in the list, SeaBIOS could not see it. Try a different
USB port (a USB 2.0 port if the machine has one).

### It boots the PC's internal drive instead of the stick

Check that `rebios.ini` on the stick still has `boot_drive = self` and that
the line does not start with `;`. Running `install --reset-config` restores
it.

### "Invalid system disk", "Missing operating system", or DOS stops part-way

The stick's own DOS files are damaged. ReBIOS has done its part. Re-create
the stick with SpinRite's Windows program, then run `install` again.

## SpinRite does not see a drive

### An internal SATA or NVMe drive is missing

The most common cause is the storage mode. Firmware set to *RAID*, *Intel
RST*, or *VMD* hides drives from DOS. Switch to *AHCI* or switch VMD off,
and read the warning about Windows first:
[firmware-setup.md](firmware-setup.md#storage-mode-raid-rst-and-vmd).

### A USB drive is missing

Plug it in before starting the PC, directly into the machine. Drives
connected after SeaBIOS has started are not found.

### A drive is listed with the wrong size, or behaves oddly

Do not run a level that writes. Quit SpinRite. This is exactly the kind of
result this project needs to hear about:
[open an issue](https://github.com/kyleken/spinrite-uefi/issues) with the
machine, the drive, and what SpinRite showed.

### SpinRite reports errors on a drive you believe is healthy

Do not conclude that the drive is bad, and do not let SpinRite try to
"repair" it. SpinRite is running in an arrangement its author has not tested
it in. Check the drive another way first: its SMART data from within Windows
or Linux, or SpinRite on a real BIOS or CSM machine.

## The keyboard does not work

- Plug the keyboard directly into the PC, not into a hub, dock, or monitor.
- Wireless keyboards with their own USB receiver usually work; Bluetooth
  keyboards do not, before an operating system with a Bluetooth driver has
  started.
- Do not set `legacy_usb = false` in `rebios.ini`. DOS has no USB drivers and
  depends on it.
- A laptop's built-in keyboard may be a kind that only the maker's own
  firmware and Windows know how to drive. Use an external USB keyboard.

## Afterwards: Windows problems

### Windows asks for a BitLocker recovery key

Expected after Secure Boot has been switched off or back on. Type the key in
(<https://account.microsoft.com/devices/recoverykey>). To avoid it next
time, suspend BitLocker first:
[firmware-setup.md](firmware-setup.md#bitlocker-do-this-first).

### Windows stops with "Inaccessible boot device"

The storage mode is not what it was when Windows was installed. Put it back
(RAID / RST / VMD, whichever it was) in firmware setup.

### Something complains that Secure Boot is off

Switch it back on in firmware setup. Some games and work-management tools
check for it.

## Getting a ReBIOS log

Edit `EFI\BOOT\rebios.ini` on the stick.

**To see more on screen:** remove the `;` in front of

```ini
verbose = true
```

ReBIOS then shows its messages as it starts, including the drives it found.
Take a photo of the screen.

**To save a log to the stick:** also remove the `;` in front of

```ini
save_log = ram
```

ReBIOS keeps its log in memory and, **at the next start from the stick**,
writes the previous run's log to `EFI\BOOT\rebios-last.log`. So:

1. Boot the stick and reproduce the problem.
2. Restart the PC **without powering it off**: use the reset button, or
   Ctrl-Alt-Del. Powering off loses the log.
3. Boot the stick again. ReBIOS writes `rebios-last.log`.
4. Read the file on another computer.

On machines whose firmware clears memory at every start, `save_log = efi`
stores the log in firmware variables instead.

## Where to report what

| Problem | Where |
|---|---|
| `spinrite_uefi.py` misbehaves, or the documentation is wrong | [This repository's issues](https://github.com/kyleken/spinrite-uefi/issues) |
| You booted SpinRite this way, successfully or not | [This repository's issues](https://github.com/kyleken/spinrite-uefi/issues). Reports of what works are as useful as reports of what does not. |
| ReBIOS will not start, crashes, or shows a bad screen | [ReBIOS's issues](https://github.com/ReBIOS-Project/ReBIOS/issues), with a log, your machine's model, and the ReBIOS version. Read their README first. |
| SpinRite itself, on a BIOS or CSM machine | [GRC's forums](https://forums.grc.com/) |

Please do not take problems with this arrangement to GRC's support. It is
not their product, and they have their own UEFI solution on the way.
