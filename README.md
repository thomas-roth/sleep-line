# sleep-line
Code, PCB & CAD for SleepLine, a one-night diagnostic wearable that measures head-to-upper-trunk orientation to show actual sleep positions and inform pillow fitting. Part of the "Ubiquitous Computing" course at KIT.

## Repository layout

| Path | Content |
| --- | --- |
| `firmware/sleepline_step4/` | Step 4 XIAO MG24 Sense bring-up firmware (LED heartbeat, built-in IMU, Serial Plotter, BLE); see [`firmware/README.md`](firmware/README.md) for flashing and verification |
| `pcb/` | KiCad project of the NeckPod carrier board |
| `pcb/NeckPod_Carrier.step`, `pcb/NeckPod_Carrier-outline.dxf` | Exported 3D board STEP and `Edge.Cuts` DXF outline (mm) for Step 7 enclosure CAD |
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
| D2 | Diodes Inc. 1N5819HW-7-F | Schottky diode, battery to XIAO 5V |
| D1 | Kingbright APT2012SECK | Status/charge LED on D3 with 1 kΩ R7 |
| J3 | LP402025JU | 2-pin LiPo battery solder pads (pad 1 = +VBAT, pad 2 = GND) |
| J4 | JST SM04B-SRSS-TB(LF)(SN) | 4-pin Qwiic socket for sleep-mask IMU |
| SW1 | C&K PCM12SMTR | Power switch |

The schematic (`pcb/NeckPod_Carrier.kicad_sch`) is the source of truth for all parts and nets. A PDF export is in `pcb/NeckPod_Carrier_schematic.pdf`.

### Regenerate the design

You need KiCad 10 (`kicad-cli`) and Python 3. Run the scripts from the `pcb/` folder:

```sh
cd pcb
python3 tools/gen_sch.py   # writes NeckPod_Carrier.kicad_sch
python3 tools/gen_pcb.py   # writes NeckPod_Carrier.kicad_pcb
```

> **Warning:** `gen_pcb.py` overwrites the board and removes all tracks. The committed board was routed with Freerouting 2.6.0 (DSN export, then `freerouting -mp 30`, then SES import).

### Check the design

```sh
cd pcb
kicad-cli sch erc -o erc.rpt NeckPod_Carrier.kicad_sch
kicad-cli pcb drc --refill-zones --save-board --schematic-parity -o drc.rpt "$PWD/NeckPod_Carrier.kicad_pcb"
```

### Manufacture

`pcb/gerber/` holds the Gerber and drill files. Zip the folder and upload it to the board maker. The design rules in `pcb/NeckPod_Carrier.kicad_dru` follow JLCPCB.
