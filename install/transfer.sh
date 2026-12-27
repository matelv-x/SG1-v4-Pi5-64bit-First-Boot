# Shared by Lite and Desktop. Only one process may update the installed gate.
begin_transfer() {
  if [[ -z $RESTORE_DIR ]]; then
    return 0
  fi
  if [[ $(id -u) != 0 ]]; then
    echo "Run migration, restore and repair with sudo." >&2
    return 1
  fi
  exec 9>/run/lock/sg1-first-boot.lock
  flock -n 9 || { echo "An SG1 transfer is already running." >&2; return 1; }
  # Descendant processes must not retain the installation lock.
  RESTORE_DIR=$(realpath -e "$RESTORE_DIR")
  [[ -d $RESTORE_DIR ]] || return 1
  if [[ $RESTORE_MODE == migrate && -e $APP_DIR ]]; then
    echo "Migration needs a new SG1 installation. Use --restore for an existing gate." >&2
    return 1
  fi
  if [[ -f $RESTORE_DIR/migration.json ]]; then
    RC4_BUNDLE=1
  elif [[ $RESTORE_MODE != restore ]]; then
    echo "This operation requires an RC4 migration bundle." >&2
    return 1
  fi
  if [[ $RESTORE_MODE == repair ]]; then
    [[ $HARDWARE_PROFILE != auto ]] || { echo "Repair requires a definite profile." >&2; return 1; }
    local -a profile=()
    [[ -z $HARDWARE_PROFILE ]] || profile=(--profile "$HARDWARE_PROFILE")
    python3 "$SRC_DIR/install/gate_transfer.py" repair "$RESTORE_DIR" \
      --snapshot "/var/backups/sg1-repair-$STAMP" "${profile[@]}" 9>&-
    echo "Repair complete. Previous files are in /var/backups/sg1-repair-$STAMP."
  fi
}

begin_install_transaction() {
  if [[ $RC4_BUNDLE != 1 ]]; then return 0; fi
  SNAPSHOT="/var/backups/sg1-transfer-$STAMP"
  install -d -m 0700 "$SNAPSHOT"
  if [[ -f /etc/systemd/system/stargate.service ]]; then
    cp -p /etc/systemd/system/stargate.service "$SNAPSHOT/stargate.service"
  fi
  if systemctl is-enabled --quiet stargate.service; then
    WAS_GATE_ENABLED=1
  fi
  trap rollback_install EXIT
  TRANSACTION=1
}

rollback_install() {
  local status=$?
  [[ $TRANSACTION == 1 ]] || return "$status"
  set +e
  if [[ $SERVICE_WRITES == 1 ]]; then
    systemctl stop stargate.service
    if [[ $WAS_GATE_ENABLED == 0 ]]; then systemctl disable stargate.service; fi
    if [[ -f $SNAPSHOT/stargate.service ]]; then
      cp -p "$SNAPSHOT/stargate.service" /etc/systemd/system/stargate.service
    else
      rm -f /etc/systemd/system/stargate.service
    fi
    systemctl daemon-reload
    if [[ $WAS_GATE_ENABLED == 1 ]]; then systemctl enable stargate.service; fi
  fi
  if [[ $APP_WRITES == 1 ]]; then
    if [[ -d "$APP_DIR" ]]; then mv "$APP_DIR" "${APP_DIR}.failed-$STAMP"; fi
    if [[ -d "${APP_DIR}.backup-${STAMP}" ]]; then mv "${APP_DIR}.backup-${STAMP}" "$APP_DIR"; fi
  fi
  if [[ $VENV_WRITES == 1 ]]; then
    if [[ -d "$VENV_DIR" ]]; then mv "$VENV_DIR" "${VENV_DIR}.failed-$STAMP"; fi
    if [[ -d "${VENV_DIR}.backup-${STAMP}" ]]; then mv "${VENV_DIR}.backup-${STAMP}" "$VENV_DIR"; fi
  fi
  echo "SG1 application and environment rollback attempted. See $SNAPSHOT." >&2
  return "$status"
}

finish_transfer() {
  if [[ $RC4_BUNDLE != 1 ]]; then return 0; fi
  python3 "$SRC_DIR/install/gate_transfer.py" layout "$RESTORE_DIR" --profile "$PROFILE_ID"
  python3 "$SRC_DIR/install/gate_transfer.py" network "$RESTORE_DIR" \
    --profile "$PROFILE_ID" --snapshot "$SNAPSHOT"
  TRANSACTION=0
  trap - EXIT
  echo "Switch off the source gate before starting SG1 or Subspace on this card."
}
