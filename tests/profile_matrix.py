"""Integration test for the isolated sg1lab fixture with simulated peripherals."""
import json
import os
from pathlib import Path
import pty
import socket
import subprocess
import tempfile

if (socket.gethostname() != "sg1lab" or os.listdir("/sys/class/net") != ["lo"]
        or not Path("/lab/mock/fake").exists() or not __debug__):
    raise SystemExit("Requires isolated sg1lab test fixture")

os.chdir("/lab/pi345")
os.environ.update(PATH="/lab/mock:" + os.environ["PATH"], HOME="/root", CONFIGURE_WIFI="0")
app = Path("/home/pi/sg1_v4")
venv = Path("/home/pi/venv_v4")
unit = Path("/etc/systemd/system/stargate.service")
assert not app.exists() and not venv.exists()
profiles = ["original", "servo_motorhat", "servo_tmc2209"]
models = [(3, "armhf"), (3, "arm64"), (4, "armhf"), (4, "arm64"), (5, "arm64")]
menus = ["1) 3 x Motor HAT", "2) 1 x Motor HAT + servos", "3) TMC2209 + servos"]

with tempfile.TemporaryDirectory(dir="/lab") as temp:
    for board, arch in models:
        for choice, name in enumerate(profiles, 1):
            os.environ.update(MODEL=f"Raspberry Pi {board} Model B Rev 1.2", ARCH=arch, BUS=name)
            for installer in ["install.sh", "install_desktop.sh"]:
                cmd = ["bash", installer, "--keep-hostname","--no-ssh"]
                if installer == "install_desktop.sh":
                    cmd.append("--no-start")
                master, slave = pty.openpty()
                try:
                    os.write(master, f"{choice}\n".encode())
                    proc = subprocess.run(cmd, stdin=slave, stdout=subprocess.PIPE,
                                          stderr=subprocess.STDOUT, timeout=15, text=True)
                finally:
                    os.close(slave)
                    os.close(master)
                log = proc.stdout
                assert proc.returncode == 0 and all(m in log for m in menus), log
                if choice < 3:
                    assert "I2C suggests " + name in log, log
                cfg = json.loads((app/"config/milkyway-config.json").read_text())
                assert cfg["hardware_profile"]["value"] == name
                assert cfg["stepper_driver"]["value"] == ("tmc2209" if choice == 3 else "motorkit")
                assert ("tmc2209_disable" in unit.read_text()) == (choice == 3)
                assert ("motorhat_all_off" in unit.read_text()) == (choice != 3)
                prefix = "pi5_64" if board == 5 else "pi34"
                assert f"requirements/{prefix}_{name}.txt" in log
                key = f"Pi{board}-{arch}-{name}-{installer}"
                subprocess.run(["python3","install/verify_base.py",str(app),name],check=True)
                print("PASS", key, flush=True)
                app.rename(Path(temp)/(key+"-app"))
                venv.rename(Path(temp)/(key+"-venv"))
