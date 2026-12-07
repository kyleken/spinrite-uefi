# Frequently asked questions

### Is this an official GRC product?

No. It is an independent, unofficial tool. Gibson Research Corporation makes
SpinRite and has nothing to do with this repository. Neither does the ReBIOS
project.

### Does this include SpinRite?

No. You need your own licensed copy. The tool works on a boot stick that
your copy of SpinRite has already made, and adds files beside SpinRite's
without reading or changing them.

### Has anyone actually booted SpinRite this way?

Not that this project knows of yet, and that is the most important caveat
about it. The installer is tested; the boot is not. See
[safety.md](safety.md#the-risks). If you try it, please
[report the result](https://github.com/kyleken/spinrite-uefi/issues).

### Should I use this or wait for SpinRite 6.2?

If you can wait, wait. SpinRite 6.2 is GRC's own answer, tested by them
across many machines, and free for existing owners. This tool exists for
people who need to run SpinRite on a UEFI-only machine before 6.2 is out,
and who accept an experimental route.

### My PC has UEFI. Do I need this?

Only if it has no CSM or "Legacy boot" option. Many UEFI PCs still do. Check
firmware setup first: [alternatives.md](alternatives.md#switch-on-the-csm-if-the-pc-has-one).

### Does it change SpinRite or the stick's DOS?

No. It adds an `EFI` folder and one text file. `SPINRITE.EXE`, FreeDOS, the
boot sector, and the partition table are not touched.

### Will the stick still work on my older PCs?

Yes. A BIOS never looks at the `EFI` folder.

### Can I undo it?

`python spinrite_uefi.py remove`, or delete the `EFI` folder and
`UEFIBOOT.TXT` by hand.

### Why does Secure Boot have to be off?

Secure Boot only starts boot software signed with a key the firmware
trusts. ReBIOS releases are not signed with such a key. Switch Secure Boot
back on when you are done.

### Why does it need virtualization and an IOMMU?

ReBIOS runs the BIOS and DOS under a small hypervisor so that it can supply
the legacy PC hardware that modern machines have dropped. The hypervisor
needs the processor's virtualization support, and the IOMMU keeps disk
controllers' memory access correct underneath it.
[how-it-works.md](how-it-works.md#what-rebios-is) explains.

### Is SpinRite running in an emulator, then?

Not in the sense of a virtual machine with virtual disks. SpinRite runs on
the real processor and talks to the real disk controllers. ReBIOS emulates
only the legacy parts a modern PC lacks: the old interrupt controller,
timer, keyboard controller, and, where needed, the VGA.

### Is SpinRite slower this way?

Unknown; nobody has measured it. In principle, access to SATA drives through
SpinRite's own driver should be close to native, because the controller is
passed through. NVMe and USB drives go through the BIOS, as they do for
SpinRite 6.1 on any machine, which GRC describes as several times slower
than native drivers would be.

### Does it work with NVMe drives?

SpinRite 6.1 reaches NVMe drives through the BIOS, and the BIOS here
(SeaBIOS) has an NVMe driver, so they should appear. If one does not, the
usual cause is the firmware's storage mode:
[firmware-setup.md](firmware-setup.md#storage-mode-raid-rst-and-vmd).

### Does it work on a Mac?

To *prepare* a stick, yes: the tool runs on macOS. To *run* SpinRite on a
Mac, no promise at all. Apple Silicon Macs cannot run it; ReBIOS is for
64-bit x86 only. Intel Macs have unusual firmware, and nothing here has been
tried on one.

### Does it work on 32-bit UEFI or on ARM PCs?

No. ReBIOS exists only for 64-bit x86 UEFI. Some older Atom tablets have
32-bit UEFI and are out of reach, as are ARM-based Windows PCs.

### Can I put this on a Ventoy stick, or a multi-boot stick?

No. The ReBIOS project explicitly does not support Ventoy. The tool also
refuses a stick that already has another system's boot files in its `EFI`
folder. Use a stick that holds only SpinRite.

### The tool says my stick is not FAT. SpinRite made it. What now?

Tell the tool the drive explicitly, and check that the drive you named
really is the stick. If the file system could not be determined, the tool
warns and carries on. If it is reported as something else, such as exFAT,
re-create the stick with SpinRite's Windows program.

### Why does the tool download ReBIOS? Why is it not included?

ReBIOS changes every few days, often to fix a problem on particular
hardware. Downloading at install time gets you the current one. It also
keeps this repository out of the business of redistributing someone else's
GPL-licensed binary. Use `--efi` to install a file you obtained yourself.

### How do I update ReBIOS on a stick I already prepared?

Run `install` again. Your edited settings are kept.

### Is the download verified?

Its format is checked, and its transport is HTTPS from GitHub. There is no
signature to check, because the ReBIOS project does not publish one. The
tool prints the SHA-256 so that you can compare it yourself. Full details:
[safety.md](safety.md#what-is-verified-about-the-download).

### Does the tool need administrator rights?

No. It writes ordinary files to a mounted drive.

### Does the tool collect or send anything?

No. Its only network use is downloading ReBIOS from GitHub.

### Can I use it for other DOS boot sticks?

Yes, with `--force`: MS-DOS or FreeDOS sticks, GRC's BootAble, firmware
update disks, and the like. The tool was written for SpinRite and its
messages say so, but nothing in what it installs is specific to SpinRite.

### What licence is this under?

0BSD: do anything you like with it, no warranty. ReBIOS, which it downloads,
is GPL-2.0.

### Who do I ask for help?

See [troubleshooting.md](troubleshooting.md#where-to-report-what). Please do
not ask GRC's support about this arrangement.
