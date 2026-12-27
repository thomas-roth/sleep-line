# sleep-line
Code, PCB & CAD for SleepLine: a one-night diagnostic wearable that measures head-to-upper-trunk orientation to show actual sleep positions and inform pillow fitting. Built for the "Ubiquitous Computing" course at KIT.

![3D render of SleepLine with the chest device on its strap, the sleep mask sensor, and the connecting cable](viz/sleep-line_preview.png)

## Repository layout

```text
📁 sleep-line/
├── 📁 firmware/
│   ├── 📄 README.md                         Firmware overview
│   └── 📁 sleep-line_test/                  Bring-up flashing and test guide
│       ├── 📄 README.md
│       └── 📄 sleep-line_test.ino
├── 📁 pcb/
│   ├── 📄 README.md                         Chest device carrier PCB guide
│   ├── 📄 ChestDevice_Carrier.kicad_*       KiCad project, schematic, board, and design rules
│   ├── 📄 ChestDevice_Carrier.step          Exported 3D board model (mm) for enclosure CAD
│   ├── 📄 ChestDevice_Carrier-outline.dxf   Edge.Cuts DXF outline (mm) for enclosure CAD
│   ├── 📄 ChestDevice_Carrier_schematic.pdf Schematic PDF export
│   ├── 📁 gerber/                           Gerber and drill files for manufacture
│   └── 📁 tools/
│       ├── 📄 gen_sch.py                    Generates the KiCad schematic
│       └── 📄 gen_pcb.py                    Generates the unrouted KiCad board
├── 📁 viz/
│   ├── 📄 sleep-line.html                   Interactive 3D view of the PCB and enclosure
│   └── 📄 sleep-line_preview.png            Hero render shown above
└── 📄 README.md
```

See [`firmware/README.md`](firmware/README.md) for a firmware overview.

See [`pcb/README.md`](pcb/README.md) for the chest device carrier PCB.
