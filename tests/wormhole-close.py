"""Exercise installed SG1 lifecycle, web handler and Subspace receiver on VM loopback."""

from contextlib import contextmanager
from http.server import ThreadingHTTPServer
import importlib.util
import json
from pathlib import Path
from socketserver import TCPServer, BaseRequestHandler
import sys
from threading import Event, Thread
from time import monotonic, sleep
from types import ModuleType, SimpleNamespace as Bag
from urllib.request import urlopen, Request

app = Path(sys.argv[1])
sys.path.insert(0, str(app / "classes"))


def noop(*args):
    pass


def stub(name, **values):
    module = ModuleType(name)
    module.__dict__.update(values)
    sys.modules[name] = module


for name, symbol in (("symbol_manager", "StargateSymbolManager"), ("chevrons", "ChevronManager"),
                     ("dialers", "Dialer"), ("keyboard_manager", "KeyboardManager"),
                     ("symbol_ring", "SymbolRing"), ("stargate_address_manager", "StargateAddressManager"),
                     ("wormhole_manager", "WormholeManager"), ("dialing_log", "DialingLog"),
                     ("icmplib", "ping")):
    stub(name, **{symbol: noop})
spec = importlib.util.spec_from_file_location("installed_stargate", app / "classes/StargateMilkyWay/stargate.py")
stargate = importlib.util.module_from_spec(spec)
spec.loader.exec_module(stargate)
from subspace_client import SubspaceClient
from subspace_server import SubspaceServer
from web_server import StargateWebServer

loopback = "127.0.0.1"
log = Bag(log=noop)


@contextmanager
def serving(server):
    with server:
        worker = Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            yield server.server_address[1]
        finally:
            server.shutdown()
            worker.join(timeout=3)


def until(check):
    deadline = monotonic() + 3
    while not check():
        assert monotonic() < deadline, "Timeout waiting for the real SG1 handler"
        sleep(.005)


def scenario(kind, outbound=True, port_override=True):
    remote = Bag(wormhole_active=False, fan_gate_incoming_ip=None, centre_button_incoming=False)
    receiver = SubspaceServer.__new__(SubspaceServer)
    receiver.log, receiver.stargate, receiver.logging = log, remote, "normal"
    receiver.header, receiver.encoding_format = 8, "utf-8"
    receiver.addr_manager = Bag(get_stargate_address_from_ip=noop, get_planet_name_from_ip=noop)
    receiver.cfg = {"dialing_incoming_allowed": True}
    messages = []

    class Peer(BaseRequestHandler):
        def handle(self):
            messages.append(self.client_address[0])
            receiver.handle_incoming_wormhole(self.request, self.client_address)

    entered = Event()
    with serving(TCPServer((loopback, 0), Peer)) as peer_port:
        gate = stargate.Stargate.__new__(stargate.Stargate)
        gate.initialize_gate_state_vars()
        gate.cfg = {"subspace_port": 1 if port_override else peer_port, "subspace_timeout": 2,
                    "subspace_keep_alive_address": loopback, "control_api_debug_enable": True}
        transport_log = []
        gate.log, gate.net_tools = Bag(log=transport_log.append), Bag()
        gate.subspace_client = SubspaceClient(gate)
        address = [7, 8, 9, 10, 11, 12]
        entry = {"gate_address": address, "ip_address": loopback}
        if port_override:
            entry["subspace_port"] = str(peer_port)
        wrong = {"gate_address": address, "ip_address": "127.0.0.2", "subspace_port": 1}
        book = Bag(get_fan_gates=lambda: {"unrelated": wrong, "destination": entry})
        gate.addr_manager = Bag(is_fan_made_stargate=lambda _: True,
                                get_ip_from_stargate_address=lambda _: loopback, get_book=lambda: book)
        gate.running = True
        gate.ring = Bag(release=noop)
        gate.chevrons = Bag(all_off=noop)
        gate.dialer = Bag(hardware=Bag(clear_lights=noop))
        gate.dialing_log = Bag(shutdown=noop)
        gate.schedule = Bag(run_pending=lambda: setattr(gate, "running", False))
        gate.wormhole_active = "outgoing" if outbound else "incoming"
        if outbound:
            gate.address_buffer_outgoing = address + [1]
            gate.locked_chevrons_outgoing = len(gate.address_buffer_outgoing)
            gate.centre_button_outgoing = True
            gate.try_sending_centre_button()
            assert gate.outgoing_remote_ip == loopback, (kind, transport_log, peer_port)
            until(lambda: remote.centre_button_incoming)
            remote.wormhole_active = "incoming"
            if port_override:
                assert gate.outgoing_remote_port == peer_port
                entry["subspace_port"] = 1  # Close must retain the port used when opening.
        else:
            gate.outgoing_remote_ip = loopback  # A previous endpoint must not trigger incoming close.
            gate.outgoing_remote_port = peer_port

        def animation():
            entered.set()
            if kind == "http":
                until(lambda: not gate.wormhole_active)
            if kind == "legacy":
                gate.notify_remote_wormhole_close()
            gate.wormhole_active = False  # A replaceable animation manager owns this flag.

        gate.wh_manager = Bag(establish_wormhole=animation)

        class UI(StargateWebServer):
            stargate = gate

        with serving(ThreadingHTTPServer((loopback, 0), UI)) as http_port:
            update = Thread(target=gate.update, daemon=True)
            update.start()
            assert entered.wait(timeout=3)
            if kind == "http":
                request = Request(f"http://{loopback}:{http_port}/do/wormhole_off", data=b"{}", method="POST")
                with urlopen(request, timeout=3) as response:
                    assert json.load(response)["success"] is True
            update.join(timeout=4)
            assert not update.is_alive() and gate.wormhole_active is False
        if outbound:
            until(lambda: not remote.wormhole_active)
            assert remote.centre_button_incoming is False and len(messages) == 2, messages
        else:
            assert not messages


for mode in ("http", "timeout", "legacy"):
    scenario(mode)
scenario("timeout", outbound=False)
scenario("timeout", port_override=False)
print("PASS installed SG1 HTTP close, timeout and legacy manager close the TCP peer exactly once; incoming stays local; LAN override and default verified", flush=True)
