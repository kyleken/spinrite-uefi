# Firmware setup on the target PC

What to change in the PC's firmware ("BIOS setup") before the stick will
boot, where to find each setting, and how to put everything back.

- [BitLocker: do this first](#bitlocker-do-this-first)
- [The three settings](#the-three-settings)
- [Getting into firmware setup](#getting-into-firmware-setup)
- [Where vendors put the settings](#where-vendors-put-the-settings)
- [Booting the stick](#booting-the-stick)
- [Storage mode: RAID, RST, and VMD](#storage-mode-raid-rst-and-vmd)
- [Putting things back](#putting-things-back)
- [Checklist](#checklist)

## BitLocker: do this first

Many Windows 11 PCs encrypt their system drive with BitLocker, or its
automatic form, "device encryption", without the owner having asked for it.
BitLocker ties its key to the state of Secure Boot. Switch Secure Boot off and
Windows will usually refuse to start until you type a 48-digit recovery key.

Your data is not lost when that happens, but you need the key. So before you
change anything:

**Find out whether the drive is encrypted.** In Windows, open
*Settings > Privacy & security > Device encryption* (or search for "Manage
BitLocker"). Or, in an administrator PowerShell:

```powershell
manage-bde -status C:
```

`Protection On` means it is encrypted.

**Then do one of these:**

- **Get the recovery key.** For a PC signed in with a Microsoft account it is
  normally at <https://account.microsoft.com/devices/recoverykey>. For a work
  PC, ask your IT department. Write it down or have it on your phone before
  you go further.
- **Or suspend BitLocker** until you are done. In an administrator
  PowerShell:

  ```powershell
  Suspend-BitLocker -MountPoint "C:" -RebootCount 0
  ```

  `-RebootCount 0` keeps it suspended until you resume it. When SpinRite is
  finished and Secure Boot is back on:

  ```powershell
  Resume-BitLocker -MountPoint "C:"
  ```

Having the recovery key is worth doing even if you suspend.

SpinRite's read and write passes work on an encrypted drive as on any other:
they work on sectors and do not need to understand what is in them.

## The three settings

| Setting | Must be | Why |
|---|---|---|
| **Secure Boot** | Off | Secure Boot only starts software signed with a key the firmware trusts. ReBIOS releases are not signed with one. |
| **Virtualization** (Intel VT-x, AMD SVM) | On | ReBIOS runs the BIOS and DOS under a small hypervisor, which needs the processor's virtualization support. |
| **IOMMU** (Intel VT-d, AMD-Vi) | On | ReBIOS uses the IOMMU so that disk controllers and other devices read and write memory where DOS expects it. Without one ReBIOS says so and returns to the firmware. |

Many PCs ship with virtualization and the IOMMU already on. Secure Boot is
the one you will almost always have to change.

You do **not** need to change x2APIC, "Above 4G decoding", or Resizable BAR;
ReBIOS's documentation says it works with them as they are.

There is nothing to switch on called "CSM" or "Legacy boot". If your firmware
*has* such an option, you do not need this tool: see
[alternatives.md](alternatives.md#switch-on-the-csm-if-the-pc-has-one).

## Getting into firmware setup

**From Windows** (works on every UEFI PC): *Settings > System > Recovery >
Advanced startup > Restart now*, then *Troubleshoot > Advanced options > UEFI
Firmware Settings > Restart*.

**With a key at power-on.** Tap the key repeatedly from the moment you press
the power button. The usual keys:

| Maker | Setup | One-time boot menu |
|---|---|---|
| Dell | F2 | F12 |
| HP | Esc, then F10 | Esc, then F9 |
| Lenovo ThinkPad | Enter, then F1 | F12 |
| Lenovo (other) | F2, or the Novo button | F12 |
| ASUS | Del or F2 | F8 (desktops), Esc (laptops) |
| MSI | Del | F11 |
| Gigabyte | Del | F12 |
| ASRock | Del or F2 | F11 |
| Acer | F2 | F12 |
| Microsoft Surface | Hold Volume Up while pressing power | Hold Volume Down while pressing power |

These vary by model and year. If a key does not work, the "from Windows"
route always does, and the maker's support page for your model will list the
right keys.

If Windows starts too quickly to catch the key, hold Shift while clicking
*Restart* in the Start menu, which leads to the same Advanced startup screen.

## Where vendors put the settings

The names and menus differ from one firmware to the next. This is where to
look and what the settings are commonly called. If your firmware has a search
box, use it.

**Secure Boot**

- Usually under *Boot*, *Security*, or *Authentication*.
- Called *Secure Boot*, *Secure Boot Control*, or *Secure Boot State*.
- Some firmware greys it out until you set a supervisor (administrator)
  password in setup. Set one, change Secure Boot, and remove the password
  again afterwards if you like.
- Some offer "Standard" and "Custom" modes instead of on and off; look for a
  separate enable/disable item on the same page.

**Virtualization**

- Usually under *Advanced > CPU Configuration*, *Advanced > Processor*,
  *Security > Virtualization*, or *Overclocking > CPU Features*.
- Intel: *Intel Virtualization Technology*, *Intel VT-x*, *VMX*.
- AMD: *SVM Mode*, *SVM*, *AMD-V*.

**IOMMU**

- Usually next to the virtualization setting, or under *Advanced > Chipset*,
  *North Bridge*, or *AMD CBS > NBIO Common Options*.
- Intel: *Intel VT-d*, *VT-d*, *Intel VT for Directed I/O*.
- AMD: *IOMMU*, *AMD-Vi*. If the choices are *Auto / Enabled / Disabled*,
  pick **Enabled**: *Auto* is not always on.
- On some machines (ThinkPads, for example) a *Kernel DMA Protection*
  setting controls VT-d.

Save and exit (often F10) when you are done.

## Booting the stick

1. Plug the stick in. A port directly on the PC is better than a hub.
2. Open the one-time boot menu (see the table above).
3. Pick the entry for the stick. It is usually shown with **UEFI:** in front
   of the stick's name. If the stick appears twice, choose the UEFI one.

What you should see, in order:

1. ReBIOS starts. With default settings it shows little; with
   `verbose = true` in `rebios.ini` it lists what it finds.
2. SeaBIOS's messages, such as "Booting from Hard Disk...".
3. FreeDOS starting, then SpinRite, exactly as on a BIOS PC.

If the stick is not in the boot menu at all, or ReBIOS stops with a message,
see [troubleshooting.md](troubleshooting.md).

## Storage mode: RAID, RST, and VMD

Many PCs, laptops especially, ship with the storage controller set to *RAID*,
*Intel RST*, *RST with Optane*, or *VMD* instead of plain *AHCI*. In those
modes the drives sit behind a controller that neither SeaBIOS nor SpinRite
has a driver for, and SpinRite will not list them.

If SpinRite does not show an internal drive, look for *SATA Operation*, *SATA
Mode*, *Storage*, or *VMD Controller* in firmware setup and switch it to
*AHCI* (or switch VMD off).

> [!WARNING]
> A Windows that was installed under RAID, RST, or VMD mode may not start
> under AHCI: it can stop with an "inaccessible boot device" error. That is
> not damage. Switch the setting back to what it was before you start Windows
> again and it boots as before. Note down the original value before you
> change it.

## Putting things back

When SpinRite has finished:

1. Go back into firmware setup.
2. Switch **Secure Boot** back on.
3. Put the **storage mode** back if you changed it.
4. Virtualization and the IOMMU can stay on; Windows uses them too.
5. Start Windows. If it asks for the BitLocker recovery key, type it in.
6. If you suspended BitLocker, resume it (see above).

## Checklist

Before:

- [ ] BitLocker recovery key in hand, or BitLocker suspended
- [ ] Original storage mode noted, if you expect to change it
- [ ] Secure Boot off
- [ ] Virtualization on
- [ ] IOMMU on

After:

- [ ] Secure Boot on
- [ ] Storage mode back as it was
- [ ] Windows starts
- [ ] BitLocker resumed
