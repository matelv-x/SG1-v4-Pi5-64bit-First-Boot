# Sourced by both installation front ends.
preflight() {
  local platform
  platform=$(python3 "$SRC_DIR/install/platform_sg1.py")
  read -r PI_MODEL PI_ARCH <<< "$platform"
  echo "Raspberry Pi $PI_MODEL ($PI_ARCH)"
  id pi >/dev/null || { echo "Create the pi account in Raspberry Pi Imager."; return 1; }
  [[ "$APP_DIR" == /home/pi/sg1_v4 && "$VENV_DIR" == /home/pi/venv_v4 ]] || return 1
  [[ ! -L "$APP_DIR" && ! -L "$VENV_DIR" && "$SRC_DIR/" != "$APP_DIR/"* ]] ||
    { echo "Run from a separate source directory."; return 1; }
  if [[ -n "$RESTORE_DIR" ]]; then
    RESTORE_DIR=$(as_root realpath -e "$RESTORE_DIR")
    if [[ $RC4_BUNDLE == 1 ]]; then
      local -a transfer_profile=()
      if [[ -n $HARDWARE_PROFILE && $HARDWARE_PROFILE != auto ]]; then
        transfer_profile=(--profile "$HARDWARE_PROFILE")
      fi
      python3 "$SRC_DIR/install/gate_transfer.py" check "$RESTORE_DIR" "${transfer_profile[@]}"
    else
      as_root python3 "$SRC_DIR/install/gate_data.py" verify "$RESTORE_DIR"
      echo "Legacy backup has no verified chevron driver map. Check the physical wiring after restore." >&2
    fi
  fi
  for service in stargate sg1-vpn-sender sg1-spoken-messages stargate_white; do
    if systemctl is-active --quiet "$service"; then
      echo "Wait for idle and stop $service before installing." >&2
      return 1
    else
      case $? in 3|4) ;; *) return 1 ;; esac
    fi
  done
  if [[ -d $APP_DIR ]]; then
    [[ -n "$RESTORE_DIR" ]] || { echo "Existing gate. Back up first and use --restore DIR."; return 1; }
    if [[ $RC4_BUNDLE == 0 ]]; then
      as_root python3 "$SRC_DIR/install/gate_data.py" backup "/var/backups/sg1-before-$STAMP"
    fi
  fi
  if [[ -n ${SSH_CONNECTION:-} || -n ${SSH_TTY:-} ]] || ps -o comm= -p "$PPID" | grep -q sshd; then
    export SSH_TTY=remote
  fi
  configure_ssh_wifi
  configure_pi_interfaces
  as_root apt-get update
  as_root apt-get install --no-install-recommends -y i2c-tools python3-smbus iw rfkill
  if [[ -z $HARDWARE_PROFILE || $HARDWARE_PROFILE == auto ]]; then
    local detected=""
    detected=$(as_root python3 "$SRC_DIR/install/platform_sg1.py" profile) || detected=""
    if [[ -t 0 && -z $HARDWARE_PROFILE ]]; then
      if [[ -n $detected ]]; then
        echo "I2C suggests $detected. Confirm the installed hardware below."
      fi
    else
      [[ -n $detected ]] || return 1
      HARDWARE_PROFILE=$detected
    fi
  fi
  choose_hardware_profile
  check_hardware_profile
  if [[ $RC4_BUNDLE == 1 ]]; then
    python3 "$SRC_DIR/install/gate_transfer.py" check "$RESTORE_DIR" --profile "$PROFILE_ID"
  fi
  if [[ $PI_MODEL != 5 ]]; then
    REQUIREMENTS_FILE="requirements/pi34_$PROFILE_ID.txt"
  fi
  echo "Selected dependencies: $REQUIREMENTS_FILE"
}

restore_gate() {
  if [[ -n $RESTORE_DIR && $RC4_BUNDLE == 0 ]]; then
    as_root python3 "$SRC_DIR/install/gate_data.py" restore-base "$RESTORE_DIR"
  fi
}

uses_motorhat() {
  [ "$STEPPER_USE_MOTOR_HAT" = "true" ]
}

uses_tmc2209() {
  [ "$STEPPER_DRIVER" = "tmc2209" ]
}

motorhat_all_off() {
  uses_motorhat || return 0

  if command -v i2cset >/dev/null 2>&1; then
    as_root i2cset -y 1 0x60 0xFA 0x00 >/dev/null 2>&1 || true
    as_root i2cset -y 1 0x60 0xFB 0x00 >/dev/null 2>&1 || true
    as_root i2cset -y 1 0x60 0xFC 0x00 >/dev/null 2>&1 || true
    as_root i2cset -y 1 0x60 0xFD 0x10 >/dev/null 2>&1 || true
    as_root i2cset -y 1 0x60 0x00 0x10 >/dev/null 2>&1 || true
  fi
}


install_systemd_service() {
  local start_pre_hooks=""
  local stop_post_hooks=""

  if uses_motorhat; then
    start_pre_hooks="${start_pre_hooks}ExecStartPre=/home/pi/venv_v4/bin/python /home/pi/sg1_v4/scripts/motorhat_all_off.py --sleep
"
    stop_post_hooks="${stop_post_hooks}ExecStopPost=/home/pi/venv_v4/bin/python /home/pi/sg1_v4/scripts/motorhat_all_off.py --sleep
"
  fi

  if uses_tmc2209; then
    start_pre_hooks="${start_pre_hooks}ExecStartPre=/home/pi/venv_v4/bin/python /home/pi/sg1_v4/scripts/tmc2209_disable.py
"
    stop_post_hooks="${stop_post_hooks}ExecStopPost=/home/pi/venv_v4/bin/python /home/pi/sg1_v4/scripts/tmc2209_disable.py
"
  fi

  echo "Installing Stargate systemd service for: $PROFILE_NAME"
  as_root tee /etc/systemd/system/stargate.service >/dev/null <<EOT
[Unit]
Description=BuildAStargate.com Stargate Daemon (SG1)
Wants=network-online.target
After=network-online.target rc-local.service wg-quick@subspace.service

[Service]
Type=simple
WorkingDirectory=/home/pi/sg1_v4
${start_pre_hooks}ExecStart=/home/pi/venv_v4/bin/python /home/pi/sg1_v4/main.py --daemon
${stop_post_hooks}

[Install]
WantedBy=multi-user.target
EOT

  as_root systemctl daemon-reload
  as_root systemctl enable stargate.service
}
