#!/usr/bin/env python3
"""Generate ChestDevice_Carrier.kicad_pcb: outline, placed footprints with nets, GND plane, antenna keep-out.

Writes the board file as text (the pcbnew Python module of KiCad 10.0.8 crashes on Python 3.14).
Placement follows viz/sleep-line.html. Model (x, z) maps to KiCad (100 + x + 11.5, 100 + z).
USB-C end of the XIAO = bottom board edge (y 114.25). Routing is not done here.
WARNING: running this script overwrites the board and removes all tracks. The routed board came from
Freerouting 2.6.0 (DSN export -> freerouting -mp 30 -> SES import).

Run from the project folder:
  python3 tools/gen_pcb.py
  kicad-cli pcb drc --refill-zones --save-board --schematic-parity -o drc.rpt "$PWD/ChestDevice_Carrier.kicad_pcb"
"""
import math, os, re, subprocess, sys, tempfile, uuid
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gen_sch import parse, dump, find, q, Sym, PARTS, lib_symbol

HERE = os.path.dirname(os.path.abspath(__file__))
PRJ = os.path.dirname(HERE)
SCH = os.path.join(PRJ, "ChestDevice_Carrier.kicad_sch")
PCB = os.path.join(PRJ, "ChestDevice_Carrier.kicad_pcb")
FPLIB = "/usr/share/kicad/footprints"
U = lambda: str(uuid.uuid4())

# board 19 x 28.5 mm, corner radius 0.9
X0, X1, Y0, Y1, RC = 90.5, 109.5, 85.75, 114.25, 0.9
EDGE_CLR = 0.35          # copper to edge, rule 0.3 mm

# ---------- netlist from the schematic ----------
net_file = os.path.join(tempfile.mkdtemp(), "n.net")
subprocess.run(["kicad-cli", "sch", "export", "netlist", "--format", "kicadsexpr", "-o", net_file, SCH],
               check=True, capture_output=True)
nt = re.sub(r"\s+", " ", open(net_file).read())
comps = {}
for m in re.finditer(r'\(comp \(ref "([^"]+)"\)(.*?)\(tstamps "([^"]+)"\)', nt):
    fp = re.search(r'\(footprint "([^"]+)"\)', m.group(2)).group(1)
    val = re.search(r'\(value "([^"]+)"\)', m.group(2)).group(1)
    comps[m.group(1)] = (fp, val, m.group(3))
pin_net = {}
for m in re.finditer(r'\(net \(code "?\d+"?\) \(name "([^"]+)"\)(.*?)(?=\(net \(code|\Z)', nt):
    for ref, pin in re.findall(r'\(ref "([^"]+)"\) \(pin "([^"]+)"\)', m.group(2)):
        pin_net[(ref, pin)] = m.group(1)
if not comps or not pin_net:
    sys.exit("netlist parse failed")

# ---------- placement: centre x, y, rotation (deg, KiCad convention) ----------
P = {
    # sockets: pin 1 at the USB end, rows 15.24 mm apart.
    # Top view with USB-C at the bottom: the D0..D6 row (J1) is on the right, the 5V/GND/3V3 row (J2) on the left.
    "J1": (107.62, 111.37, 180), "J2": (92.38, 111.37, 180),
    # charger cluster between the socket rows: 4 rows, y 98.3 ... 107.0
    "R6": (95.95, 98.3, 0), "R5": (99.65, 98.3, 0),
    "R2": (95.95, 100.6, 0), "D2": (100.5, 100.6, 0),
    "Q1": (96.0, 103.6, 90), "U1": (99.9, 103.6, 0),
    "R3": (104.6, 100.0, 90), "R4": (104.6, 103.6, 90),
    "C1": (95.95, 107.0, 0), "R1": (99.65, 107.0, 0), "C2": (103.35, 107.0, 0),
    "SW1": (100.0, None, 0),        # y: pads end EDGE_CLR above the bottom edge, actuator sticks out
    "D1": (100.6, 91.6, 0), "R7": (100.6, 89.1, 0),
    "J4": (None, 90.0, 270),        # x: pads end EDGE_CLR right of the left edge, opening faces the left edge
    "J3": (107.3, 87.6, 0),
}

def rot(x, y, a):
    """Footprint-local point to board offset, KiCad rotation (y down, positive = counter-clockwise on screen)."""
    r = math.radians(a)
    return x * math.cos(r) + y * math.sin(r), -x * math.sin(r) + y * math.cos(r)

def kv(node, key):
    f = find(node, key)
    return f[0] if f else None

def pad_extent(fp, a):
    """Bounding box of all copper pads relative to the footprint origin, after rotation a."""
    xs, ys = [], []
    for p in find(fp, "pad"):
        if "np_thru_hole" in [str(v) for v in p[1:4]]:
            continue
        at = kv(p, "at"); sz = kv(p, "size")
        px, py = float(at[1]), float(at[2]); pa = float(at[3]) if len(at) > 3 else 0
        w, h = float(sz[1]), float(sz[2])
        for cx, cy in ((-w/2, -h/2), (w/2, -h/2), (w/2, h/2), (-w/2, h/2)):
            lx, ly = rot(cx, cy, pa)
            gx, gy = rot(px + lx, py + ly, a)
            xs.append(gx); ys.append(gy)
    return min(xs), max(xs), min(ys), max(ys)

def num(v):
    v = round(v, 4)
    return Sym(str(int(v)) if v == int(v) else repr(v))

FIELDS = {}
for ref_, lib_, name_, _v, _f, _xy, _c, extra in PARTS:
    lp = {p[1]: p[2] for p in find(lib_symbol(lib_, name_), "property")}
    FIELDS[ref_] = dict(extra, Description=lp.get("Description", ""), Datasheet=lp.get("Datasheet", "~"))

def prop(name, value):
    return [Sym("property"), name, value, [Sym("at"), num(0), num(0)], [Sym("layer"), "F.Fab"], [Sym("hide"), Sym("yes")],
            [Sym("uuid"), U()], [Sym("effects"), [Sym("font"), [Sym("size"), num(1), num(1)], [Sym("thickness"), num(0.15)]]]]

def footprint(ref):
    fpid, val, uid = comps[ref]
    lib, name = fpid.split(":")
    fp = parse(open(os.path.join(FPLIB, lib + ".pretty", name + ".kicad_mod")).read())[0]
    x, y, a = P[ref]
    if ref == "SW1":
        y = (Y1 - EDGE_CLR) - pad_extent(fp, a)[3]
    if ref == "J4":
        x = (X0 + EDGE_CLR) - pad_extent(fp, a)[0]
    P[ref] = (x, y, a)
    out = [Sym("footprint"), fpid]
    for c in fp[2:]:
        if isinstance(c, list) and c[0] in ("version", "generator", "generator_version"):
            continue
        out.append(c)
        if isinstance(c, list) and c[0] == "layer":
            out.append([Sym("uuid"), U()])
            out.append([Sym("at"), num(x), num(y)] + ([num(a)] if a else []))
    for c in out:
        if not isinstance(c, list):
            continue
        if c[0] in ("property", "fp_text", "pad"):
            at = kv(c, "at")
            if at is not None:
                base = float(at[3]) if len(at) > 3 else 0.0
                ang = (base + a) % 360
                del at[3:]
                if ang:
                    at.append(num(ang))
        if c[0] == "property" and c[1] == "Reference":
            c[2] = ref
            for e in c:
                if isinstance(e, list) and e[0] == "layer":
                    e[1] = "F.Fab"
                if isinstance(e, list) and e[0] == "at":
                    e[1], e[2] = num(0), num(0)
        if c[0] == "property" and c[1] == "Value":
            c[2] = val
            if not any(isinstance(e, list) and e[0] == "hide" for e in c):
                c.insert(4, [Sym("hide"), Sym("yes")])
        if c[0] == "pad":
            n = pin_net.get((ref, str(c[1])))
            if n:
                c.append([Sym("net"), n])
            c.append([Sym("uuid"), U()])
    fields = dict(FIELDS.get(ref, {}))
    for c in out:
        if isinstance(c, list) and c[0] == "property" and c[1] in fields:
            c[2] = fields.pop(c[1])
    last = max(k for k, c in enumerate(out) if isinstance(c, list) and c[0] == "property")
    out[last + 1:last + 1] = [prop(k, v) for k, v in fields.items()]
    # link to the schematic symbol
    i = next(k for k, c in enumerate(out) if isinstance(c, list) and c[0] == "at") + 1
    out[i:i] = [[Sym("path"), "/" + uid], [Sym("sheetname"), "/"], [Sym("sheetfile"), "ChestDevice_Carrier.kicad_sch"]]
    return out

items = [footprint(ref) for ref in sorted(comps)]

def xy(x, y):
    return f"(xy {num(x)} {num(y)})"

gr = []
def line(a, b):
    gr.append(f'(gr_line (start {num(a[0])} {num(a[1])}) (end {num(b[0])} {num(b[1])}) (stroke (width 0.1) (type default)) (layer "Edge.Cuts") (uuid "{U()}"))')
def arc(s, m, e):
    gr.append(f'(gr_arc (start {num(s[0])} {num(s[1])}) (mid {num(m[0])} {num(m[1])}) (end {num(e[0])} {num(e[1])}) (stroke (width 0.1) (type default)) (layer "Edge.Cuts") (uuid "{U()}"))')
k = RC * (1 - math.sqrt(0.5))
line((X0 + RC, Y0), (X1 - RC, Y0)); arc((X1 - RC, Y0), (X1 - k, Y0 + k), (X1, Y0 + RC))
line((X1, Y0 + RC), (X1, Y1 - RC)); arc((X1, Y1 - RC), (X1 - k, Y1 - k), (X1 - RC, Y1))
line((X1 - RC, Y1), (X0 + RC, Y1)); arc((X0 + RC, Y1), (X0 + k, Y1 - k), (X0, Y1 - RC))
line((X0, Y1 - RC), (X0, Y0 + RC)); arc((X0, Y0 + RC), (X0 + k, Y0 + k), (X0 + RC, Y0))

def text(s, x, y, layer, size=1.0, mirror=False):
    j = " (justify mirror)" if mirror else ""
    gr.append(f'(gr_text {q(s)} (at {num(x)} {num(y)}) (layer "{layer}") (uuid "{U()}") (effects (font (size {size} {size}) (thickness 0.15)){j}))')

# bottom silkscreen: name field (course rule); top silkscreen is full
text("Thomas Roth", 98.2, 87.3, "B.SilkS", mirror=True)     # free strip behind the XIAO, clear of bottom tracks
text("2412519  v1.0", 98.2, 89.0, "B.SilkS", mirror=True)
text("+", P["J3"][0] - 1.8, P["J3"][1], "F.SilkS")

zones = []
# GND plane on the bottom
zones.append(f'''(zone (net "GND") (layer "B.Cu") (uuid "{U()}") (name "GND_bottom") (hatch edge 0.5)
  (connect_pads (clearance 0.3)) (min_thickness 0.25) (filled_areas_thickness no)
  (fill yes (thermal_gap 0.5) (thermal_bridge_width 0.5))
  (polygon (pts {xy(X0, Y0)} {xy(X1, Y0)} {xy(X1, Y1)} {xy(X0, Y1)})))''')
# XIAO antenna end: last 3.6 mm of the XIAO (end opposite USB-C). No pour, no vias. Tracks must cross here
# to reach J3, J4 and D1 behind the XIAO: keep them few and short.
zones.append(f'''(zone (net "") (layers "F.Cu" "B.Cu") (uuid "{U()}") (name "XIAO antenna keep-out") (hatch edge 0.5)
  (connect_pads (clearance 0)) (min_thickness 0.25) (filled_areas_thickness no)
  (keepout (tracks allowed) (vias not_allowed) (pads allowed) (copperpour not_allowed) (footprints allowed))
  (fill (thermal_gap 0.5) (thermal_bridge_width 0.5))
  (polygon (pts {xy(X0, 93.25)} {xy(X1, 93.25)} {xy(X1, 96.85)} {xy(X0, 96.85)})))''')

HEADER = '''(kicad_pcb
\t(version 20260206)
\t(generator "pcbnew")
\t(generator_version "10.0")
\t(general (thickness 1.6) (legacy_teardrops no))
\t(paper "A4")
\t(title_block (title "Chest device carrier PCB") (date "2026-12-20") (rev "1.0") (company "Ubiquitous Computing WS26/27"))
\t(layers
\t\t(0 "F.Cu" signal) (2 "B.Cu" signal)
\t\t(9 "F.Adhes" user "F.Adhesive") (11 "B.Adhes" user "B.Adhesive")
\t\t(13 "F.Paste" user) (15 "B.Paste" user)
\t\t(5 "F.SilkS" user "F.Silkscreen") (7 "B.SilkS" user "B.Silkscreen")
\t\t(1 "F.Mask" user) (3 "B.Mask" user)
\t\t(17 "Dwgs.User" user "User.Drawings") (19 "Cmts.User" user "User.Comments")
\t\t(21 "Eco1.User" user "User.Eco1") (23 "Eco2.User" user "User.Eco2")
\t\t(25 "Edge.Cuts" user) (27 "Margin" user)
\t\t(31 "F.CrtYd" user "F.Courtyard") (29 "B.CrtYd" user "B.Courtyard")
\t\t(35 "F.Fab" user) (33 "B.Fab" user)
\t)
\t(setup (pad_to_mask_clearance 0) (allow_soldermask_bridges_in_footprints no))
'''
with open(PCB, "w") as f:
    f.write(HEADER)
    for it in items:
        f.write("\t" + dump(it, 1) + "\n")
    for g in gr + zones:
        f.write("\t" + g + "\n")
    f.write("\t(embedded_fonts no)\n)\n")

for ref in sorted(P):
    x, y, a = P[ref]
    print(f"{ref:4s} {x:7.2f} {y:7.2f} {a:4.0f}")
