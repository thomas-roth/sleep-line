#!/usr/bin/env python3
"""Generate ChestDevice_Carrier.kicad_sch from the KiCad standard libraries.

Every pin gets a short wire and a net label, so the netlist is defined in NETS below.
Run: python3 tools/gen_sch.py  (from the project folder)
"""
import re, uuid, math, os, sys

LIB = "/usr/share/kicad/symbols"
OUT = os.path.join(os.path.dirname(__file__), "..", "ChestDevice_Carrier.kicad_sch")
ROOT_UUID = "5e1a0c2d-7f3b-4c1e-9a6d-2b8f0e4c1a01"
PROJECT = "ChestDevice_Carrier"

# ---------- tiny S-expression parser / writer ----------
class Sym(str):
    pass

def parse(text):
    tok = re.compile(r'\(|\)|"(?:[^"\\]|\\.)*"|[^\s()"]+')
    stack, cur = [], []
    for m in tok.finditer(text):
        t = m.group(0)
        if t == "(":
            stack.append(cur); cur = []
        elif t == ")":
            done = cur; cur = stack.pop(); cur.append(done)
        elif t.startswith('"'):
            cur.append(t[1:-1].replace('\\"', '"').replace("\\\\", "\\"))
        else:
            cur.append(Sym(t))
    return cur

def q(s):
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n") + '"'

def dump(x, ind=0):
    if isinstance(x, list):
        if not any(isinstance(i, list) for i in x):
            return "(" + " ".join(dump(i) for i in x) + ")"
        pad = "\t" * (ind + 1)
        parts = []
        for i in x:
            parts.append(dump(i, ind + 1))
        head = []
        while parts and not isinstance(x[len(head)], list):
            head.append(parts.pop(0))
        return "(" + " ".join(head) + "".join("\n" + pad + p for p in parts) + "\n" + "\t" * ind + ")"
    if isinstance(x, Sym):
        return str(x)
    return q(x)

def find(node, key):
    return [c for c in node if isinstance(c, list) and c and c[0] == key]

_libcache = {}
def lib_symbol(lib, name):
    if lib not in _libcache:
        with open(os.path.join(LIB, lib + ".kicad_sym")) as f:
            root = parse(f.read())[0]
        _libcache[lib] = {c[1]: c for c in find(root, "symbol")}
    syms = _libcache[lib]
    s = syms[name]
    ext = find(s, "extends")
    if not ext:
        return s
    parent = lib_symbol(lib, ext[0][1])
    # flatten: parent body with child's name and properties
    flat = [Sym("symbol"), name]
    child_props = {p[1]: p for p in find(s, "property")}
    for c in parent[2:]:
        if isinstance(c, list) and c[0] == "property" and c[1] in child_props:
            flat.append(child_props.pop(c[1]))
        elif isinstance(c, list) and c[0] == "symbol":
            sub = list(c)
            sub[1] = sub[1].replace(parent[1], name, 1)
            flat.append(sub)
        else:
            flat.append(c)
    for p in child_props.values():
        flat.insert(2, p)
    return flat

def embedded(lib, name):
    s = [list(x) if isinstance(x, list) else x for x in lib_symbol(lib, name)]
    s[1] = f"{lib}:{name}"
    return s

def pins(sym):
    """Yield (number, name, x, y, angle, type) for unit 1 + common unit."""
    out = []
    def walk(n, unit_ok):
        for c in n:
            if isinstance(c, list):
                if c[0] == "symbol" and isinstance(c[1], str):
                    m = re.search(r"_(\d+)_(\d+)$", c[1])
                    ok = (m is None) or m.group(1) in ("0", "1")
                    walk(c, ok)
                elif c[0] == "pin" and unit_ok:
                    at = find(c, "at")[0]
                    num = find(c, "number")[0][1]
                    nm = find(c, "name")[0][1]
                    out.append((num, nm, float(at[1]), float(at[2]), int(float(at[3])), str(c[1])))
    walk(sym, True)
    return out

U = lambda: str(uuid.uuid4())

# ---------- design ----------
F = {
    "R": "Resistor_SMD:R_0805_2012Metric",
    "C": "Capacitor_SMD:C_0805_2012Metric",
    "LED": "LED_SMD:LED_0805_2012Metric",
    "SOD123": "Diode_SMD:D_SOD-123",
    "SOT23": "Package_TO_SOT_SMD:SOT-23",
    "SOT235": "Package_TO_SOT_SMD:SOT-23-5",
    "SOCK": "Connector_PinSocket_2.54mm:PinSocket_1x07_P2.54mm_Vertical",
    "PCM12": "Button_Switch_SMD:SW_SPDT_PCM12",
    "JSTSH": "Connector_JST:JST_SH_SM04B-SRSS-TB_1x04-1MP_P1.00mm_Horizontal",
    "BAT": "Connector_PinHeader_2.00mm:PinHeader_1x02_P2.00mm_Vertical",
}

# ref, lib, symbol, value, footprint, (x, y), {pin: net or None for no-connect}, extra fields
PARTS = [
    # XIAO sockets (pin 1 = USB end), same pin order as the course starter project
    ("J1", "Connector_Generic", "Conn_01x07", "XIAO left row", F["SOCK"], (45.72, 73.66),
     {"1": "CHG_EN", "2": "USB_SENSE", "3": "VSENSE", "4": "LED_GPIO", "5": "SDA", "6": "SCL", "7": None},
     {"MPN": "Samtec SLW-107-01-T-S", "Mouser": "200-SLW10701TS", "DigiKey": "SAM1093-07-ND"}),
    ("J2", "Connector_Generic", "Conn_01x07", "XIAO right row", F["SOCK"], (45.72, 106.68),
     {"1": "VBUS", "2": "GND", "3": "+3V3", "4": None, "5": None, "6": None, "7": None},
     {"MPN": "Samtec SLW-107-01-T-S", "Mouser": "200-SLW10701TS", "DigiKey": "SAM1093-07-ND"}),
    # charger
    ("U1", "Battery_Management", "MCP73831-2-OT", "MCP73831-2-OT", F["SOT235"], (124.46, 73.66),
     {"1": None, "2": "GND", "3": "VBAT", "4": "VBUS", "5": "PROG"},
     {"MPN": "Microchip MCP73831T-2ACI/OT", "Mouser": "579-MCP73831T-2ACIOT", "DigiKey": "MCP73831T-2ACI/OTCT-ND"}),
    ("C1", "Device", "C", "4.7uF", F["C"], (149.86, 73.66), {"1": "VBUS", "2": "GND"}, {}),
    ("C2", "Device", "C", "4.7uF", F["C"], (162.56, 73.66), {"1": "VBAT", "2": "GND"}, {}),
    ("R1", "Device", "R", "15k", F["R"], (104.14, 88.9), {"1": "PROG", "2": "PROG_LO"}, {}),
    # 85 % cut-off
    ("Q1", "Transistor_FET", "DMN3042L", "DMN3042L-7", F["SOT23"], (101.6, 109.22),
     {"1": "CHG_EN", "2": "GND", "3": "PROG_LO"},
     {"MPN": "Diodes Inc. DMN3042L-7", "Mouser": "621-DMN3042L-7", "DigiKey": "DMN3042L-7DICT-ND"}),
    ("R2", "Device", "R", "100k", F["R"], (88.9, 124.46), {"1": "+3V3", "2": "CHG_EN"}, {}),
    # battery, switch, diode
    ("J3", "Connector_Generic", "Conn_01x02", "LP402025JU", F["BAT"], (193.04, 73.66),
     {"1": "VBAT", "2": "GND"}, {}),
    ("SW1", "Switch", "SW_SPDT", "PCM12SMTR", F["PCM12"], (223.52, 73.66),
     {"1": "VBAT", "2": "VSW", "3": None},
     {"MPN": "C&K PCM12SMTR", "Mouser": "611-PCM12SMTR", "DigiKey": "401-2016-1-ND"}),
    ("D2", "Device", "D_Schottky", "1N5819HW-7-F", F["SOD123"], (256.54, 73.66), {"1": "VBUS", "2": "VSW"},
     {"MPN": "Diodes Inc. 1N5819HW-7-F", "Mouser": "621-1N5819HW-F", "DigiKey": "1N5819HW-FDICT-ND"}),
    # sense dividers
    ("R3", "Device", "R", "470k", F["R"], (193.04, 114.3), {"1": "VBAT", "2": "VSENSE"}, {}),
    ("R4", "Device", "R", "470k", F["R"], (193.04, 134.62), {"1": "VSENSE", "2": "GND"}, {}),
    ("R5", "Device", "R", "1M", F["R"], (218.44, 114.3), {"1": "VBUS", "2": "USB_SENSE"}, {}),
    ("R6", "Device", "R", "1M", F["R"], (218.44, 134.62), {"1": "USB_SENSE", "2": "GND"}, {}),
    # charge LED on a GPIO
    ("R7", "Device", "R", "1k", F["R"], (246.38, 114.3), {"1": "LED_GPIO", "2": "LED_A"}, {}),
    ("D1", "Device", "LED", "APT2012SECK", F["LED"], (251.46, 134.62), {"1": "GND", "2": "LED_A"},
     {"MPN": "Kingbright APT2012SECK (orange)"}),
    # mask cable
    ("J4", "Connector_Generic_MountingPin", "Conn_01x04_MountingPin", "Qwiic SM04B-SRSS-TB", F["JSTSH"], (106.68, 160.02),
     {"1": "GND", "2": "+3V3", "3": "SDA", "4": "SCL", "MP": "GND"},
     {"MPN": "JST SM04B-SRSS-TB(LF)(SN)", "Mouser": "306-SM04BSRSSTBLFSN", "DigiKey": "455-1804-1-ND"}),
]

# field offsets (reference, value) relative to the symbol origin, text left-justified
FPOS = {
    "J1": ((-2.54, -11.43), (-2.54, 12.7)), "J2": ((-2.54, -11.43), (-2.54, 12.7)),
    "U1": ((-7.62, -8.89), (5.08, 7.62)),
    "Q1": ((6.35, -1.27), (6.35, 1.27)),
    "J3": ((-2.54, -3.81), (-5.08, 6.35)),
    "SW1": ((-2.54, -5.08), (-5.08, 6.35)),
    "D2": ((-2.54, -3.81), (-6.35, 3.81)),
    "D1": ((-2.54, -3.81), (-6.35, 3.81)),
    "J4": ((-2.54, -6.35), (3.81, 2.54)),
}
DEFAULT_FPOS = ((2.54, -1.27), (2.54, 1.27))      # vertical R and C

FLAGS = {"VBUS": (30.48, 177.8), "GND": (48.26, 177.8), "+3V3": (66.04, 177.8)}

# (x, y), text, size, bold  – headings sit on y, notes hang below y
TEXTS = [
    ((20.32, 27.94), "Chest device carrier PCB, XIAO MG24 Sense sockets, LiPo charger with 85 % limit, Qwiic port", 2.0, True),
    ((20.32, 45.72), "XIAO MG24 Sense (plugs into J1/J2)", 1.6, True),
    ((20.32, 48.26), "J1/J2: Samtec SLW-107-01-T-S sockets.\nD0 CHG_EN · D1 USB_SENSE · D2/A2 VSENSE\nD3 LED · D4 SDA · D5 SCL\nNever connect the XIAO BAT pads.", 1.27, False),
    ((83.82, 45.72), "Charger – 1000 V / R1 = 67 mA, 4.20 V", 1.6, True),
    ((83.82, 48.26), "85 % limit: Q1 on = PROG via R1 to GND = charging.\nQ1 off (CHG_EN low) = PROG floats = charger off.\nR2 keeps charging on while the GPIO is high-Z.", 1.27, False),
    ((182.88, 45.72), "Battery, power switch, diode to 5V", 1.6, True),
    ((182.88, 48.26), "J3: battery pads, pad 1 = red wire (+).\nSW1 is after the charger: the cell charges when SW1 is off.\nD2 blocks when USB is in.", 1.27, False),
    ((182.88, 99.06), "Sense dividers and charge LED", 1.6, True),
    ((182.88, 101.6), "VSENSE = VBAT/2 (before SW1) · USB_SENSE = VBUS/2", 1.27, False),
    ((83.82, 139.7), "Mask cable (Qwiic: GND, 3V3, SDA, SCL)", 1.6, True),
    ((83.82, 142.24), "No pull-ups here: the Adafruit 4503 has 10 kΩ on SDA/SCL.\nRun I2C at 100 kHz.", 1.27, False),
    ((20.32, 167.64), "Power flags", 1.6, True),
]

WIRE = 2.54

def fmt(v):
    v = round(v, 4)
    return str(int(v)) if v == int(v) else repr(v)

def main():
    used = {}
    for ref, lib, name, *_ in PARTS:
        used[f"{lib}:{name}"] = (lib, name)
    used["power:PWR_FLAG"] = ("power", "PWR_FLAG")
    lib_syms = [embedded(l, n) for l, n in used.values()]
    pinmap = {k: pins(lib_symbol(*v)) for k, v in used.items()}

    body = []
    nets_seen = {}
    def label(net, x, y, ang):
        just = {0: "left bottom", 180: "right bottom", 90: "left bottom", 270: "right bottom"}[ang]
        body.append(f'\t(label {q(net)}\n\t\t(at {fmt(x)} {fmt(y)} {ang})\n\t\t(effects (font (size 1.27 1.27)) (justify {just}))\n\t\t(uuid {q(U())})\n\t)')
    def wire(x1, y1, x2, y2):
        body.append(f'\t(wire\n\t\t(pts (xy {fmt(x1)} {fmt(y1)}) (xy {fmt(x2)} {fmt(y2)}))\n\t\t(stroke (width 0) (type default))\n\t\t(uuid {q(U())})\n\t)')
    def noconn(x, y):
        body.append(f'\t(no_connect\n\t\t(at {fmt(x)} {fmt(y)})\n\t\t(uuid {q(U())})\n\t)')

    def place(ref, key, value, fp, x, y, conn, fields):
        lib_props = {p[1]: p[2] for p in find(lib_symbol(*used[key]), "property")}
        (rx, ry), (vx, vy) = FPOS.get(ref, DEFAULT_FPOS)
        if ref.startswith("#"):
            (rx, ry), (vx, vy) = (-2.54, -5.08), (-2.54, 6.35)
        props = [("Reference", ref, (x + rx, y + ry), False),
                 ("Value", value, (x + vx, y + vy), False),
                 ("Footprint", fp, (x, y), True),
                 ("Datasheet", lib_props.get("Datasheet", "~"), (x, y), True),
                 ("Description", lib_props.get("Description", ""), (x, y), True)]
        for k, v in fields.items():
            props.append((k, v, (x, y), True))
        s = [f'\t(symbol\n\t\t(lib_id {q(key)})\n\t\t(at {fmt(x)} {fmt(y)} 0)\n\t\t(unit 1)\n\t\t(exclude_from_sim no)\n\t\t(in_bom {"no" if ref.startswith("#") else "yes"})\n\t\t(on_board {"no" if ref.startswith("#") else "yes"})\n\t\t(dnp no)\n\t\t(uuid {q(U())})']
        for n, v, (px, py), hide in props:
            s.append(f'\t\t(property {q(n)} {q(v)}\n\t\t\t(at {fmt(px)} {fmt(py)} 0)\n\t\t\t(effects (font (size 1.27 1.27)){" (hide yes)" if hide else ""} (justify left))\n\t\t)')
        for (num, *_r) in pinmap[key]:
            s.append(f'\t\t(pin {q(num)} (uuid {q(U())}))')
        s.append(f'\t\t(instances\n\t\t\t(project {q(PROJECT)}\n\t\t\t\t(path {q("/" + ROOT_UUID)} (reference {q(ref)}) (unit 1))\n\t\t\t)\n\t\t)\n\t)')
        body.append("\n".join(s))
        pin_nums = {p[0] for p in pinmap[key]}
        missing = pin_nums - set(conn)
        if missing and not ref.startswith("#"):
            sys.exit(f"{ref}: pins without a net or NC: {sorted(missing)}")
        for num, nm, px, py, ang, typ in pinmap[key]:
            net = conn.get(num)
            sx, sy = x + px, y - py           # library y is up, schematic y is down
            dx, dy = {0: (-1, 0), 180: (1, 0), 90: (0, 1), 270: (0, -1)}[ang]
            if net is None:
                noconn(sx, sy); continue
            ex, ey = sx + dx * WIRE, sy + dy * WIRE
            wire(sx, sy, ex, ey)
            lang = {(-1, 0): 180, (1, 0): 0, (0, 1): 0, (0, -1): 0}[(dx, dy)]
            label(net, ex, ey, lang)
            nets_seen.setdefault(net, []).append(f"{ref}.{num}")

    for ref, lib, name, value, fp, (x, y), conn, fields in PARTS:
        place(ref, f"{lib}:{name}", value, fp, x, y, conn, fields)
    for i, (net, (x, y)) in enumerate(FLAGS.items()):
        place(f"#FLG0{i+1}", "power:PWR_FLAG", "PWR_FLAG", "", x, y, {"1": net}, {})
    for (x, y), t, size, bold in TEXTS:
        body.append(f'\t(text {q(t)}\n\t\t(exclude_from_sim no)\n\t\t(at {fmt(x)} {fmt(y)} 0)\n\t\t(effects (font (size {size} {size}){" (bold yes)" if bold else ""}) (justify left {"bottom" if bold else "top"}))\n\t\t(uuid {q(U())})\n\t)')

    for net, conns in sorted(nets_seen.items()):
        if len(conns) < 2:
            sys.exit(f"net {net} has only one connection: {conns}")

    head = f'''(kicad_sch
\t(version 20251024)
\t(generator "eeschema")
\t(generator_version "10.0")
\t(uuid {q(ROOT_UUID)})
\t(paper "A4")
\t(title_block
\t\t(title "Chest device carrier PCB for XIAO MG24 Sense")
\t\t(date "2026-12-20")
\t\t(rev "1.0")
\t\t(company "Ubiquitous Computing WS26/27 – Thomas Roth, 2412519")
\t\t(comment 1 "MCP73831-2 charger 67 mA, firmware 85 % limit via Q1, Qwiic port for the mask IMU")
\t\t(comment 2 "Based on the course battery module v1.5")
\t)
\t(lib_symbols
'''
    libtxt = "\n".join("\t\t" + dump(s, 2) for s in lib_syms)
    tail = f'''
\t)
{chr(10).join(body)}
\t(sheet_instances
\t\t(path "/" (page "1"))
\t)
\t(embedded_fonts no)
)
'''
    with open(OUT, "w") as f:
        f.write(head + libtxt + tail)
    for net, conns in sorted(nets_seen.items()):
        print(f"{net:10s} {' '.join(conns)}")

if __name__ == "__main__":
    main()
