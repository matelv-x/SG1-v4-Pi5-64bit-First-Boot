#!/bin/bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROFILE="${1:-}"


if [ "$PROFILE" = "" ]; then
  echo "Usage: check_hardware_profile.sh PROFILE" >&2
  exit 2
fi

PROFILE_PATH="$SCRIPT_DIR/profiles/${PROFILE}.conf"
if [ ! -f "$PROFILE_PATH" ]; then
  echo "Unknown hardware profile: $PROFILE" >&2
  exit 2
fi

# shellcheck disable=SC1090
source "$PROFILE_PATH"

normalize_i2c_address() {
  local value
  value="$1"
  value="${value#0x}"
  value="${value#0X}"
  printf '0x%02x' "$((16#$value))"
}

scan_i2c_addresses() {
  if ! command -v i2cdetect >/dev/null 2>&1; then
    return 1
  fi

  i2cdetect -y 1 | awk '/:/ {for (i=2;i<=NF;i++) if ($i ~ /^[0-9a-fA-F][0-9a-fA-F]$/) print "0x" tolower($i)}'

}

contains_address() {
  local needle="$1"
  local haystack="$2"
  grep -qx "$needle" <<<"$haystack"
}

echo
echo "Hardware preflight check for: $PROFILE_NAME"

if [ "${PROFILE_ID:-}" = "servo_tmc2209" ]; then
  echo "Note: TMC2209 is connected by GPIO STEP/DIR and cannot be detected on I2C."
  echo "      This check verifies the PCA9685 servo board only."
fi

if ! detected="$(scan_i2c_addresses)"; then
  echo "I2C bus unavailable. Check I2C and reboot before retrying." >&2
  exit 1
fi

echo "Detected I2C devices:"
if [ "$detected" = "" ]; then
  echo "  none"
else
  sed 's/^/  /' <<<"$detected"
fi

if [[ $PROFILE_ID != original ]] && contains_address 0x61 "$detected" && contains_address 0x62 "$detected"; then
  echo "Conflicting Motor HAT configuration" >&2
  exit 1
fi
for address in 0x40 0x60 0x61 0x62; do
  if contains_address "$address" "$detected" && [[ " $EXPECTED_I2C_ADDRESSES " != *" $address "* ]]; then
    echo "Unexpected controller $address, check selected profile." >&2
    exit 1
  fi
done
missing=""
for expected in $EXPECTED_I2C_ADDRESSES; do
  expected="$(normalize_i2c_address "$expected")"
  if contains_address "$expected" "$detected"; then
    echo "OK: found required $expected"
  else
    echo "MISSING: required $expected"
    missing="$missing $expected"
  fi
done

for optional in ${OPTIONAL_I2C_ADDRESSES:-}; do
  optional="$(normalize_i2c_address "$optional")"
  if contains_address "$optional" "$detected"; then
    echo "OK: found optional $optional"
  fi
done

if [ "$missing" = "" ]; then
  echo "Hardware check passed."
  exit 0
fi

echo
echo "WARNING: selected profile does not match the currently detected I2C hardware."
echo "Missing required device(s):$missing"
exit 1
