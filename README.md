For the desktop installer, see the [English installation guide](DESKTOP-INSTALL.md). For command-line migration, restore and repair, see the [RC4 guide](RC4.md).

# SG1 v4 First Boot for Raspberry Pi 3, 4 and 5

This candidate supports Raspberry Pi 3/4 with armhf and arm64 userlands and Raspberry Pi 5 with arm64. It detects the board, checks I2C hardware, verifies SSH and network availability, and can transfer gate settings and history. It runs on an already booted Raspberry Pi OS system.

| Raspberry Pi | 3 x Motor HAT | 1 x Motor HAT + servos | TMC2209 + servos |
|---|---|---|---|
| Pi 3 | 1 | 2 | 3 |
| Pi 4 | 1 | 2 | 3 |
| Pi 5 | 1 | 2 | 3 |

Read the [installation and recovery guide](FIRST_BOOT_INSTALL.md) before starting. Use a spare card for physical tests. The integration checks used a Linux ARM64 guest with simulated Pi peripherals, package installation and radio.

## Audio files / soundfx

The `soundfx/` folder in this repository contains only dummy/placeholder folders. This keeps the installer working and preserves the expected directory layout, but the original audio files are **not included**.

After installation, or before running the installer if you are preparing a local copy, copy the original audio files supplied by Kristian when the official/original sound package was purchased into:

```text
/home/pi/sg1_v4/soundfx
```

The software can install and run with empty audio folders, but audio playback will only work after those original files are copied into the matching `soundfx` folder and subfolders.

## Physical calibration required

The first-boot installer only installs the software and selects the hardware backend. It does **not** calibrate the glyph-ring stepper motor or the servo chevrons to your physical gate. Every printed/mechanical gate is a little different, so check the selected hardware profile after install.

Calibration requirements by hardware profile:

- **Profile 1: Original 3 x Motor HAT** - original hardware. No extra Pi 5 servo/TMC calibration is normally required; use the original mechanical setup and original calibration workflow.
- **Profile 2: Servo chevrons + 1 x Motor HAT stepper** - calibrate the servo chevrons. The glyph-ring stepper remains on the original Motor HAT path, so the original ring calibration/settings normally apply.
- **Profile 3: Servo chevrons + TMC2209 stepper** - calibrate both the servo chevrons and the glyph-ring stepper/TMC2209 settings.

## Software update safety by hardware profile

The original SG1 software updater can replace application files from Git. This
is appropriate for the unmodified original hardware profile, but it can
overwrite Pi 5 hardware-specific changes used by the servo profiles.

- **Profile 1: Original 3 x Motor HAT** - software updates remain enabled and
  visible in the web Configuration page. The installer also configures the Git
  safe-directory entry required by the root-run `stargate.service`.
- **Profile 2: Servo chevrons + 1 x Motor HAT stepper** - software updates are
  automatically set to `False` and hidden in the web Configuration page.
- **Profile 3: Servo chevrons + TMC2209 stepper** - software updates are
  automatically set to `False` and hidden in the web Configuration page.

For profiles 2 and 3, apply future Pi 5 updates through tested installer
packages instead of enabling the original Git updater.

Before calibration, make a quick backup:

```bash
sudo systemctl stop stargate.service
cp /home/pi/sg1_v4/config/milkyway-config.json /home/pi/milkyway-config.before-calibration.json
cp /home/pi/sg1_v4/config/milkyway-ring_position.json /home/pi/milkyway-ring_position.before-calibration.json
sudo systemctl start stargate.service
```

### Use the web Config page first

Open the web UI:

```text
http://YOUR_PI_ADDRESS/config.htm or http://stargate.local/config.htm
```

The relevant groups are:

- `Chevron Motor` - chevron movement timing/speed and chevron motor enable.
- `Stepper` - glyph-ring stepper enable, driver selection, one-revolution step count, speed, acceleration and TMC2209 GPIO timing/pins.

After changing values, use the page's submit/save button. The page shows a confirmation dialog before applying changes. Restart `stargate.service` after motor/stepper changes if the page does not do it for you:

```bash
sudo systemctl restart stargate.service
```

### Glyph ring / stepper calibration

For **Profile 1** and normally **Profile 2**, keep the original Motor HAT stepper setup unless your physical ring is landing in the wrong place.

For **Profile 3: Servo chevrons + TMC2209 stepper**, check these `Stepper` fields in `config.htm`:

- `Stepper Use Motor Hat` / `stepper_use_motor_hat` should be **off/false** for TMC2209.
- `stepper_driver` should show `tmc2209` internally.
- `stepper_one_revolution_steps` must match one full mechanical revolution of your ring. Default is `1250`, but your gear ratio and microstepping may differ.
- `stepper_speed_normal` and `stepper_speed_slow` control movement speed. Larger values are slower.
- `stepper_acceleration_steps` controls ramp-up/ramp-down.
- `tmc2209_step_pin`, `tmc2209_dir_pin`, `tmc2209_enable_pin`, `tmc2209_enable_active_low`, `tmc2209_step_pulse_seconds`, and `tmc2209_direction_setup_seconds` must match your wiring/driver.

The ring position itself is stored in:

```text
/home/pi/sg1_v4/config/milkyway-ring_position.json
```

To set the current physical ring position as zero:

1. Move the ring so the Earth/home symbol is exactly at top dead center.
2. Open:

```text
http://YOUR_PI_ADDRESS/debug.htm or http://stargate.local/debug.htm
```

3. Click:

```text
Set Position=0 (Earth at top)
```

You can also send the same command from the Pi:

```bash
curl -X POST -H 'Content-Type: application/json' -d '{}' http://127.0.0.1:8080/do/set_glyph_ring_zero
```

If the ring is consistently offset, set zero again. If the error grows as the ring moves around the circle, adjust `stepper_one_revolution_steps` in `config.htm`, save, restart, then test again.

A safe stepper calibration loop is:

1. Set Earth/home at top dead center.
2. Click `Set Position=0 (Earth at top)`.
3. Dial/test several symbols from the web UI.
4. If all symbols are shifted by the same amount, reset zero.
5. If the shift changes around the ring, tune `stepper_one_revolution_steps`.
6. If the ring stutters or skips, slow it down by increasing `stepper_speed_normal` / `stepper_speed_slow` and reduce acceleration stress by increasing or tuning `stepper_acceleration_steps`.

### Servo chevron calibration

Servo calibration applies to **Profile 2** and **Profile 3**.

The PCA9685 profile maps chevrons 1-7 to servo channels 0-6:

```text
Chevron 1 -> PCA9685 channel 0
Chevron 2 -> PCA9685 channel 1
Chevron 3 -> PCA9685 channel 2
Chevron 4 -> PCA9685 channel 3
Chevron 5 -> PCA9685 channel 4
Chevron 6 -> PCA9685 channel 5
Chevron 7 -> PCA9685 channel 6
```

In `config.htm`, start with the `Chevron Motor` group:

- `chevron_down_time` controls how long the chevron moves/unlocks.
- `chevron_up_time` controls how long the chevron moves/locks.
- `chevron_down_wait_time` controls how long it waits while unlocked.
- `chevron_motors_enable` must be enabled for physical servo movement.

Use the Debug page to test individual chevrons:

```text
http://YOUR_PI_ADDRESS/debug.htm or http://stargate.local/debug.htm
```

Click `Chevron 1` through `Chevron 7`. Each chevron should move cleanly down/up without hitting the printed body, stalling, buzzing hard, or pulling the linkage past its stop.

If your current first-boot build exposes servo angle fields in `config.htm`, adjust each chevron's open/closed angles there and save. Use small changes and test one chevron at a time.

If your build does **not** expose servo angle fields yet, the default software angles are in the selected backend file:

- Profile 2: `/home/pi/sg1_v4/classes/StargateMilkyWay/electronics_pca9685_servo.py`
- Profile 3: `/home/pi/sg1_v4/classes/StargateMilkyWay/electronics_pca9685_servo_tmc2209.py`

The defaults are only placeholders:

```text
open_angle = 0
closed_angle = 90
```

To find safe angles manually, stop the service and test one PCA9685 channel at a time:

```bash
sudo systemctl stop stargate.service
cat >/home/pi/servo_angle_test.py <<'PY'
import sys
from adafruit_servokit import ServoKit

channel = int(sys.argv[1])
angle = float(sys.argv[2])

kit = ServoKit(channels=16, address=0x40)
kit.servo[channel].set_pulse_width_range(500, 2500)
kit.servo[channel].angle = angle
print(f"PCA9685 channel {channel} -> {angle} degrees")
PY
```

Examples:

```bash
python3 /home/pi/servo_angle_test.py 0 45
python3 /home/pi/servo_angle_test.py 0 60
python3 /home/pi/servo_angle_test.py 0 90
```

Repeat for channels `0` through `6`. Write down each chevron's safe open and closed angles. Then edit the selected backend file and change the adapter lines, for example:

```python
1: ServoChevronAdapter(self.servo_kit.servo[0], open_angle=35, closed_angle=82),
2: ServoChevronAdapter(self.servo_kit.servo[1], open_angle=40, closed_angle=88),
```

Restart and test again:

```bash
sudo systemctl start stargate.service
```

If a servo moves the wrong way, swap its `open_angle` and `closed_angle` values for that channel. Do not leave a servo buzzing against a mechanical stop; reduce the travel angle immediately.



## Attribution and originality

Original base project: StargateProject SG1 software from the BuildAStargate/Jordan/Kristian/Jonnerd project lineage.

Reference branch used while preparing this Pi 5 first-boot fork: https://github.com/xinux87/StargateProject-software/tree/sg1_without_internet

How much is copied or changed: this is a large fork-style full application package. It includes substantial original SG1 v4 project code plus Pi 5 / 64-bit install changes, hardware-profile selection, PCA9685 servo support and TMC2209 STEP/DIR support.

## First Boot Desktop 0.2.31 and RC4

If you already have the First Boot 0.2.31 files, extract the desktop ZIP for your computer and open the installer. The desktop package includes the Pi-side RC4 payload. The standalone Pi ZIP and the source ZIP are for separate workflows.

[English desktop installation guide](DESKTOP-INSTALL.md) · [Polish translation](DESKTOP-INSTALL-PL.md).

Before reinstalling, the review shows detected extra LEDs and add-ons. The report confirms the LED mappings saved in the backup and checks supported add-ons after a keep-data reinstall.

The installer reconnects the outgoing tunnel close notification after preserving installed integrations. It leaves the selected animation manager in place. The loopback regression exercises HTTP close, timeout, compatibility with an older manager, incoming sessions, and non-default peer ports.
