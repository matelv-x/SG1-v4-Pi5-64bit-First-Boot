#!/bin/bash
set -euo pipefail
die() { echo "$*" >&2; exit 1; }
as_root() {
  if [ "$(id -u)" -eq 0 ]; then "$@"; else sudo "$@"; fi
}
check_ssh() {
  [ "${ENABLE_SSH:-1}" = 1 ] || return 0
  as_root /usr/sbin/sshd -t
  as_root systemctl is-enabled --quiet ssh
  as_root systemctl is-active --quiet ssh
  timeout 5 bash -c 'exec 3<>/dev/tcp/127.0.0.1/22; read -r banner <&3; [[ $banner == SSH-* ]]' ||
    die "SSH not responding on localhost:22. Check sshd settings."
}
configure_wifi() {
  local country="${WIFI_COUNTRY:-}" ssid="${WIFI_SSID:-}" password="${WIFI_PASSWORD:-}" reply
  if [[ -z $ssid && -t 0 && -z ${CONFIGURE_WIFI:-} ]]; then
    read -r -p "Configure Wi-Fi now? [y/N] " reply
    [[ $reply =~ ^[Yy] ]] && CONFIGURE_WIFI=1
  fi
  [[ -n $ssid || ${CONFIGURE_WIFI:-0} == 1 ]] || return 0
  if [[ -z $ssid ]]; then
    [[ -t 0 ]] || die "Wi-Fi requested without an SSID."
    read -r -p 'Wi-Fi SSID: ' ssid
    read -rs -p 'Password (empty for open network): ' password
    echo
  fi
  [[ -n $ssid ]] || die "Empty SSID"
  command -v nmcli >/dev/null || die "NetworkManager is required."
  as_root systemctl is-active --quiet NetworkManager
  if [[ -n ${SSH_CONNECTION:-} || -n ${SSH_TTY:-} ]] && [[ -n $country ]]; then
    die "Change the Wi-Fi country from a local terminal."
  fi
  if [[ -n $country ]]; then
    [[ $country =~ ^[A-Z]{2}$ ]] || die "Use a two-letter country code."
    as_root raspi-config nonint do_wifi_country "$country"
  fi
  as_root rfkill unblock wifi
  as_root nmcli radio wifi on
  if ! as_root nmcli device set wlan0 managed yes; then
    echo "Check for dtoverlay=disable-wifi in the active boot configuration and reboot after correcting it." >&2
    die "NetworkManager cannot manage wlan0"
  fi
  local active
  active=$(as_root nmcli -g GENERAL.CON-UUID device show wlan0)
  if [[ -z $active || $active == -- || $(as_root nmcli --escape no -g 802-11-wireless.ssid connection show uuid "$active") != "$ssid" ]]; then
    [[ -z ${SSH_CONNECTION:-} && -z ${SSH_TTY:-} ]] || die "Use a local terminal to change Wi-Fi while using SSH."
    local uuid path helper
    helper="$(dirname "${BASH_SOURCE[0]}")/wifi_profile.py"
    uuid=$(printf '%s' "$password" | as_root python3 "$helper" "$ssid")
    [[ $uuid =~ ^[0-9a-f-]{36}$ ]] || die "Invalid profile UUID"
    path="/etc/NetworkManager/system-connections/SG1-$uuid.nmconnection"
    if ! as_root nmcli connection load "$path" ||
       ! as_root nmcli --wait 40 connection up uuid "$uuid" ifname wlan0; then
      as_root nmcli connection delete uuid "$uuid" >/dev/null 2>&1 || true
      as_root rm -f -- "$path"
      if [[ -n $active && $active != -- ]]; then
        as_root nmcli --wait 30 connection up uuid "$active" ifname wlan0 || true
      fi
      die "Could not join Wi-Fi. Existing profiles preserved."
    fi
    active="$uuid"
  fi
  [[ -n $active && $active != -- ]] || die "No active Wi-Fi profile"
  [[ $(as_root nmcli --escape no -g 802-11-wireless.ssid connection show uuid "$active") == "$ssid" ]] || die "Wrong SSID"
  as_root nmcli -g IP4.ADDRESS device show wlan0 | grep -Eq '^[0-9]+\.' || die "No IPv4 on wlan0"
  [[ $(as_root nmcli -g GENERAL.CON-UUID device show wlan0) == "$active" ]] || die "Wi-Fi profile inactive"
  as_root nmcli connection modify uuid "$active" connection.autoconnect yes
  echo "Wi-Fi verified on wlan0"
}
if [[ ${ENABLE_SSH:-1} == 1 ]]; then
  as_root systemctl enable --now ssh || die "SSH unavailable. Check openssh-server and masked units before retrying."
  check_ssh
fi
configure_wifi
ip -4 route show default | grep -q '^default ' || die "Missing default route"
getent ahostsv4 pypi.org >/dev/null || die "DNS unavailable"
check_ssh
echo "Network preflight complete"
