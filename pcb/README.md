# Chest device carrier PCB

The carrier board sits inside the SleepLine chest device and holds a Seeed Studio XIAO MG24 Sense in sockets. It adds a LiPo charger, a charge cut-off, a power switch, and a Qwiic port for the sleep-mask sensor cable.

- The board is 19 mm × 28.5 mm with 2 layers and a GND plane on the bottom layer.
- The USB-C end of the XIAO faces the bottom board edge.
- An antenna keep-out zone keeps copper away from the XIAO antenna.

## Main parts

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

[`ChestDevice_Carrier.kicad_sch`](ChestDevice_Carrier.kicad_sch) is the source of truth for all parts and nets. A PDF export is in [`ChestDevice_Carrier_schematic.pdf`](ChestDevice_Carrier_schematic.pdf).

## Regenerate the design

Install KiCad 10 (`kicad-cli`) and Python 3, then run the generator scripts from `pcb/`:

```sh
python3 tools/gen_sch.py   # writes ChestDevice_Carrier.kicad_sch
python3 tools/gen_pcb.py   # writes ChestDevice_Carrier.kicad_pcb
```

> **Warning:** `gen_pcb.py` overwrites the board and removes all tracks. See [Route the board](#route-the-board) below to re-run Freerouting afterward.

## Route the board

The board was routed with Freerouting 2.6.0. To regenerate the tracks after running `gen_pcb.py`:

1. Open [`ChestDevice_Carrier.kicad_pcb`](ChestDevice_Carrier.kicad_pcb) in KiCad PCB Editor and export `ChestDevice_Carrier.dsn` via File > Export > Specctra DSN.
2. Run Freerouting from `pcb/`:

   ```sh
   java -jar freerouting.jar -de ChestDevice_Carrier.dsn -do ChestDevice_Carrier.ses -mp 30 --gui.enabled=false
   ```

   `-de` sets the input DSN, `-do` sets the output SES, and `-mp 30` caps routing at 30 passes.
3. Back in KiCad PCB Editor, import `ChestDevice_Carrier.ses` via File > Import > Specctra Session, refill the zones (press `B`), and save the board.

The `.dsn` and `.ses` intermediates are ignored by Git.

## Check the design

Run these checks from `pcb/`:

```sh
kicad-cli sch erc -o erc.rpt ChestDevice_Carrier.kicad_sch
kicad-cli pcb drc --refill-zones --save-board --schematic-parity -o drc.rpt "$PWD/ChestDevice_Carrier.kicad_pcb"
```

## Manufacture

[`gerber/`](gerber/) holds the Gerber and drill files. Zip that folder and upload it to the board maker. The design rules in [`ChestDevice_Carrier.kicad_dru`](ChestDevice_Carrier.kicad_dru) follow JLCPCB.
