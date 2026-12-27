"""Versioned local data backups. No code, network profiles or OS files."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import pwd
import sqlite3
import tempfile
from contextlib import closing

REQUIRED = {"config/milkyway-addresses.json", "config/milkyway-config.json"}
FILES = REQUIRED | {"config/" + n for n in (
    "milkyway-board_original.json", "milkyway-board_mainboard1v1.json",
    "milkyway-ring_position.json", "milkyway-dialing_log.json",
    "milkyway-dialing_history.json", "alarm_clock.json", "iris-lights.json",
    "lan-incoming-aliases.json", "portal-media.json", "retro-visuals.json",
    "retro-silence-alsa.conf")} | {
    ".spoken-messages-inbox/inbox.sqlite3", "state/sg1-highlander-history/sent.sqlite3",
    "state/sg1-spoken-messages/sent.sqlite3", "state/sg1-spoken-messages/pairing.json"}


def check(ok, msg):
    if not ok:
        raise ValueError(msg)


def safe(root, name):
    path = root / name
    check(path.resolve() == path.absolute(), "Symlink or noncanonical path: " + name)
    check(not path.exists() or path.is_file(), "Invalid file: " + name)
    return path


def location(app, state, name):
    return safe(state, name[6:]) if name.startswith("state/") else safe(app, name)


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as src:
        for data in iter(lambda: src.read(1048576), b""):
            h.update(data)
    return h.hexdigest()


def validate(path, name):
    if name.endswith(".json"):
        data = json.loads(path.read_text())
        if name in REQUIRED:
            check(isinstance(data, dict) and data, "Empty settings")
        if name.endswith("-addresses.json"):
            addr = data["local_stargate_address"]["value"]
            check(isinstance(addr, list) and len(addr) in (6, 7, 8, 9)
                  and all(type(n) is int and 1 <= n <= 39 for n in addr), "Invalid address")
    elif name.endswith(".sqlite3"):
        with closing(sqlite3.connect(path.as_uri() + "?mode=ro&immutable=1", uri=True)) as db:
            check(db.execute("PRAGMA integrity_check").fetchall() == [("ok",)], "Damaged SQLite")
            check(db.execute("SELECT count(*) FROM sqlite_master WHERE type='table'").fetchone()[0],
                  "Missing database schema")


def verify(folder):
    manifest = json.loads(safe(folder, "manifest.json").read_text())
    items = manifest["files"]
    check(manifest["format"] == 1 and isinstance(items, dict) and REQUIRED <= items.keys() <= FILES,
          "Unsupported or incomplete backup")
    for name, sha in items.items():
        path = safe(folder, name)
        check(digest(path) == sha, "Checksum mismatch: " + name)
        validate(path, name)
    return items


def backup(folder, app, state):
    folder.mkdir(mode=0o700)
    items = {}
    for name in sorted(FILES):
        src = location(app, state, name)
        if not src.exists():
            continue
        target = folder / name
        target.parent.mkdir(parents=True, exist_ok=True)
        if name.endswith(".sqlite3"):
            with closing(sqlite3.connect(src.as_uri() + "?mode=ro", uri=True)) as db, \
                    closing(sqlite3.connect(target)) as out:
                db.backup(out)
        else:
            target.write_bytes(src.read_bytes())
        items[name] = digest(target)
    (folder / "manifest.json").write_text(json.dumps({"format": 1, "files": items}, indent=2))
    return verify(folder)


def restore(folder, app, state, base_only=False, exclude=()):
    items = verify(folder)
    if base_only:
        items={k:v for k,v in items.items() if k in REQUIRED or k in {
            "config/milkyway-board_original.json","config/milkyway-ring_position.json",
            "config/milkyway-dialing_log.json","config/milkyway-dialing_history.json"}}
    items = {name: sha for name, sha in items.items() if name not in exclude}
    pi = pwd.getpwnam("pi")
    pending = []
    done = []
    try:
        for name, sha in items.items():
            target = location(app, state, name)
            if not target.parent.exists():
                target.parent.mkdir(mode=0o700)
                os.chown(target.parent, pi.pw_uid, pi.pw_gid)
            if name.endswith(".sqlite3"):
                for suffix in ("-wal", "-shm", "-journal"):
                    check(not os.path.lexists(str(target) + suffix), "Database busy: " + name)
            with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as f:
                temp = Path(f.name)
                pending.append((target, temp))
                data = safe(folder, name).read_bytes()
                check(hashlib.sha256(data).hexdigest() == sha, "Backup changed")
                if name == "config/milkyway-config.json" and target.exists():
                    defaults = json.loads(target.read_text())
                    if base_only:
                        for key,old in json.loads(data).items():
                            if key in defaults and isinstance(old,dict) and "value" in old and not key.startswith(("hardware_","tmc2209_","stepper_driver","stepper_use_motor_hat","web_home_redirect","software_update_")):
                                defaults[key]["value"]=old["value"]
                    else:
                        defaults.update(json.loads(data))
                    data = json.dumps(defaults, indent=2).encode()
                f.write(data)
                f.flush()
                os.fsync(f.fileno())
                os.fchown(f.fileno(), pi.pw_uid, pi.pw_gid)
            validate(temp, name)
        for target, temp in pending:
            old = None
            if target.exists():
                old = temp.with_suffix(".old")
                os.link(target, old)
            done.append((target, old))
            temp.replace(target)
    except BaseException:
        for target, old in reversed(done):
            if old is None:
                target.unlink(missing_ok=True)
            else:
                old.replace(target)
        raise
    else:
        for _, old in done:
            if old:
                old.unlink()
    finally:
        for _, temp in pending:
            temp.unlink(missing_ok=True)
    return items


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["backup", "verify", "restore", "restore-base"])
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    folder = args.directory.absolute()
    app = Path("/home/pi/sg1_v4")
    state = Path("/var/lib")
    check(app not in folder.resolve().parents, "Choose a backup outside the application")
    if args.action == "verify":
        result = verify(folder)
    else:
        import subprocess
        for service in ("stargate", "sg1-spoken-messages", "sg1-vpn-sender"):
            active = subprocess.run(["systemctl", "is-active", "--quiet", service])
            check(active.returncode in (3, 4), "Stop " + service + " before moving data")
        result = backup(folder, app, state) if args.action=="backup" else restore(folder,app,state,args.action=="restore-base")
    print(args.action, "OK,", len(result), "files")
