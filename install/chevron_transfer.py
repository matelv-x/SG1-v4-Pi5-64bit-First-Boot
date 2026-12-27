"""Read known SG1 chevron layouts without importing code from the source gate."""

import ast
from copy import copy
import json
import hashlib
from pathlib import Path

STOCK_PINS = dict(enumerate((21, 16, 20, 26, 6, 13, 19, None, None), 1))
STOCK_MOTORS = dict(enumerate((3, 4, 5, 6, 7, 8, 9, None, None), 1))
BOARD = "config/milkyway-board_original.json"
DRIVERS = {
    "original": "original",
    "servo_motorhat": "pca9685_servo",
    "servo_tmc2209": "pca9685_servo_tmc2209",
}


def driver_path(profile):
    return f"classes/StargateMilkyWay/electronics_{DRIVERS[profile]}.py"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def assignment(source, name, optional=False):
    """Read the one module-level assignment used by the legacy SG1 files."""
    tree = ast.parse(source)
    values = [
        statement.value
        for statement in tree.body
        if isinstance(statement, ast.Assign)
        and len(statement.targets) == 1
        and isinstance(statement.targets[0], ast.Name)
        and statement.targets[0].id == name
    ]
    if optional and not values:
        return None
    require(len(values) == 1, "Missing or ambiguous legacy assignment: " + name)
    return values[0]


def address(value, legacy=False):
    require(isinstance(value, (list, tuple)) and len(value) in ((6,) if legacy else (6, 7, 8, 9))
            and all(type(n) is int and 1 <= n <= 39 for n in value)
            and (not legacy or len(set(value)) == len(value)), "Invalid local Stargate address")
    return list(value)


def gpio_map(pins):
    require(set(pins) == set(STOCK_PINS), "Incomplete original LED GPIO layout")
    active = [pin for pin in pins.values() if pin is not None]
    require(all(type(pin) is int and pin in set(range(4, 28)) - {7, 8, 9, 10, 11, 12}
                for pin in active) and len(set(active)) == len(active),
            "Unsupported, reserved or repeated LED GPIO")
    return pins


def legacy_layout(source, board_template):
    nodes = assignment(source, "chevrons")
    require(isinstance(nodes, ast.Dict), "Legacy chevrons must be a literal dictionary")
    pins = STOCK_PINS.copy()
    board = json.loads(board_template)
    declared = {}
    for key, node in zip(nodes.keys, nodes.values):
        number = ast.literal_eval(key)
        require(type(number) is int and number in pins and number not in declared,
                "Invalid legacy chevron number")
        require(isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                and node.func.id == "Chevron" and len(node.args) == 2 and not node.keywords,
                "Unsupported legacy Chevron definition")
        pin, motor = map(ast.literal_eval, node.args)
        require(type(motor) is int and 3 <= motor <= 12,
                "Legacy motor is outside original Motor HAT outputs 3–12")
        declared[number] = motor
        pins[number] = pin
        board[f"chevron_{number}_led_channel"]["value"] = number
    require(set(range(1, 8)) <= declared.keys(), "Legacy chevrons 1–7 are required")

    active = {declared[n] for n in range(1, 8)}
    assigned = {motor: channel for channel, motor in STOCK_MOTORS.items() if motor in active}
    available = [n for n in (8, 9, 1, 2, 3, 4, 5, 6, 7) if n not in assigned.values()]
    motors = STOCK_MOTORS.copy()
    for motor in sorted(active - assigned.keys()):
        channel = available.pop(0)
        assigned[motor] = channel
        motors[channel] = motor
    simulated = available[:2]
    for channel in simulated:
        motors[channel] = None
    for number in range(1, 8):
        board[f"chevron_{number}_motor_channel"]["value"] = assigned[declared[number]]
    # SG1 v3 used chevrons 8 and 9 for incoming lights and sounds only.
    for number, channel in zip((8, 9), simulated):
        board[f"chevron_{number}_motor_channel"]["value"] = channel
    return board, gpio_map(pins), motor_map(motors)


def led_nodes(source, servo=False):
    tree = ast.parse(source)
    if servo:
        tables = [
            stmt.value for stmt in ast.walk(tree)
            if isinstance(stmt, ast.Assign) and isinstance(stmt.value, ast.Dict)
            and any(isinstance(target, ast.Name) and target.id == "CHEVRON_LED_PINS"
                    for target in stmt.targets)
        ]
        require(len(tables) == 1, "Unsupported servo LED GPIO table")
        table = tables[0]
        pairs = [(ast.literal_eval(key), value) for key, value in zip(table.keys, table.values)]
        nodes = dict(pairs)
        require(len(nodes) == len(pairs) and all(type(n) is int for n in nodes),
                "Invalid servo LED channels")
        return nodes, gpio_map({n: ast.literal_eval(v) for n, v in nodes.items()})
    tables = [
        stmt.value for stmt in ast.walk(tree)
        if isinstance(stmt, ast.Assign) and isinstance(stmt.value, ast.Dict)
        and any(isinstance(target, ast.Attribute) and target.attr == "led_channels"
                and isinstance(target.value, ast.Name) and target.value.id == "self"
                for target in stmt.targets)
    ]
    require(len(tables) == 1, "Unsupported original LED driver layout")
    nodes = {}
    pins = {}
    for key, node in zip(tables[0].keys, tables[0].values):
        channel = ast.literal_eval(key)
        require(type(channel) is int and channel not in nodes and isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name) and not node.keywords,
                "Unsupported LED driver entry")
        if node.func.id == "LED" and len(node.args) == 1:
            pins[channel] = ast.literal_eval(node.args[0])
        elif node.func.id == "LEDSim" and not node.args:
            pins[channel] = None
        else:
            raise ValueError("Unsupported LED GPIO expression")
        nodes[channel] = node
    return nodes, gpio_map(pins)


def motor_map(motors, servo=False):
    valid = range(16) if servo else range(3, 13)
    require(set(motors) == set(STOCK_MOTORS)
            and all(motor is None or type(motor) is int and motor in valid for motor in motors.values()),
            "Unsupported chevron motor mapping")
    return motors


def motor_nodes(source, servo=False):
    tree = ast.parse(source)
    active = []
    for stmt in ast.walk(tree):
        if not isinstance(stmt, ast.Assign) or not isinstance(stmt.value, ast.Dict):
            continue
        if not any(isinstance(target, ast.Attribute) and target.attr == "motor_channels"
                   and isinstance(target.value, ast.Name) and target.value.id == "self"
                   for target in stmt.targets):
            continue
        if any(ast.unparse(value) != "DCMotorSim()" for value in stmt.value.values):
            active.append(stmt.value)
    require(len(active) == 1, "Unsupported active chevron motor driver")
    nodes, motors = {}, {}
    for key, value in zip(active[0].keys, active[0].values):
        channel = ast.literal_eval(key)
        require(type(channel) is int and channel not in nodes, "Invalid motor channel")
        nodes[channel] = value
        expression = ast.unparse(value)
        motor = None
        if expression != "DCMotorSim()":
            for output in (range(16) if servo else range(3, 13)):
                if expression == motor_expression(output, servo):
                    motor = output
                    break
            require(motor is not None, "Unsupported chevron motor output expression")
        motors[channel] = motor
    return nodes, motor_map(motors, servo)


def motor_expression(output, servo=False):
    if output is None:
        return "DCMotorSim()"
    if servo:
        return f"ServoChevronAdapter(self.servo_kit.servo[{output}])"
    shield, slot = divmod(output - 1, 4)
    return f"MotorKit(address=self.motor_shield_address_{shield + 1}).motor{slot + 1}"


def patch_values(source, nodes, current, wanted, expression):
    # AST column offsets refer to UTF-8 bytes.
    lines = source.splitlines(keepends=True)
    raw_lines = [line.encode("utf-8") for line in lines]
    offsets = [0]
    for line in raw_lines:
        offsets.append(offsets[-1] + len(line))
    raw = source.encode("utf-8")
    changes = []
    for channel, pin in wanted.items():
        if current[channel] != pin:
            node = nodes[channel]
            changes.append((offsets[node.lineno - 1] + node.col_offset,
                            offsets[node.end_lineno - 1] + node.end_col_offset,
                            expression(pin).encode()))
    for start, end, value in sorted(changes, reverse=True):
        raw = raw[:start] + value + raw[end:]
    return raw.decode()


CALIBRATION_PIN = 24
CALIBRATION_ACCESSOR = """def get_calibration_led(self):
    if not hasattr(self, "_calibration_led"):
        self._calibration_led = LED(24, active_high=True, initial_value=False)
    return self._calibration_led
"""
CALIBRATION_AST = ast.dump(ast.parse(CALIBRATION_ACCESSOR).body[0])
GPIO_CONSTRUCTORS = {"LED", "PWMLED", "DigitalOutputDevice", "OutputDevice", "PWMOutputDevice",
                     "DigitalInputDevice", "InputDevice", "Button", "Buzzer", "Servo", "AngularServo"}


def original_class(tree):
    classes = [node for node in tree.body
               if isinstance(node, ast.ClassDef) and node.name == "ElectronicsOriginal"]
    require(len(classes) == 1, "Unsupported ElectronicsOriginal class")
    return classes[0]


def calibration_methods(driver):
    return [node for node in driver.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
            and node.name == "get_calibration_led"]


def calibration_pin(source, profile):
    if profile != "original" or "get_calibration_led" not in source:
        return None
    methods = calibration_methods(original_class(ast.parse(source)))
    if len(methods) != 1 or not isinstance(methods[0], ast.FunctionDef):
        return None
    method = copy(methods[0])
    if ast.get_docstring(method, clean=False) is not None:
        method.body = method.body[1:]
    return CALIBRATION_PIN if ast.dump(method) == CALIBRATION_AST else None


def patch_calibration(source, pins, profile, requested):
    present = calibration_pin(source, profile)
    if requested is None and present is None:
        return source
    require(CALIBRATION_PIN not in pins.values(),
            "BCM24 conflict: calibration LED shares a chevron LED pin.")
    tree = ast.parse(source)
    driver = original_class(tree)
    methods = calibration_methods(driver)
    require(not methods or present == CALIBRATION_PIN,
            "Existing get_calibration_led code differs from the supported BCM24 accessor.")
    supported_nodes = set(ast.walk(methods[0])) if methods else set()
    for call in ast.walk(tree):
        if call in supported_nodes or not isinstance(call, ast.Call):
            continue
        name = getattr(call.func, "id", getattr(call.func, "attr", ""))
        if name in GPIO_CONSTRUCTORS:
            values = call.args[:1] + [kw.value for kw in call.keywords if kw.arg == "pin"]
            require(not any(isinstance(pin, ast.Constant) and pin.value == CALIBRATION_PIN for pin in values),
                    "BCM24 conflict: the driver already assigns BCM24 to another GPIO device.")
    if present:
        return source
    # Insert only our audited method after the class's existing body.
    lines = source.splitlines(keepends=True)
    added = "\n" + "\n".join("    " + line for line in CALIBRATION_ACCESSOR.splitlines()) + "\n"
    after = driver.end_lineno
    prefix = "".join(lines[:after])
    if not prefix.endswith("\n"):
        prefix += "\n"
    updated = prefix + added + "".join(lines[after:])
    require(calibration_pin(updated, profile) == CALIBRATION_PIN, "Calibration LED code verification failed.")
    return updated


def patch_driver(source, pins, motors, profile, calibration=None):
    servo = profile != "original"
    nodes, current = led_nodes(source, servo)
    gpio_expression = repr if servo else lambda pin: f"LED({pin})" if pin is not None else "LEDSim()"
    source = patch_values(source, nodes, current, pins, gpio_expression)
    nodes, current = motor_nodes(source, servo)
    source = patch_values(source, nodes, current, motors, lambda output: motor_expression(output, servo))
    require(led_nodes(source, servo)[1] == pins and motor_nodes(source, servo)[1] == motors,
            "Chevron driver verification failed")
    return patch_calibration(source, pins, profile, calibration).encode()



def hardware_review(source, stock, profile):
    """Identify supported changes and report other Python changes without running the driver."""
    servo = profile != "original"
    _, pins = led_nodes(source, servo)
    _, motors = motor_nodes(source, servo)
    _, stock_pins = led_nodes(stock, servo)
    _, stock_motors = motor_nodes(stock, servo)
    calibration = calibration_pin(source, profile)
    tree = ast.parse(source)
    if calibration is not None:
        patch_calibration(source, pins, profile, calibration)
        driver = original_class(tree)
        driver.body.remove(calibration_methods(driver)[0])
    expected = patch_driver(stock, pins, motors, profile)
    return {
        "file": driver_path(profile),
        "sha256": hashlib.sha256(source.encode()).hexdigest(),
        "ledChanges": {n: value for n, value in pins.items() if value != stock_pins[n]},
        "motorChanges": {n: value for n, value in motors.items() if value != stock_motors[n]},
        "unrecognized": ast.dump(tree) != ast.dump(ast.parse(expected)),
        **({"calibrationLED": calibration} if calibration is not None else {}),
    }


def review_installed(app, profile, stock):
    relative = driver_path(profile)
    path = Path(app) / relative
    try:
        require(path.resolve() == path, "Symbolic driver path")
        data = path.read_bytes()
        require(len(data) <= 128 * 1024, "Driver is too large")
        return hardware_review(data.decode("utf-8"), stock, profile)
    except (OSError, SyntaxError, ValueError, TypeError, KeyError):
        return {"file": relative, "unsupported": True}

def board_mapping(source, defaults, target):
    """Copy channel values using RC4 field metadata and keep unrelated target fields."""
    for name, spec in defaults.items():
        if name not in source:
            continue
        value = source[name]["value"]
        require(type(value) is int and spec["min_value"] <= value <= spec["max_value"],
                "Invalid chevron channel: " + name)
        target[name] = {**spec, "value": value}
    return target
