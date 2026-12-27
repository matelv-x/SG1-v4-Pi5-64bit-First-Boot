"""Write a private NetworkManager keyfile. The PSK enters through stdin."""
import os
from pathlib import Path
import re
import sys
import uuid


def render(ssid, password, uid):
    if not 1 <= len(ssid) <= 32 or b'\0' in ssid:
        raise ValueError("Invalid SSID length")
    if password and not (8 <= len(password.encode()) <= 63 or re.fullmatch('[0-9a-fA-F]{64}', password)):
        raise ValueError("Invalid Wi-Fi passphrase length")
    if any(c in password for c in '\0\n\r'):
        raise ValueError("Invalid Wi-Fi passphrase")
    data = ("[connection]\nid=SG1-" + uid + "\nuuid=" + uid +
            "\ntype=wifi\ninterface-name=wlan0\nautoconnect=false\n"
            "[wifi]\nmode=infrastructure\nssid=" + ''.join(str(i) + ';' for i in ssid) +
            "\n[ipv4]\nmethod=auto\n[ipv6]\nmethod=auto\n")
    if password:
        escaped = password.replace('\\', '\\\\').replace(' ', '\\s').replace('\t', '\\t')
        data += "[wifi-security]\nkey-mgmt=wpa-psk\npsk=" + escaped + "\n"
    return data


if __name__ == '__main__':
    uid = str(uuid.uuid4())
    data = render(os.fsencode(sys.argv[1]), sys.stdin.read(), uid)
    directory = Path('/etc/NetworkManager/system-connections')
    os.umask(0o077)
    with (directory / ('SG1-' + uid + '.nmconnection')).open('x') as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    print(uid)
