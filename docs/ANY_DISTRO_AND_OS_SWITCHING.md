# Other Linux Distributions and OS Switching

The tested hardware is the Acer Googlebook 14 (Moonstone). The toolkit has Fedora-oriented assumptions: dracut, systemd, the target kernel's development headers, an ext4 `/boot` on partition 11, and Linux root on partition 32. Other distributions need their own installation and boot validation; a kernel that can be packed is not proof that the entire distribution works.

## Packing an Installed Kernel

Use [`googlebook-pack-slotb`](../bin/googlebook-pack-slotb) from inside the installed system, with its `/boot` mounted. Follow the [chroot procedure](../README.md#step-3-partition--pack-slot-b) instead of running against the live installer's root. The packer finds `boot_b`, `init_boot_b`, and `vendor_boot_b` by partition label on the selected disk. The current Moonstone map is p14, p19, and p21 respectively; inspect the disk before writing.

Install the repository under `/usr/local/share/googlebook-dualboot` and link its packer into `/usr/local/bin` as shown in the README. This preserves access to the module sources and menu installer. The packer installs `/etc/kernel/install.d/95-googlebook-slotb.install`; distributions that do not call `kernel-install` need their own tested integration. Do not copy the old `fedomakase-googlebook-slotb` examples: that executable is not part of this branch.

## Boot Menu Limits

The scanner understands BootLoaderSpec entries and selected `/boot/vmlinuz-*` layouts. It also detects several common live USB layouts. This is not a universal GRUB, UKI, NixOS, or distro configuration parser. Display handoff and `kexec` behavior need validation for each target kernel. The fallback command line assumes a Btrfs `root` subvolume; distributions with another layout should supply correct BootLoaderSpec entries.

## Switching Slots

```bash
sudo googlebook-switch-slot status
sudo googlebook-switch-slot android --reboot
sudo googlebook-switch-slot android-once --reboot
sudo googlebook-switch-slot linux --reboot
```

On Moonstone build `CL3B.260622.286.R2`, firmware spends the last try on A and sets its priority to zero. When Android marks A successful it raises zero to 15, ahead of Fedora B at 14. The graphical menu and the plain `android-once` slot command can therefore leave A selected.

### Return to Fedora with Android Restart

On an already-unlocked Moonstone running this build, the optional return image checks the menu enrollment on the internal `/boot` and the exact GPT state left by the graphical chooser. When both match, it sets A to priority 1 before handing control to Google’s original init. Android marks A successful at 1. An ordinary **Restart** then selects Fedora B at 14. On Moonstone with Fedora 7.3.5, the firmware log recorded B → A → B after a graphical selection. A separate trip using the Fedora CLI request returned to B with the USB NIC unplugged.

Run these commands from the repository on Fedora. Preparation requires Python 3.11+, LZ4, a static x86-64 BusyBox, ChromiumOS `cgpt`, and Fedora’s glibc and libuuid. The tool checks for firmware `Google_Moonstone.16650.163.0`, the stock .286.R2 A images, the running kernel in B, ext4 `/boot` on p11, and successful slots at A=1 and B=14 with zero tries.

```sh
sudo ./android-once/googlebook-android-once prepare
```

Copy `/var/lib/googlebook-android-once/kit/stock.img` to your recovery computer before installing. It is the complete original `init_boot_a`. Each kit is specific to the NVMe, partition tables and boot images captured on that machine.

```sh
# Once per installation. Writes and verifies init_boot_a, then enrolls the menu.
sudo ./android-once/googlebook-android-once install

# To request a trip directly from a running Fedora system:
sudo ./android-once/googlebook-android-once arm && sudo systemctl reboot
```

For a menu trip, reboot Fedora and choose **Googlebook OS**. The chooser arms one try by writing matching flags to `boot_a` and `vbmeta_a`, with B successful at priority 14. The return image recognizes that state on an enrolled installation. Unlock Googlebook OS and select **Restart** to return to Fedora. Each new menu selection arms a fresh trip. Install and arm require an idle Android update state and matching slot images.

To restore the original ramdisk from Fedora, run `sudo ./android-once/googlebook-android-once restore`. Do this before replacing the Fedora boot images or taking an Android update. OTA behavior remains unverified. If Android is stuck on A, the off-device copy of `stock.img` can restore `init_boot_a` through [wired bootloader Fastboot](USB_DEBUGGING_AND_TCP_FASTBOOT.md). Verify B still contains Fedora before selecting it.

## Android Updates

An Android A/B OTA update writes the updated Android system into Slot B, replacing Linux. Use [`googlebook-restore-slotb`](../bin/googlebook-restore-slotb) (or the [Android restore app](../android-restore-app/README.md)) to stage Linux into Slot A when an unpromoted Android OTA is present in Slot B; on the next Linux boot, [`googlebook-sysroot-sync`](../bin/googlebook-sysroot-sync) promotes the verified Android OTA from Slot B to Slot A (`super` `LpMetadata` + `*_a` partitions) and restores Linux to Slot B. See [Restoring Linux After an Android System Update (OTA)](../README.md#restoring-linux-after-an-android-system-update-ota).
