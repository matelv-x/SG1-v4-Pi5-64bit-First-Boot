"""Prepare the Subspace configuration without starting a tunnel or logging keys."""

import base64
import binascii
import ipaddress
import subprocess

from chevron_transfer import require

FILES = ("subspace.conf", "privatekey", "publickey")
UNIT = "wg-quick@subspace.service"
NETWORK = ipaddress.ip_network("172.30.0.0/16")


def key(value):
    try:
        valid = len(value) == 44 and len(base64.b64decode(value, validate=True)) == 32
    except (ValueError, binascii.Error):
        valid = False
    require(valid, "Invalid WireGuard key")
    return value


def public_for(private):
    result = subprocess.run(["wg", "pubkey"], input=private + "\n",
                            capture_output=True, text=True, check=False)
    require(result.returncode == 0, "WireGuard could not validate the Subspace private key")
    return key(result.stdout.strip())


def config_fields(lines):
    sections = []
    for index, line in enumerate(lines):
        content = line.partition("#")[0].strip()
        if not content:
            continue
        if content in ("[Interface]", "[Peer]"):
            sections.append((content, {}))
            continue
        option, sep, value = content.partition("=")
        option = option.strip()
        require(sep and sections, "Invalid Subspace configuration")
        require(option.lower() not in {"preup", "postup", "predown", "postdown"},
                "Subspace shell hooks require manual migration")
        sections[-1][1].setdefault(option.lower(), []).append((index, value.strip()))
    require([title for title, _ in sections].count("[Interface]") == 1
            and sections[0][0] == "[Interface]"
            and any(title == "[Peer]" and settings.get("publickey") for title, settings in sections),
            "Subspace requires an interface and a peer")
    return sections[0][1]


def subnet_address(value):
    try:
        addr = ipaddress.ip_interface(value if "/" in value else value + "/32")
    except ValueError:
        raise ValueError("Invalid assigned Subspace IP address") from None
    require(addr.version == 4 and addr.ip in NETWORK,
            "Expected the assigned Subspace address in 172.30.0.0/16")
    return str(addr)


def prepare(files, assigned_ip=None):
    if not files:
        require(assigned_ip is None, "Subspace configuration is missing")
        return {}
    require("subspace.conf" in files, "Subspace configuration is missing")
    lines = files["subspace.conf"].decode().splitlines()
    fields = config_fields(lines)
    key_lines = fields.get("privatekey", [])
    require(len(key_lines) <= 1, "Ambiguous Subspace private key")
    inline = key(key_lines[0][1]) if key_lines else None
    separate = key(files["privatekey"].decode().strip()) if "privatekey" in files else None
    require(inline or separate, "Subspace private key is missing")
    require(not inline or not separate or inline == separate, "Conflicting Subspace private keys")
    private = inline or separate
    public = public_for(private)
    if "publickey" in files:
        require(key(files["publickey"].decode().strip()) == public,
                "Subspace public key does not match the private key")

    addresses = [entry.strip() for _, value in fields.get("address", [])
                 for entry in value.split(",")]
    subspace = []
    for entry in addresses:
        try:
            parsed = ipaddress.ip_interface(entry)
        except ValueError:
            raise ValueError("Invalid address in Subspace configuration") from None
        if parsed.version == 4 and parsed.ip in NETWORK:
            subspace.append(subnet_address(entry))
    require(len(set(subspace)) <= 1, "Ambiguous Subspace address")
    assigned = subnet_address(assigned_ip) if assigned_ip else None
    require(not assigned or not subspace or ipaddress.ip_interface(assigned).ip == ipaddress.ip_interface(subspace[0]).ip,
            "Assigned address disagrees with the saved Subspace address")
    require(subspace or assigned, "Supply the previously assigned address with --subspace-ip")
    additions = []
    if not inline:
        additions.append("PrivateKey = " + private)
    if not subspace:
        additions.append("Address = " + assigned)
    index = next(i for i, line in enumerate(lines) if line.partition("#")[0].strip() == "[Interface]")
    lines[index + 1:index + 1] = additions
    return {
        "subspace.conf": ("\n".join(lines) + "\n").encode(),
        "privatekey": (private + "\n").encode(),
        "publickey": (public + "\n").encode(),
    }
