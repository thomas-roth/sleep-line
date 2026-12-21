# sleep-line
Code, PCB &amp; CAD of  SleepLine, a diagnostic wearable to track head-to-spine alignment overnight to help pinpoint and resolve neck pain. Part of "Ubiquitous Computing" course at KIT.

## Repository layout

| Path | Content |
| --- | --- |
| `pcb/` | KiCad project of the NeckPod carrier board |
| `pcb/tools/` | Python scripts that generate the schematic and the board |
| `pcb/gerber/` | Gerber and drill files for manufacture |
| `viz/sleep-line.html` | Interactive 3D view of the PCB and enclosure. Open it in a browser. |

## PCB: NeckPod carrier

The carrier board holds a Seeed Studio XIAO in sockets. It adds a LiPo charger, a charge cut-off and a power switch.

- Board: 19 mm × 28.5 mm, 2 layers, GND plane on the bottom layer.
- USB-C end of the XIAO is at the bottom board edge.
- An antenna keep-out zone keeps copper away from the XIAO antenna.

### Main parts

| Ref | Part | Function |
| --- | --- | --- |
| J1, J2 | Samtec SLW-107-01-T-S | 1×7 sockets for the XIAO |
| U1 | Microchip MCP73831T-2ACI/OT | LiPo charger |
| R1 | 15 kΩ | Charge current (PROG) |
| Q1 | Diodes Inc. DMN3042L-7 | Charge cut-off at about 85 % (GPIO `CHG_EN`) |
| J3 | LP402025 | LiPo battery connector |
| SW1 | C&K PCM12SMTR | Power switch |

The schematic (`pcb/NeckPod_Carrier.kicad_sch`) is the source of truth for all parts and nets. A PDF export is in `pcb/NeckPod_Carrier_schematic.pdf`.

### Regenerate the design

You need KiCad 10 (`kicad-cli`) and Python 3. Run the scripts from the `pcb/` folder:

```sh
cd pcb
python3 tools/gen_sch.py   # writes NeckPod_Carrier.kicad_sch
python3 tools/gen_pcb.py   # writes NeckPod_Carrier.kicad_pcb
```

> **Warning:** `gen_pcb.py` overwrites the board and removes all tracks. The committed board was routed with Freerouting 2.6.0 (DSN export → `freerouting -mp 30` → SES import).

### Check the design

```sh
cd pcb
kicad-cli sch erc -o erc.rpt NeckPod_Carrier.kicad_sch
kicad-cli pcb drc --refill-zones --save-board --schematic-parity -o drc.rpt "$PWD/NeckPod_Carrier.kicad_pcb"
```

### Manufacture

`pcb/gerber/` holds the Gerber and drill files. Zip the folder and upload it to the board maker. The design rules in `pcb/NeckPod_Carrier.kicad_dru` follow JLCPCB.
