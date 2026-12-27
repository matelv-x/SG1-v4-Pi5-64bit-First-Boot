# SG1 First Boot Desktop 0.2.31 installation guide

First Boot Desktop runs on your computer and installs SG1 over SSH on a Raspberry Pi that is already running Raspberry Pi OS.

## 1. Open the installer from the files you received

Use the ZIP for your computer from the supplied files. You only need to open one desktop package. The desktop installer already includes the Pi-side RC4 payload.

| Your computer | Package suffix |
|---|---|
| Windows 10/11 on Intel or AMD | `Windows-x64.zip` |
| Windows on Arm, including Snapdragon PCs | `Windows-arm64.zip` |
| macOS 12 or later on Apple Silicon or Intel | `macOS-universal.zip` |

On Windows, check your **System type** in **Settings → System → About**. Use **Extract All** and run **SG1 First Boot Desktop.exe** from the extracted folder. The test executable has no publisher signature. If WebView2 is missing, install the Evergreen Runtime for your architecture. [Microsoft Edge WebView2 Runtime](https://developer.microsoft.com/en-us/microsoft-edge/webview2/#download-section)

On macOS, extract the ZIP, move **SG1 First Boot Desktop.app** to **Applications**, and open it. This build is signed ad hoc and has not been notarized by Apple. Allow local network access if macOS asks. The installer uses it to discover the Pi and connect over SSH.

On the first screen, select **English** under **Installer language**. The same packages also support Polish, French, German, and Czech. The initial selection follows the host language when it is supported and otherwise defaults to English.

## 2. Prepare the Raspberry Pi

1. Use Raspberry Pi Imager to write Raspberry Pi OS Lite or Desktop to a card. Pi 3 and Pi 4 support 32-bit and 64-bit Raspberry Pi OS. Pi 5 requires 64-bit.
2. Enable SSH and create a `pi` account with sudo access. Configure Wi-Fi or plug in Ethernet. Put your computer and the Pi on the same local network and make sure the Pi can reach its package repositories.
3. Boot the Pi. When working on an existing gate, keep a backup off its card or use a spare card for testing.

## 3. Run the wizard

| Mode | When to use it |
|---|---|
| **New installation** | Install base SG1 on a prepared Raspberry Pi OS system. |
| **Migrate** | Move the identity of an SG1 v3 or v4 gate to a new card. |
| **Restore** | Install base SG1 and restore data from a backup. An RC4 backup can restore supported hardware mappings and Subspace when included. |
| **Repair** | Recover supported hardware mappings and identity on an existing SG1 v4 installation from an RC4 backup. |
| **Reinstall** | Make a verified RC4 backup before replacing SG1. Choose **Keep add-ons and data** or **Clean SG1**. |

- Use **Scan local network** or enter the destination address manually. Compare the SSH fingerprint shown by the wizard with the one on the Pi before confirming trust. For an Ed25519 host key, run `ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub` on the Pi.
- Enter the SSH credentials, confirm the hardware profile, and select the correct DHD port if the wizard finds more than one.
- Review the plan before clicking **Confirm and run**. For a reinstall, the review identifies extra LEDs and add-ons and distinguishes confirmed add-ons, discovered services, and entries that need further checking.
- For migration or restore, power off any other gate that uses the same Subspace identity before starting the destination. Keep backup archives private because they can contain the Subspace private key.

## 4. Save a diagnostic log

On **Preparation**, enable diagnostic logging before running the operation. On **Progress**, use **Save diagnostic log** to save the report, including after an error. Review it before sharing because it may contain local addresses or paths.

## Source and checksums

`SG1-FirstBoot-Desktop-0.2.31-Source.zip` is for inspecting or building the source. `SG1-FirstBoot-Pi345-RC4.zip` is for running the installer directly on the Pi. The desktop workflow needs neither separate archive.

Use the supplied `SHA256SUMS` to check file integrity. If you received every listed file, run `shasum -a 256 -c SHA256SUMS` on macOS from that folder. If you only received one ZIP, compute its hash with `shasum -a 256 <file>` on macOS or `Get-FileHash -Algorithm SHA256 <file>` on Windows, then compare it with the corresponding line in `SHA256SUMS`.

For the Pi-side command-line workflow, see `RC4.md` inside the separate Pi RC4 ZIP, if it was included.
