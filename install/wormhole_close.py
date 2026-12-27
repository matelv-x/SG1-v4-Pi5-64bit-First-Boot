"""Install SG1's outgoing close hook without replacing an installed animation manager."""

import ast
import os
from pathlib import Path
import sys
import tempfile


GATE = "classes/StargateMilkyWay/stargate.py"
CLIENT = "classes/subspace_client.py"
CLOSE_HOOK = """                was_outgoing = self.wormhole_active == 'outgoing'
                try:
                    self.wh_manager.establish_wormhole()
                finally:
                    try:
                        if was_outgoing:
                            self.notify_remote_wormhole_close()
                    finally:
                        self.shutdown(cancel_sound=False)
"""
HELPERS = '''    def remote_wormhole_port(self, remote_ip):
        """Use an unambiguous port override for the address already resolved by SG1."""
        def port_from(entries):
            matches = [entry for entry in entries.values() if entry.get("ip_address") == remote_ip]
            exact = [entry for entry in matches if entry.get("gate_address") == self.address_buffer_outgoing[:-1]]
            choices = set()
            for entry in exact or matches:
                port = entry.get("subspace_port")
                if isinstance(port, str) and port.isascii() and port.isdecimal() and len(port) <= 5:
                    port = int(port)
                choices.add(port if type(port) is int and 0 < port <= 65535 else None)
            # Ambiguity or invalid values use the client's configured port.
            return bool(matches), choices.pop() if len(choices) == 1 else None

        if not remote_ip:
            return None
        book = self.addr_manager.get_book()
        lan_gates = getattr(book, "get_lan_gates", None)
        if callable(lan_gates):
            matched, port = port_from(lan_gates())
            if matched:
                return port
        return port_from(book.get_fan_gates())[1]

    def notify_remote_wormhole_close(self):
        """Close the established remote end once, including with older animation managers."""
        remote_ip = getattr(self, "outgoing_remote_ip", None)
        if not remote_ip or getattr(self, "remote_disconnect_sent", False):
            return
        self.remote_disconnect_sent = True
        try:
            sent, _ = self.subspace_client.send_to_remote_stargate(
                remote_ip, subspace_messages.DIAL_CENTER_INCOMING, port=self.outgoing_remote_port)
            if not sent:
                self.log.log("Could not notify the remote Stargate that the wormhole closed.")
        except OSError as exc:
            self.log.log(f"Could not notify the remote Stargate that the wormhole closed: {exc}")

'''


def require(condition, message):
    if not condition:
        raise ValueError(message)


def replace_once(source, old, new):
    require(source.count(old) == 1, f"Unsupported SG1 integration near: {old.splitlines()[0].strip()}")
    return source.replace(old, new, 1)


def class_methods(source, name):
    classes = [node for node in ast.parse(source).body if isinstance(node, ast.ClassDef) and node.name == name]
    require(len(classes) == 1, f"Could not find the SG1 {name} class.")
    methods = [node for node in classes[0].body if isinstance(node, ast.FunctionDef)]
    require(len({node.name for node in methods}) == len(methods), f"Duplicate method in SG1 {name}.")
    return {node.name: node for node in methods}


def self_call(node, name):
    return isinstance(node, ast.Call) and ast.unparse(node.func) == "self." + name


def attach_to_update(source):
    update = class_methods(source, "Stargate").get("update")
    require(update is not None, "Could not find Stargate.update.")
    branches = [node for node in ast.walk(update) if isinstance(node, ast.If)
                and ast.unparse(node.test) == "self.wormhole_active"]
    require(len(branches) == 1, "Could not locate the central SG1 wormhole phase.")
    branch = branches[0]
    calls = [node for stmt in branch.body for node in ast.walk(stmt)
             if self_call(node, "notify_remote_wormhole_close")]
    if calls:
        guarded = [stmt for stmt in ast.walk(branch) if isinstance(stmt, ast.If)
                   and ast.unparse(stmt.test) == "was_outgoing" and
                   any(self_call(node, "notify_remote_wormhole_close") for node in ast.walk(stmt))]
        require(len(calls) == len(guarded) == 1 and
                any(isinstance(stmt, ast.Assign) and ast.unparse(stmt) ==
                    "was_outgoing = self.wormhole_active == 'outgoing'" and stmt.lineno < calls[0].lineno
                    for stmt in branch.body),
                "An installed integration has a different central wormhole close hook.")
        return source
    statements = branch.body
    manager = [index for index, stmt in enumerate(statements) if isinstance(stmt, ast.Expr)
               and self_call(stmt.value, "wh_manager.establish_wormhole")]
    require(len(manager) == 1 and manager[0] + 1 < len(statements),
            "Could not locate the installed wormhole manager call.")
    start, end = statements[manager[0]:manager[0] + 2]
    require(isinstance(end, ast.Expr) and self_call(end.value, "shutdown")
            and ast.unparse(end.value) == "self.shutdown(cancel_sound=False)" and start.col_offset == 16,
            "The installed wormhole lifecycle differs from supported SG1.")
    lines = source.splitlines(keepends=True)
    return "".join(lines[:start.lineno - 1]) + CLOSE_HOOK + "".join(lines[end.end_lineno:])


def install_stock_transport(gate, client):
    reset = '        # Reset/initialize the state variables and address buffers\n'
    before, boundary, after = gate.partition("    def initialize_gate_state_vars(self):")
    require(boundary, "Could not find the SG1 gate state reset.")
    gate = before + boundary + replace_once(after, reset, reset + '''        self.outgoing_remote_ip = None
        self.outgoing_remote_port = None
        self.remote_disconnect_sent = False
''')
    gate = replace_once(gate, '    def get_connected_planet_name(', HELPERS + '    def get_connected_planet_name(')
    gate = replace_once(gate,
                        'has_connection = self.subspace_client.send_to_remote_stargate( this_gate_ip, this_message)[0]',
                        'has_connection = self.subspace_client.send_to_remote_stargate(\n'
                        '                        this_gate_ip, this_message, port=self.remote_wormhole_port(this_gate_ip))[0]')
    gate = replace_once(gate, 'self.subspace_client.get_status_of_remote_gate(this_gate_ip)',
                        'self.subspace_client.get_status_of_remote_gate(this_gate_ip, port=self.remote_wormhole_port(this_gate_ip))')
    gate = replace_once(gate,
                        'self.subspace_client.get_status_of_remote_gate(self.addr_manager.get_ip_from_stargate_address(self.address_buffer_outgoing ))',
                        'self.subspace_client.get_status_of_remote_gate(\n'
                        '                        remote_ip, port=self.remote_wormhole_port(remote_ip))')
    gate = replace_once(gate, '            # If the dialed fan_gate is already busy, with an active wormhole or outgoing dialing is in progress.\n',
                        '            # If the dialed fan_gate is already busy, with an active wormhole or outgoing dialing is in progress.\n'
                        '                remote_ip = self.addr_manager.get_ip_from_stargate_address(self.address_buffer_outgoing)\n')
    gate = replace_once(gate, '''            result = self.subspace_client.send_to_remote_stargate( _ip_address, subspace_messages.DIAL_CENTER_INCOMING )[0]
            if result:
                self.log.log('Sent: Center Button')''', '''            port = self.remote_wormhole_port(_ip_address)
            result, _ = self.subspace_client.send_to_remote_stargate(
                _ip_address, subspace_messages.DIAL_CENTER_INCOMING, port=port)
            if result:
                self.outgoing_remote_ip = _ip_address
                self.outgoing_remote_port = port
                self.remote_disconnect_sent = False
                self.log.log('Sent: Center Button')''')
    client = replace_once(client, 'def send_to_remote_stargate(self, server_ip, message_string):',
                          'def send_to_remote_stargate(self, server_ip, message_string, *, port=None):')
    client = replace_once(client, 'self.client.connect( (server_ip, self.port) )',
                          'self.client.connect((server_ip, self.port if port is None else port))')
    client = replace_once(client, 'def get_status_of_remote_gate(self, remote_ip):',
                          'def get_status_of_remote_gate(self, remote_ip, *, port=None):')
    client = replace_once(client, 'self.send_to_remote_stargate(remote_ip, subspace_messages.CHECK_STATUS)',
                          'self.send_to_remote_stargate(remote_ip, subspace_messages.CHECK_STATUS, port=port)')
    return gate, client


def integrate(gate, client):
    gate = gate.replace("\r\n", "\n")
    client = client.replace("\r\n", "\n")
    methods = class_methods(gate, "Stargate")
    helper = methods.get("notify_remote_wormhole_close")
    if helper is None:
        gate, client = install_stock_transport(gate, client)
    else:
        require("remote_disconnect_sent" in ast.unparse(helper),
                "The installed remote-close helper has no recognized duplicate guard.")
    return attach_to_update(gate), client


def install(app):
    paths = [app / name for name in (GATE, CLIENT)]
    for path in paths:
        require(path.resolve() == path and path.is_file(), f"Missing or linked SG1 source: {path.name}")
    original = [path.read_bytes() for path in paths]
    updated = integrate(*(raw.decode("utf-8") for raw in original))
    for path, text in zip(paths, updated):
        compile(text, str(path), "exec")
    for path, raw, text in zip(paths, original, updated):
        encoded = text.encode()
        if raw.replace(b"\r\n", b"\n") == encoded:
            continue
        info = path.stat()
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
            temporary = Path(stream.name)
            try:
                stream.write(encoded)
                stream.flush()
                os.fchmod(stream.fileno(), info.st_mode & 0o777)
                if os.geteuid() == 0:
                    os.fchown(stream.fileno(), info.st_uid, info.st_gid)
                temporary.replace(path)
            finally:
                temporary.unlink(missing_ok=True)
    print("Verified central SG1 outgoing wormhole close hook.", flush=True)


if __name__ == "__main__":
    try:
        install(Path(sys.argv[1]).absolute())
    except (OSError, ValueError, SyntaxError) as exc:
        sys.exit(f"SG1 wormhole close integration stopped: {exc}")
