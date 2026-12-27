#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd -P)"
scratch="$(mktemp -d "${TMPDIR:-/tmp}/sg1-close.XXXXXXXX")"
scratch="$(cd "$scratch" && pwd -P)"
trap 'rm -rf -- "$scratch"' EXIT
mkdir "$scratch/sg1"
python3 -B - "$ROOT" "$scratch/sg1" <<'PY'
import hashlib
import json
from pathlib import Path
import shutil
import sys

source, target = (Path(arg) for arg in sys.argv[1:])
manifest = json.loads((source / "install/runtime.json").read_bytes())
for name, expected in manifest.items():
    original = source / name
    if not original.is_file() or hashlib.sha256(original.read_bytes()).hexdigest() != expected:
        raise SystemExit(f"Runtime source differs from the tested manifest: {name}")
    if name.startswith("classes/"):
        staged = target / name
        staged.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(original, staged)
PY
for installer in "$ROOT/install/install.sh" "$ROOT/install_desktop.sh"; do
    grep -Fq 'install/wormhole_close.py' "$installer"
done
python3 -B "$ROOT/install/wormhole_close.py" "$scratch/sg1"
first="$(shasum -a 256 "$scratch/sg1/classes/StargateMilkyWay/stargate.py" "$scratch/sg1/classes/subspace_client.py")"
python3 -B "$ROOT/install/wormhole_close.py" "$scratch/sg1"
second="$(shasum -a 256 "$scratch/sg1/classes/StargateMilkyWay/stargate.py" "$scratch/sg1/classes/subspace_client.py")"
test "$first" = "$second"
python3 -B "$ROOT/tests/wormhole-close.py" "$scratch/sg1"
