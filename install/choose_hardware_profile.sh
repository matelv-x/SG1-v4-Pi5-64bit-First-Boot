#!/bin/bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

profile_from_choice() {
  case "$1" in
    1|original) echo "original" ;;
    2|servo_motorhat|servo-motorhat) echo "servo_motorhat" ;;
    3|servo_tmc2209|servo-tmc2209|tmc2209) echo "servo_tmc2209" ;;
    *) return 1 ;;
  esac
}

load_profile() {
  local profile="$1"
  local path="$SCRIPT_DIR/profiles/${profile}.conf"
  if [ ! -f "$path" ]; then
    echo "Unknown hardware profile: $profile" >&2
    return 1
  fi
  # shellcheck disable=SC1090
  source "$path"
}

if [ "${1:-}" != "" ]; then
  PROFILE="$(profile_from_choice "$1")"
  load_profile "$PROFILE"
  printf '%s\n' "$PROFILE_ID"
  exit 0
fi

if [ ! -t 0 ]; then
  exit 1
fi

cat >&2 <<'EOF'

Select the gate hardware for Raspberry Pi 3, 4 or 5:
  1) 3 x Motor HAT
     DC chevron motors and Motor HAT ring stepper
  2) 1 x Motor HAT + servos
     PCA9685 chevron servos and Motor HAT ring stepper
  3) TMC2209 + servos
     PCA9685 chevron servos and TMC2209 STEP/DIR ring driver

EOF

while true; do
  read -r -p "Hardware profile [1-3]: " choice

  if PROFILE="$(profile_from_choice "$choice")"; then
    load_profile "$PROFILE"
    echo "Selected: $PROFILE_NAME" >&2
    echo "$PROFILE_ID"
    exit 0
  fi
  echo "Please choose 1, 2, or 3." >&2
done
