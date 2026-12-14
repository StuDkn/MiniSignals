# Mini Signals

Drawing tools for UK traffic signal design, for the [CADCraft](https://github.com/storytold/cadcraft) CAD program.

Mini Signals adds a ribbon of buttons to CADCraft. Each button places a symbol, a road marking or a sign at the right size and on the right layer, or builds the tables, schedules and checks that go on a signal drawing. It started as an add-on for AutoCAD, and has been rewritten for CADCraft, so AutoCAD is not needed.

![The Mini Signals ribbon](docs/ribbon.png)

## What it does

- **Signals:** poles, primary, secondary and high-level heads, pedestrian and cycle signals, wig-wags, hoods and louvres, box signs, pole numbers, phase letters, push buttons, detectors and controllers. Signal visibility cones and swept paths.
- **Lining:** lane, centre, warning and edge lines to the Traffic Signs Manual, with lane arrows, give-way triangles and cycle symbols. Yellow and red lines trimmed back to a point, or cut with a gap.
- **Ducts and loops:** 1- to 9-way ducts, chambers and pole boxes; chevron, rectangular, MOVA and butterfly loops, with loops placed automatically in every lane at set distances from the stop line, following the kerb.
- **Crossings:** signal, zebra and complete crossings, zig-zags, studs, dropped kerbs and tactile paving.
- **Staging:** staging arrows and stop symbols, stage boxes, and intergreens worked out from each phase's path (Traffic Signs Manual chapter 6).
- **Tables and schedules:** a key, an equipment schedule, phase and head tables, cable and chamber schedules and an intergreen matrix, all read from the drawing and exported to CSV. A drawing check lists problems, such as heads with no pole or a pole number used twice.
- **Capacity check:** Webster's method from the drawing's phases and intergreens, with RR67 saturation flows, opposed right turns, pedestrian crossing times, phase delays, a staging diagram and a cycle time graph, saved as a PDF report.
- **Signs:** traffic management, general, temporary and advisory signs.
- **Drawing frames:** A4 to A0 title blocks, landscape and portrait, with layouts made for you.

The [user manual](User%20Manual/Mini%20Signals%20User%20Manual.pdf) covers every button.

## What you need

- [CADCraft](https://github.com/storytold/cadcraft) 0.21 or later, on Linux or Windows.
- Python 3. On Windows, install it from python.org and tick "Add python.exe to PATH". `pip install pillow` is optional and gives smoother thumbnails.

## Getting started

1. Download this repository (the green **Code** button, then **Download ZIP**), or clone it:

   ```
   git clone https://github.com/StuDkn/MiniSignals.git
   ```

2. Start the ribbon: `start_Linux.sh` on Linux, or double-click `start_windows.bat` on Windows.
3. Press **Start CADCraft** on the ribbon's ☰ menu. The first time, use **Location...** on the same menu to show it where CADCraft is.

The folder can go anywhere; nothing in it uses a fixed path. [CADCraft/README.md](CADCraft/README.md) has the full details, including using the commands without the ribbon.

## Folders

| Folder | What is in it |
|---|---|
| `CADCraft` | The commands (`MiniSignals.lsp`), the ribbon (`MiniSignalsRibbon.py`) and its settings |
| `Blocks`, `Icons`, `LineTypes` | The symbols, the ribbon's button pictures and the line types |
| `Frames`, `Drawings` | The drawing frames and the drawing template |
| `StandardDetails` | Standard detail drawings: controller bases, loop boxes and loops |
| `User Manual` | The manual, in Word and PDF |

## Licence

Mini Signals is free software: you can share and change it under the terms of the [GNU General Public License](LICENSE), version 3 or any later version. It comes with no warranty. Check every drawing against the current standards before you use it.

Copyright © 2026 StuDkn
