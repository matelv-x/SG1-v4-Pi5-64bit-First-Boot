**RC4** Read RC4.md first for migration, restore and repair.

# SG1 v4 First Boot for Raspberry Pi 3, 4 and 5

## Before starting

Use Raspberry Pi OS with NetworkManager and a user named pi. Start from a separate source directory outside /home/pi/sg1_v4. This installer runs after Linux starts. It does not flash a card or edit firmware overlays. Configure the country, network and SSH key in Raspberry Pi Imager before a headless boot. Keep local console or Ethernet access available until you have confirmed a second SSH login.

The installer reads the device tree model and the Debian userland architecture. The test matrix covers simulated Pi 3 and 4 with armhf or arm64, and Pi 5 with arm64. Pi 3/4 use the Pi 3/4 requirements with rpi_ws281x. Pi 5 retains its original dependency lists. Real boards, radio operation, physical I2C devices and package installation still need validation.

All three profiles are available on every supported board. Interactive installation displays all three choices and suggests a profile when the I2C scan is conclusive. Choose 1, 2 or 3 to confirm. To skip the menu, pass an explicit profile or use `--hardware-profile auto`. Without a terminal, the default is automatic detection. An ambiguous scan in automatic mode stops the installer.

| I2C devices on bus 1 | Profile |
|---|---|
| 0x60, 0x61 and 0x62 | original |
| 0x40 and 0x60 | servo_motorhat |
| 0x40 alone | Select servo_tmc2209 manually only after checking the driver |

An I2C address alone cannot establish the presence of a STEP/DIR driver. An ambiguous reading requires a selection at the terminal or an explicit hardware profile. Missing required addresses stop installation. If I2C was disabled, enable it in raspi-config, reboot and retry. Check wiring and mechanical calibration before starting a motor.

## Fresh installation

Run one command from the unpacked source directory. The desktop example leaves the service stopped for inspection.

```sh
sudo bash install.sh --keep-hostname
sudo bash install_desktop.sh --keep-hostname --no-start
```

For a confirmed TMC2209 build add `--hardware-profile servo_tmc2209`. For an existing installation, see the recovery section first. The terminal installer enables the service for boot. The desktop installer starts it immediately unless you use `--no-start`.

## Network and remote access

Keep the existing network by declining the Wi-Fi prompt. To join a WPA personal or open network, run locally with `--configure-wifi`. Enter a blank password only for an open network. Use `--wifi-country US` only where applicable. Prefer the prompt over password arguments that appear in shell history. With no terminal, the installer needs a supplied SSID if configuration was requested.

The installer unblocks radio software switches when configuring Wi-Fi, checks wlan0, the selected profile, SSID and IPv4 address, and enables reconnection. Existing profiles are retained. A failed new association removes the new profile and attempts to reconnect the previous one. A default IPv4 route and DNS lookup are required. A configured Ethernet route can satisfy the route check. A disabled firmware overlay or missing driver can prevent wlan0 from appearing. Check the active boot configuration for dtoverlay=disable-wifi and correct it locally before rebooting. No boot file is edited automatically.

The default SSH check requires openssh-server, an enabled and active ssh.service, valid sshd configuration and an SSH banner on local port 22. Use `--no-ssh` to leave SSH alone on intentionally customized systems. The installer preserves account passwords and sudo policy. A banner does not prove a particular key works. Verify from a second terminal.

## Save and restore one gate

Wait for idle. Stop the gate and any installed message writers and white LED watcher. From this source folder create a new private directory using the backup command below. Its parent must exist.

```sh
sudo python3 install/gate_data.py backup /var/backups/sg1-transfer
sudo python3 install/gate_data.py verify /var/backups/sg1-transfer
```

Copy the entire private directory securely to storage outside the source card. Keep the original backup. It is unencrypted and may contain private messages and pairing data. Use only a trusted copy from your own gate. Checksums detect accidental changes and do not authenticate the source.

On the destination, verify again. Use one of the following commands, depending on whether you need the complete installer or only data restoration.

```sh
sudo bash install.sh --restore /var/backups/sg1-transfer --keep-hostname
sudo python3 install/gate_data.py restore-base /var/backups/sg1-transfer
```

The standalone restore requires an installed, stopped application. Back up its current state before overwriting data. The full installer requires --restore for an existing gate, saves an additional dated snapshot under /var/backups, and moves the existing application and virtual environment aside. The hardware selection made during installation takes precedence over transferred driver settings. Standalone restoration should use the same hardware profile. Never operate two gates using the same identity at once.

The transfer includes the SG1 settings, local gate address, address book, call history and log, selected board and add-on preferences, local pairing file, inbox and both known sent databases when present. Photos and read receipts stored in these databases travel with them. Files absent from the source are omitted. The backup requires a populated local address. Stop if an expected database is missing from manifest.json. SQLite backups are checked before installation. The data restore stages changes and rolls back replacements on a write exception. This does not guarantee recovery from power loss or roll back operating system changes.

Install compatible add-ons separately before testing their data. Network profiles, SSH and Subspace/WireGuard keys, API secrets outside these files, system services, voice models and sound files require separate migration. This tool does not read raw card images or encrypted archives.

After verifying the restored address and calibration, start the gate when safe and check its status.

```sh
sudo systemctl start stargate.service
systemctl status stargate.service --no-pager
```

Run `python3 -B tests/test_pi345.py` for local tests with synthetic data.
