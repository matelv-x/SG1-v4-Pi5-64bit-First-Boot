"""Export and apply SG1 identity and base data. Run locally as root on Linux."""

import argparse
import ast
from contextlib import contextmanager
import hashlib
import json
import math
import os
from pathlib import Path
import pwd
import shutil
import stat
import sys
import subprocess
import tempfile

import chevron_transfer as chevrons
import gate_data
import subspace_transfer as subspace

PACKAGE = Path(__file__).resolve().parent.parent
APP = Path("/home/pi/sg1_v4")
V3_APP = Path("/home/sg1/sg1")
WG = Path("/etc/wireguard")
STATE = Path("/var/lib")
ADDRESS = "config/milkyway-addresses.json"
CONFIG = "config/milkyway-config.json"
PINS = "chevron-led-gpio.json"
MOTORS = "chevron-motor-outputs.json"
ORIGINAL_DRIVER = "hardware/original-chevron-driver.txt"
PROFILES = ("original", "servo_motorhat", "servo_tmc2209")
DEFAULT_BOARD = "config/defaults-milkyway/board_original.json.dist"
DEFAULT_ADDRESS = "config/defaults-milkyway/addresses.json.dist"
SERVICES = ("stargate.service", "sg1-spoken-messages.service",
            "sg1-vpn-sender.service", "stargate_white.service")
CHECKSUMS = "migration.json"
ALLOWED = {"data/manifest.json", PINS, MOTORS, ORIGINAL_DRIVER, "legacy/sg1.log"} | {
    "data/" + name for name in gate_data.FILES
} | {"subspace/" + name for name in subspace.FILES}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def json_bytes(value):
    return (json.dumps(value, indent=2) + "\n").encode()


def safe(path):
    require(path.resolve() == path, "Symbolic paths are unsupported: " + path.name)
    require(not path.exists() or path.is_file(), "Expected a regular file: " + path.name)
    return path


def hash_bytes(data):
    return hashlib.sha256(data).hexdigest()


def check_services(units):
    for unit in units:
        result = subprocess.run(["systemctl", "show", "--property=ActiveState", "--value", unit],
                                capture_output=True, text=True, check=False)
        require(result.returncode == 0 and result.stdout.strip() in {"inactive", "failed"},
                "Stop " + unit + " before changing gate data")


def private_directory(path):
    info = path.stat()
    require(path.resolve() == path and path.is_dir() and info.st_uid == 0
            and stat.S_IMODE(info.st_mode) == 0o700,
            "The migration bundle must be a root-owned directory with mode 0700")


def file_state(path):
    safe(path)
    if not path.exists():
        return None
    info = path.stat()
    return path.read_bytes(), info.st_uid, info.st_gid, stat.S_IMODE(info.st_mode)


def atomic_write(path, data, uid, gid, mode):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        temp = Path(stream.name)
        try:
            stream.write(data)
            stream.flush()
            os.fchown(stream.fileno(), uid, gid)
            os.fchmod(stream.fileno(), mode)
            os.fsync(stream.fileno())
            temp.replace(path)
        finally:
            temp.unlink(missing_ok=True)


@contextmanager
def change_files(changes, snapshot=None):
    before = {path: file_state(path) for path in changes}
    changed = []
    try:
        for path, state in changes.items():
            if before[path] == state:
                continue
            if snapshot is not None and before[path] is not None:
                saved = snapshot / path.relative_to("/")
                saved.parent.mkdir(parents=True, exist_ok=True)
                atomic_write(saved, before[path][0], 0, 0, 0o600)
            atomic_write(path, *state)
            changed.append(path)
        yield len(changed)
    except BaseException:
        for path in reversed(changed):
            if before[path] is None:
                path.unlink(missing_ok=True)
            else:
                atomic_write(path, *before[path])
        raise


def stored_profile(app):
    value = json.loads(safe(app / CONFIG).read_bytes()).get("hardware_profile", {}).get("value")
    require(value is None or value in PROFILES, "Unsupported SG1 hardware profile")
    return value


def nested_backup(folder, app, state, version):
    data = folder / "data"
    if version == "v4":
        gate_data.backup(data, app, state)
        return
    data.mkdir(mode=0o700)
    (data / "config").mkdir()
    legacy_addresses = safe(app / "stargate_address.py").read_text()
    addr = chevrons.address(ast.literal_eval(chevrons.assignment(
        legacy_addresses, "local_stargate_address")), legacy=True)
    records = json.loads((PACKAGE / DEFAULT_ADDRESS).read_bytes())
    records["local_stargate_address"]["value"] = addr
    fan_gates = chevrons.assignment(legacy_addresses, "fan_gates", optional=True)
    if fan_gates is not None:
        entries = ast.literal_eval(fan_gates)
        require(isinstance(entries, dict), "Invalid legacy fan gate list")
        for name, entry in entries.items():
            require(isinstance(name, str) and name.strip() and isinstance(entry, (list, tuple))
                    and len(entry) == 2 and isinstance(entry[1], str) and entry[1].strip(),
                    "Invalid legacy fan gate entry")
            records["fan_gates"]["value"][name] = {
                "name": name, "gate_address": chevrons.address(entry[0]), "ip_address": entry[1],
                "is_gate_online": False, "is_black_hole": False,
            }
    board, pins, motors = chevrons.legacy_layout(safe(app / "chevrons.py").read_text(),
                                       (PACKAGE / DEFAULT_BOARD).read_bytes())
    files = {ADDRESS: json_bytes(records), chevrons.BOARD: json_bytes(board),
             CONFIG: (PACKAGE / "config/defaults-milkyway/config.json.dist").read_bytes()}
    for path, content in files.items():
        (data / path).write_bytes(content)
    (data / "manifest.json").write_bytes(json_bytes({
        "format": 1, "files": {name: hash_bytes(content) for name, content in files.items()}
    }))
    (folder / PINS).write_bytes(json_bytes(pins))
    (folder / MOTORS).write_bytes(json_bytes(motors))
    log = safe(app / "sg1.log")
    if log.exists():
        (folder / "legacy").mkdir()
        shutil.copyfile(log, folder / "legacy/sg1.log")


def export(folder, root, version, source_profile, assigned_ip):
    require(folder.resolve() == folder and not folder.exists(), "Choose a new migration directory")
    app = root / (V3_APP if version == "v3" else APP).relative_to("/")
    state = root / STATE.relative_to("/")
    wg = root / WG.relative_to("/")
    require(folder != root and not folder.is_relative_to(app)
            and not folder.is_relative_to(wg), "Export outside the SG1 and WireGuard directories")
    if root == Path("/"):
        check_services(SERVICES)
    if version == "v3":
        require(source_profile in (None, "original"), "SG1 v3 requires 3× Motor HAT")
        profile = "original"
    else:
        detected = stored_profile(app)
        require(not detected or not source_profile or detected == source_profile,
                "Source profile disagrees with SG1 configuration")
        profile = detected or source_profile or "original"
    folder.mkdir(mode=0o700)
    try:
        private_directory(folder)
        nested_backup(folder, app, state, version)
        review = None
        if version == "v4":
            driver = safe(app / chevrons.driver_path(profile))
            require(driver.is_file(), "SG1 v4 is missing the detected profile's chevron driver")
            driver_bytes = driver.read_bytes()
            require(len(driver_bytes) <= 128 * 1024, "Chevron driver is too large")
            source = driver_bytes.decode("utf-8")
            stock = (PACKAGE / chevrons.driver_path(profile)).read_text()
            review = chevrons.hardware_review(source, stock, profile)
            if review["unrecognized"] or "calibrationLED" in review:
                (folder / "hardware").mkdir()
                (folder / ORIGINAL_DRIVER).write_bytes(driver_bytes)
                review["preservedDriver"] = ORIGINAL_DRIVER
            _, pins = chevrons.led_nodes(source, profile != "original")
            _, motors = chevrons.motor_nodes(source, profile != "original")
            (folder / PINS).write_bytes(json_bytes(pins))
            (folder / MOTORS).write_bytes(json_bytes(motors))
        files = {name: safe(wg / name).read_bytes() for name in subspace.FILES
                 if safe(wg / name).exists()}
        files = subspace.prepare(files, assigned_ip)
        if files:
            (folder / "subspace").mkdir()
            for name, data in files.items():
                (folder / "subspace" / name).write_bytes(data)
        items = {path.relative_to(folder).as_posix(): gate_data.digest(path)
                 for path in folder.rglob("*") if path.is_file()}
        manifest = {"format": 1, "from": version, "profile": profile, "files": items}
        if review is not None:
            # Optional header. Standard wiring-only bundles remain compatible with older RC4.
            manifest["hardwareReview"] = review
        (folder / CHECKSUMS).write_bytes(json_bytes(manifest))
        verify(folder)
    except BaseException:
        shutil.rmtree(folder)
        raise


def verify(folder):
    private_directory(folder)
    manifest = json.loads(safe(folder / CHECKSUMS).read_bytes())
    source = manifest["from"]
    profile = manifest["profile"]
    items = manifest["files"]
    require(manifest["format"] == 1 and source in ("v3", "v4") and profile in PROFILES
            and (source != "v3" or profile == "original") and isinstance(items, dict)
            and set(items) <= ALLOWED and "data/manifest.json" in items,
            "Invalid migration manifest")
    for name, expected in items.items():
        path = safe(folder / name)
        require(stat.S_IMODE(path.stat().st_mode) == 0o600 and path.stat().st_uid == 0
                and gate_data.digest(path) == expected, "Invalid mode, owner or checksum: " + name)
    nested = gate_data.verify(folder / "data")
    require({"data/" + name for name in nested} == set(items) & (ALLOWED - {
        "data/manifest.json", PINS, MOTORS, ORIGINAL_DRIVER, "legacy/sg1.log",
        *("subspace/" + name for name in subspace.FILES)
    }), "Inconsistent SG1 backup manifest")
    addr = json.loads((folder / "data" / ADDRESS).read_bytes())["local_stargate_address"]["value"]
    chevrons.address(addr, legacy=source == "v3")
    require(PINS in items and MOTORS in items, "Incomplete chevron mapping")
    pins = chevrons.gpio_map({int(n): v for n, v in json.loads((folder / PINS).read_bytes()).items()})
    motors = chevrons.motor_map({int(n): v for n, v in json.loads((folder / MOTORS).read_bytes()).items()},
                                profile != "original")
    calibration = None
    recorded_review = manifest.get("hardwareReview") or {}
    require(isinstance(recorded_review, dict), "Invalid hardware review metadata")
    if ORIGINAL_DRIVER in items:
        driver = folder / ORIGINAL_DRIVER
        require(source == "v4" and driver.stat().st_size <= 128 * 1024, "Invalid retained chevron driver")
        stock = (PACKAGE / chevrons.driver_path(profile)).read_text()
        original = driver.read_bytes().decode("utf-8")
        review = chevrons.hardware_review(original, stock, profile)
        review["preservedDriver"] = ORIGINAL_DRIVER
        calibration = review.get("calibrationLED")
        # 0.2.28 recorded this exact method as unrecognized. Verify the same raw
        # driver and maps, then derive the newly supported behavior from its AST.
        if calibration and "calibrationLED" not in recorded_review:
            review.pop("calibrationLED")
            review["unrecognized"] = True
        require(json.loads(json_bytes(review)) == recorded_review
                and (calibration is not None or review["unrecognized"]),
                "Unexpected retained chevron driver metadata")
        require(chevrons.led_nodes(original, profile != "original")[1] == pins
                and chevrons.motor_nodes(original, profile != "original")[1] == motors,
                "Retained chevron driver does not match the recorded wiring")
    require("calibrationLED" not in recorded_review or
            type(recorded_review["calibrationLED"]) is int and recorded_review["calibrationLED"] == calibration,
            "The calibration LED needs a matching verified driver from the backup.")
    if chevrons.BOARD in nested:
        defaults = json.loads((PACKAGE / DEFAULT_BOARD).read_bytes())
        chevrons.board_mapping(json.loads((folder / "data" / chevrons.BOARD).read_bytes()), defaults, {})
    if profile == "servo_tmc2209":
        tmc_settings(json.loads((folder / "data" / CONFIG).read_bytes()), pins)
    files = {n: (folder / "subspace" / n).read_bytes() for n in subspace.FILES
             if "subspace/" + n in items}
    require(not files or set(files) == set(subspace.FILES), "Incomplete Subspace backup")
    return manifest, addr, (pins, motors, calibration), files


def target_json(path, defaults):
    if safe(path).exists():
        try:
            result = json.loads(path.read_bytes())
            if isinstance(result, dict):
                return result
        except (ValueError, UnicodeError):
            pass
    return json.loads(defaults.read_bytes())


def tmc_settings(source, pins):
    defaults = json.loads((PACKAGE / "config/defaults-milkyway/config.json.dist").read_bytes())
    settings = {name: source.get(name, spec)["value"] for name, spec in defaults.items()
                if name.startswith("tmc2209_")}
    step_pins = [settings[name] for name in ("tmc2209_step_pin", "tmc2209_dir_pin", "tmc2209_enable_pin")]
    require(all(type(pin) is int and pin in set(range(4, 28)) - {7, 8, 9, 10, 11, 12}
                for pin in step_pins) and len(set(step_pins)) == 3
            and not set(step_pins) & set(pins.values()), "Invalid or conflicting TMC2209 GPIO")
    require(type(settings["tmc2209_enable_active_low"]) is bool, "Invalid TMC2209 enable polarity")
    for name in ("tmc2209_step_pulse_seconds", "tmc2209_direction_setup_seconds"):
        value = settings[name]
        require(type(value) in (int, float) and math.isfinite(value) and value >= 0,
                "Invalid TMC2209 timing")
    return settings


def app_changes(folder, app, addr, layout, profile, repair=False):
    pi = pwd.getpwnam("pi")
    changes = {}
    address_file = app / ADDRESS
    source = json.loads((folder / "data" / ADDRESS).read_bytes())
    target = target_json(address_file, PACKAGE / DEFAULT_ADDRESS) if repair else source
    original = target.get("local_stargate_address", {})
    if not isinstance(original, dict):
        original = {}
    target["local_stargate_address"] = {**source["local_stargate_address"], **original, "value": addr}
    changes[address_file] = (json_bytes(target), pi.pw_uid, pi.pw_gid, 0o600)
    board_file = app / chevrons.BOARD
    board_defaults = json.loads((PACKAGE / DEFAULT_BOARD).read_bytes())
    board = target_json(board_file, PACKAGE / DEFAULT_BOARD)
    mapping = folder / "data" / chevrons.BOARD
    if mapping.exists():
        board = chevrons.board_mapping(json.loads(mapping.read_bytes()), board_defaults, board)
    changes[board_file] = (json_bytes(board), pi.pw_uid, pi.pw_gid, 0o600)
    driver_name = chevrons.driver_path(profile)
    driver = safe(app / driver_name)
    source = (driver if driver.exists() else PACKAGE / driver_name).read_text()
    pins, motors, calibration = layout
    if calibration is not None:
        check_calibration_owner()
    patched = chevrons.patch_driver(source, pins, motors, profile, calibration)
    compile(patched, str(driver), "exec")
    if not driver.exists() or patched != driver.read_bytes():
        changes[driver] = (patched, pi.pw_uid, pi.pw_gid, 0o644)
    if profile == "servo_tmc2209":
        target_cfg = app / CONFIG
        if repair:
            tmc_settings(json.loads(safe(target_cfg).read_bytes()), layout[0])
        else:
            target_config = json.loads(safe(target_cfg).read_bytes())
            saved_settings = json.loads((folder / "data" / CONFIG).read_bytes())
            for name, value in tmc_settings(saved_settings, layout[0]).items():
                target_config[name]["value"] = value
            changes[target_cfg] = (json_bytes(target_config), pi.pw_uid, pi.pw_gid, 0o600)
    return changes



def check_calibration_owner():
    unit = "stargate_white.service"
    active = subprocess.run(["systemctl", "show", "--property=ActiveState", "--value", unit],
                            capture_output=True, text=True, check=False)
    enabled = subprocess.run(["systemctl", "is-enabled", unit], capture_output=True, text=True, check=False)
    socket = Path("/run/stargate-white-watcher/control.sock")
    require(active.stdout.strip() in {"inactive", "failed"} and enabled.stdout.strip() not in
            {"enabled", "enabled-runtime", "linked", "linked-runtime", "alias"} and not socket.exists(),
            "BCM24 conflict: White-LED-Watcher is active or configured to start. Resolve GPIO ownership before restoring the calibration LED.")


def confirmed_layout(folder, profile, app, *, apply_changes):
    manifest, _, (pins, motors, calibration), _ = verify(folder)
    require(manifest["profile"] == profile, "Source and destination hardware profiles differ")
    driver = safe(app / chevrons.driver_path(profile))
    source = driver.read_text()
    _, actual_pins = chevrons.led_nodes(source, profile != "original")
    _, actual_motors = chevrons.motor_nodes(source, profile != "original")
    if calibration is not None:
        check_calibration_owner()
    if ((actual_pins, actual_motors) != (pins, motors)
            or (calibration is not None and chevrons.calibration_pin(source, profile) != calibration)):
        require(apply_changes, "The installed chevron GPIO or motor mapping differs from the backup.")
        rewritten = chevrons.patch_driver(source, pins, motors, profile, calibration)
        identity = file_state(driver)
        atomic_write(driver, rewritten, *identity[1:])
        source = driver.read_text()
        require((chevrons.led_nodes(source, profile != "original")[1],
                 chevrons.motor_nodes(source, profile != "original")[1]) == (pins, motors),
                "Could not verify the written chevron mapping.")
    if calibration is not None:
        require(chevrons.calibration_pin(source, profile) == calibration, "Could not verify the BCM24 calibration LED.")
        chevrons.patch_calibration(source, pins, profile, calibration)
        print("Verified calibration LED: BCM24 (active high, initially off).")
    print("Verified chevron mapping:", ", ".join(
        f"LED {number}=" + ("simulated" if pin is None else f"BCM{pin}")
        for number, pin in sorted(pins.items())))

def wireguard_changes(files):
    if not files:
        return {}
    files = subspace.prepare(files)
    require(WG.resolve() == WG, "WireGuard configuration directory cannot be a symlink")
    return {safe(WG / name): (data, 0, 0, 0o600) for name, data in files.items()}


def update_wireguard(changes, snapshot=None, app_updates=None, verify_writes=None):
    if changes:
        check_services((subspace.UNIT,))
        require(not (Path("/sys/class/net") / "subspace").exists(),
                "Bring down the existing Subspace interface locally before restoring it")
        enabled = subprocess.run(["systemctl", "is-enabled", subspace.UNIT],
                                 capture_output=True, text=True, check=False).stdout.strip()
        require(enabled in {"enabled", "disabled", "enabled-runtime"},
                "Install WireGuard and unmask wg-quick@subspace before restoring it")
        WG.mkdir(mode=0o700, exist_ok=True)
    with change_files({**changes, **(app_updates or {})}, snapshot) as count:
        if verify_writes:
            verify_writes()
        if changes and enabled != "enabled":
            result = subprocess.run(["systemctl", "enable", subspace.UNIT],
                                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
            if result.returncode:
                subprocess.run(["systemctl", "disable", subspace.UNIT], capture_output=True, check=False)
                if enabled == "enabled-runtime":
                    subprocess.run(["systemctl", "enable", "--runtime", subspace.UNIT],
                                   capture_output=True, check=False)
                raise ValueError("Could not enable Subspace on the next boot")
    return count


def apply(folder, action, profile, dest, snapshot=None):
    manifest, addr, layout, files = verify(folder)
    require(manifest["profile"] == profile, "Source and destination hardware profiles differ")
    if action == "network":
        count = update_wireguard(wireguard_changes(files), snapshot)
        print("Subspace files restored; enabled for next boot." if files
              else "The source bundle has no Subspace configuration.")
        return count
    if action == "base" and manifest["from"] == "v4":
        gate_data.restore(folder / "data", dest, STATE, base_only=True,
                          exclude=(chevrons.BOARD,))
    changes = app_changes(folder, dest, addr, layout, profile, repair=action == "repair")
    if action == "repair":
        return update_wireguard(wireguard_changes(files), snapshot, changes,
                                lambda: confirmed_layout(folder, profile, dest, apply_changes=False))
    with change_files(changes) as count:
        return count


def main():
    os.umask(0o077)
    require(os.geteuid() == 0, "Run with sudo to protect Subspace credentials")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("export-v3", "export-v4", "verify", "base",
                                           "network", "repair", "check", "layout", "verify-layout", "check-local", "check-calibration"))
    parser.add_argument("bundle", type=Path)
    parser.add_argument("--source-root", type=Path, default=Path("/"))
    parser.add_argument("--profile", choices=PROFILES)
    parser.add_argument("--subspace-ip")
    parser.add_argument("--target", type=Path, default=APP)
    parser.add_argument("--snapshot", type=Path)
    args = parser.parse_args()
    folder = args.bundle.absolute()
    require(not folder.is_relative_to(APP) and not folder.is_relative_to(WG),
            "Place the migration bundle outside the installation directory")
    if args.action.startswith("export-"):
        export(folder, args.source_root.resolve(), args.action[-2:], args.profile, args.subspace_ip)
        print("Verified private migration bundle created.")
    elif args.action == "check-calibration":
        _, _, (_, _, calibration), _ = verify(folder)
        if calibration is not None:
            check_calibration_owner()
    elif args.action in ("check", "check-local", "verify"):
        manifest, _, (_, _, calibration), files = verify(folder)
        if args.action in ("check", "check-local") and calibration is not None:
            check_calibration_owner()
            print("Backup contains a verified BCM24 calibration LED.")
        if args.profile:
            require(args.profile == manifest["profile"], "Source and destination hardware profiles differ")
        if files:
            if args.action in ("verify", "check-local"):
                subspace.prepare(files)
            if args.action == "check":
                check_services((subspace.UNIT,))
                require(not (Path("/sys/class/net") / "subspace").exists(),
                        "Bring down Subspace locally before installing")
        review = manifest.get("hardwareReview") or {}
        if args.action in ("check", "check-local") and review.get("unrecognized"):
            print("Additional chevron driver changes will not be applied from backup.",
                  "Review the retained source:", review.get("preservedDriver", review.get("file", "")), flush=True)
        print("Verified", manifest["from"], manifest["profile"],
              "with Subspace" if files else "without Subspace")
    elif args.action in ("layout", "verify-layout"):
        confirmed_layout(folder, args.profile, args.target, apply_changes=args.action == "layout")
    else:
        if args.action == "repair":
            check_services(SERVICES)
            require(APP.is_dir() and APP.resolve() == APP, "Repair requires an installed SG1 v4")
            try:
                detected = stored_profile(APP)
            except (FileNotFoundError, json.JSONDecodeError):
                detected = None
                require(args.profile is not None, "Confirm the existing profile with --hardware-profile")
            require(not detected or not args.profile or detected == args.profile,
                    "The supplied profile disagrees with the installed SG1 profile")
            args.profile = detected or args.profile or "original"
        if args.snapshot is not None:
            require(args.snapshot.resolve() == args.snapshot, "Invalid rollback directory")
            if not args.snapshot.exists():
                args.snapshot.mkdir(mode=0o700)
            private_directory(args.snapshot)
        count = apply(folder, args.action, args.profile, args.target, args.snapshot)
        print(args.action, "OK.", count, "files updated.")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError, SyntaxError) as error:
        # Parser/decoder exceptions can contain input or source lines. Keep secrets out of logs.
        if type(error) is ValueError:
            print("Migration stopped:", str(error), file=sys.stderr)
        else:
            print("Migration stopped:", type(error).__name__, file=sys.stderr)
        raise SystemExit(1)
