"""Detect the board independently of the kernel and Python userland."""
from pathlib import Path
import re
import subprocess
import sys


def platform(model, arch):
    match = re.match(r'Raspberry Pi ([345])(?: Model [AB] Plus| Model [AB][+]?| Plus)?(?: Rev [0-9.]+)?$', model.rstrip('\0\n'))
    if not match or arch not in ('armhf', 'arm64'):
        raise ValueError("Unsupported board or OS architecture")
    pi = match[1]
    if pi == '5' and arch != 'arm64':
        raise ValueError("Pi 5 needs 64-bit Raspberry Pi OS")
    return pi, arch


def profile(devices):
    hats = devices & {0x60, 0x61, 0x62}
    if hats == {0x60, 0x61, 0x62} and 0x40 not in devices:
        return "original"
    if hats == {0x60} and 0x40 in devices:
        return "servo_motorhat"
    raise ValueError("Ambiguous I2C layout. Check wiring and select --hardware-profile explicitly. STEP/DIR cannot be detected.")


def read_bus():
    scan = subprocess.check_output(['i2cdetect', '-y', '1'], text=True)
    return {int(x, 16) for row in scan.splitlines() if ':' in row
            for x in row.split()[1:] if re.fullmatch('[0-9a-fA-F]{2}', x)}


if __name__ == '__main__':
    try:
        if sys.argv[1:] == ['profile']:
            print(profile(read_bus()))
        else:
            print(*platform(Path('/proc/device-tree/model').read_text(),
                            subprocess.check_output(['dpkg', '--print-architecture'], text=True).strip()))
    except (OSError, ValueError, subprocess.CalledProcessError) as e:
        sys.exit(str(e))
