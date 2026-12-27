# SG1 First Boot RC4 for Raspberry Pi 3, 4, and 5

RC4 installs base SG1 4.0.0a24 on an already running Raspberry Pi OS system. The Lite and Desktop variants support the same migration modes. Use Raspberry Pi Imager to prepare Wi-Fi or Ethernet, the `pi` user, and SSH. Run the installer from a directory outside `/home/pi/sg1_v4`. For the computer-side wizard, see the [Desktop installation guide](DESKTOP-INSTALL.md).

| Mode | When to use it | What it does |
|---|---|---|
| `--migrate DIRECTORY` | A new card with fresh Raspberry Pi OS | Installs SG1 and transfers gate data from an RC4 bundle. |
| `--restore DIRECTORY` | Recovery after a failure or installation on a replacement card | Installs fresh SG1, preserves dated copies of any previous application and Python environment directories, and restores backup data. It also accepts older RC3 backups. |
| `--repair DIRECTORY` | SG1 v4 is already installed, but the local address, mapping, or Subspace settings are missing or wrong | Restores the local address, chevron mapping, and Subspace from RC4. It saves previous files under `/var/backups/sg1-repair-…` before writing. |

## 1. Export from the old card

Moving Subspace requires `wg` from `wireguard-tools` for export and verification. Wait for the old gate to be idle, then stop SG1 and any running Spoken Messages, VPN Sender, and `stargate_white` services. For v3, also stop any SG1 process launched from the console. Run the command for the installed version.

```sh
sudo python3 install/gate_transfer.py export-v3 /var/backups/sg1-migration
sudo python3 install/gate_transfer.py export-v4 /var/backups/sg1-migration
```

If Linux mounts the old card as a secondary drive, pass the mounted **root partition** with `--source-root /mnt/old-card`. You can also use a directory containing the same file tree. For v3, RC4 reads `/home/sg1/sg1/stargate_address.py` and `chevrons.py`. For v4, it reads `/home/pi/sg1_v4` and known add-on databases under `/var/lib`. For a v4 system installed outside First Boot, a missing saved profile defaults to `original`. For an external servo installation, pass `--profile servo_motorhat` or `--profile servo_tmc2209` explicitly.

If the source uses Subspace, the export contains its private key. The export requires a `0700` directory and `0600` files. Transfer it through a private encrypted channel and preserve root ownership and permissions on the destination, for example by sending a tar archive over SSH. Keep it out of repositories and publicly readable shares. The installer ZIP contains no gate identity.

If an older `subspace.conf` omits the assigned address, add `--subspace-ip YOUR_ASSIGNED_ADDRESS` when exporting. RC4 validates the key pair with `wg pubkey`, normalizes the configuration, and preserves the assigned Subspace address. Configurations with `PreUp`, `PostUp`, `PreDown`, or `PostDown` commands require manual review and migration. A local-only gate can export a bundle without WireGuard data.

## 2. Migrate, restore, or repair

These examples use the 3 × Motor HAT profile. Choose the operation and hardware profile for your gate.

```sh
sudo bash install.sh --migrate /var/backups/sg1-migration --keep-hostname --hardware-profile original
sudo bash install_desktop.sh --restore /var/backups/sg1-migration --keep-hostname --hardware-profile original
sudo bash install.sh --repair /var/backups/sg1-migration --hardware-profile original
```

For restoration on an existing system, stop the SG1 services listed above. If the backup includes Subspace, stop the existing Subspace interface too. If your current connection uses Subspace, switch to a local connection first. For an older tunnel started manually, you may need `wg-quick down subspace`.

RC4 restores `/etc/wireguard/subspace.conf`, `privatekey`, and `publickey` and enables `wg-quick@subspace.service` for the next boot. Migration and restore from an RC4 bundle leave the gate stopped during installation. **Power off the source gate before starting the destination with the same identity.** After starting it, check the gate name, local address, public key, Subspace IP and ONLINE status, and physical chevron operation.

## What RC4 carries over

On the 3 × Motor HAT profile, RC4 restores the white BCM24 calibration LED when the backed-up driver contains a supported `get_calibration_led()` method. Use a backup from current RC4 or a 0.2.28 backup containing `hardware/original-chevron-driver.txt`. The LED is active high and starts off on first use. RC4 reports conflicts if BCM24 is already assigned or White-LED-Watcher is running or enabled at boot. Other local code changes remain in the private backup for review. A backup with no calibration LED information leaves the LED unconfigured.

### Restore the white calibration LED after a clean installation

1. Use a Desktop release with calibration LED recovery, such as 0.2.31. On a fresh Raspberry Pi OS system, choose **Restore**, select the RC4 backup, and choose **3 × Motor HAT**. If SG1 is already running on the new card and you only need to recover the identity and mapping, use **Repair**.
2. If BackupUSB only contains an `sg1_v4` directory, reproduce that tree on a Linux computer under `/mnt/recovery/home/pi/sg1_v4`. If you also have Subspace files, place copies in `/mnt/recovery/etc/wireguard`. Export with `sudo python3 install/gate_transfer.py export-v4 /var/backups/sg1-migration --source-root /mnt/recovery --profile original`. In Desktop, select the backup directory on the Pi or a tar archive of that directory. The application folder alone does not contain Subspace identity.
3. Look for `Verified calibration LED: BCM24 (active high, initially off).` and the chevron map in the operation report. White-LED-Watcher is a separate add-on. Confirm which integration should control BCM24 before enabling it.

An older RC3 backup without a mapping requires another source, such as an export from the old card with current RC4.

- **SG1 v3 with 3 × Motor HAT.** RC4 reads known Python declarations without executing the files. It maps motor outputs for chevrons 1–7 to the v4 channels. Chevrons 8 and 9 keep their LEDs and simulated drives, matching the v3 incoming-connection behavior. RC4 preserves physical LED pins and keeps unused channels simulated. Custom `fan_gates` entries are transferred to the v4 address book. An optional old `sg1.log` remains in the bundle as an archive.
- **SG1 v4 with 3 × Motor HAT.** RC4 preserves channel numbering and recognized custom GPIO assignments in the original driver, including physical LEDs on channels 8 and 9. It also supports recognized Motor HAT output assignments. RC4 updates the corresponding LED and motor entries in the driver. Unusual drivers, such as ones that compute GPIO mappings dynamically, require manual transfer.
- **SG1 v4 with servos.** RC4 preserves PCA9685 channels and GPIO LED assignments in supported driver layouts. In TMC2209 migration or restore, it preserves known driver settings and rejects GPIO conflicts between LEDs and the stepper driver.
- **Base restore.** For v4, RC4 preserves the local address, supported SG1 configuration, calibration, and history available in SG1 files. Install and restore add-ons, their settings, and their backed-up databases separately. Configure Wi-Fi, SSH keys, Cloudflare, and other VPNs separately in Raspberry Pi OS. Older RC3 backups can only restore their own contents. Use an RC4 export to transfer Subspace.
- **Repair.** RC4 preserves existing add-on code and data, other address book entries, and settings outside the repair scope. It can rebuild a damaged address or mapping file from the v4 template and the saved data. If RC4 cannot safely interpret the current driver, use a fresh base restore that preserves a backup of the previous installation.

Reference guide for [upgrading SG1 v3.x to v4](https://github.com/jonnerd154/StargateProject-software/blob/master/UPGRADING_FROM_V3.X.md).
