# Mini Signals

Drawing tools for UK traffic signal design, for the [CADCraft](https://github.com/storytold/cadcraft) CAD program.

Mini Signals adds a ribbon of buttons to CADCraft. Each button places a symbol, a road marking or a sign at the right size and on the right layer, or builds the tables, schedules and checks that go on a signal drawing. It started as an add-on for AutoCAD, and has been rewritten for CADCraft, so AutoCAD is not needed.

![The Mini Signals ribbon](docs/ribbon.png)

## What it does

- **Signals:** poles, primary, secondary and high-level heads, pedestrian and cycle signals, wig-wags, hoods and louvres, box signs, pole numbers, phase letters, push buttons, detectors, controllers and lamp columns. Signal visibility cones.
- **Swept paths:** a basic low-speed check that a car, bus, refuse vehicle, rigid HGV or articulated HGV fits a turn. You click the points it drives through, and it draws the wheel and body tracks, with the vehicle sizes set in Settings.
- **Lining:** lane, centre, warning and edge lines to the Traffic Signs Manual, with lane arrows, give-way triangles and cycle symbols. Yellow and red lines trimmed back to a point, or cut with a gap. Advanced stop lines that follow the kerb, bus stops and speed limit roundels.
- **Ducts and loops:** 1- to 9-way ducts, chambers and pole boxes; chevron, rectangular, MOVA and butterfly loops, with loops placed automatically in every lane at set distances from the stop line, following the kerb. The distances can be set for each group.
- **Crossings:** signal, zebra and complete crossings, zig-zags, studs, dropped kerbs and tactile paving, following straight or curved kerbs.
- **Staging:** staging arrows and stop symbols, stage boxes, a stage diagram drawn from the Traffic Model, and intergreens worked out from each phase's path (Traffic Signs Manual chapter 6).
- **Tables and schedules:** a key, an equipment schedule, phase and head tables, cable and chamber schedules, a loop table and an intergreen matrix, all read from the drawing and exported to CSV. Quantities and Cost measures the equipment, ducts, cables, road markings, kerbs and signs, and prices them with your own rates. A drawing check lists problems, such as heads with no pole or a pole number used twice.
- **Traffic Model:** build a signal junction model on top of the drawing, to scale, with picture buttons: arms, lanes, flares, turns, crossings, zones and flows. It works out intergreens, suggests stages, finds good timings, and gives capacity, queues and delay for the AM, PM and off peaks, with linked junctions, phase delays, a PDF report and an animation of the traffic that can be saved as a video, or driven through in 3D from the driver's eye, with checks that drivers can see the signals. It opens in its own window from the Tables and Schedules tab. The button beside it, Traffic Model Layers, turns the model's layers off and on. See [TrafficModel/README.md](TrafficModel/README.md).
- **Controller Forms:** fills in a copy of the ITS1827E controller specification from the drawing and its Traffic Model: site details, layout, stage diagrams, phases, conflicts, intergreens, delays, greens, detectors, timing plans and pedestrian times, or just one form again after a change, with a list of what to check and what is left. Each council's usual values can be kept as a set. The forms themselves are not included. See [ControllerForms/README.md](ControllerForms/README.md).
- **Signs:** traffic management, general, temporary and advisory signs.
- **Sign Builder:** custom direction signs to TSRGD 2016 Schedule 12, laid out and checked to the Traffic Signs Manual chapter 7 as you type: flag, stack, lane, map-type (junctions, roundabouts, mini and double roundabouts, grade separated exits), route confirmatory and gantry signs, blue motorway signs with the Motorway alphabet, and yellow diversion signs.
- **Street Works:** layouts from *Safety at Street Works and Road Works* (2013) and the ARTSM portable signals guidance, drawn along a kerb with their cones, barriers, signs and signals: give and take, priority signs, portable signals, Stop/Go boards, dual carriageway lane closures, shuttle works, pedestrian crossings and footway works.
- **Base map:** for a new drawing with no base, draws the streets around a postcode or grid reference: buildings, walls, trees and more from OpenStreetMap, with kerbs and footways estimated from the road centre lines. It is not a survey, so don't set out from it.
- **Drawing frames:** A4 to A0 title blocks, landscape and portrait, with layouts made for you.

The [user manual](User%20Manual/Mini%20Signals%20User%20Manual.pdf) covers every button.

## Pictures

![Traffic driving through a sample junction in the Traffic Model](TrafficModel/docs/simulation.gif)

The Traffic Model playing a sample junction, at three times real speed

| | |
|---|---|
| ![A bus turning left, with its swept path](docs/swept-path.png) | ![A signal junction with poles, heads, pole numbers and phase letters](docs/junction.png) |
| A bus turning left: its swept path over a 10 m kerb radius | A junction with poles, heads, pole numbers and phase letters |
| ![Direction signs made by the Sign Builder](docs/sign-builder-types.png) | ![Map-type direction signs made by the Sign Builder](docs/sign-builder-maps.png) |
| Sign Builder: flag, stack, lane, confirmatory, gantry and diversion signs | Sign Builder: map-type signs for junctions and roundabouts |
| ![Motorway signs made by the Sign Builder](docs/sign-builder-motorway.png) | ![A signal crossing on a bend, its zig-zags following both kerbs](docs/crossing-curved.png) |
| Sign Builder: motorway signs | Complete Crossing on a bend, following both kerbs |
| ![2-way shuttle works under portable signals](docs/shuttle-works.png) | ![Works across the footway with a walkway in the carriageway](docs/footway-works.png) |
| Street Works: 2-way shuttle works under portable signals, with the clearance distance | Street Works: a footway closure with a walkway in the carriageway |
| ![Signs on the Traffic Management and Signs General tabs](docs/signs.png) | ![An advanced stop line with a cycle lane](docs/advanced-stop-line.png) |
| Signals Ahead with plates, and Changes Ahead signs | An advanced stop line with a nearside cycle lane |
| ![Detector loops placed along a curved kerb](docs/loops.png) | ![Ducts between labelled chambers](docs/ducts.png) |
| Loops placed in two lanes along a curved kerb | Ducts between labelled chambers |
| ![The Traffic Model's signals window](TrafficModel/docs/signals.png) | ![A junction model drawn to scale](TrafficModel/docs/junction.png) |
| Traffic Model: stages, timings and results | Traffic Model: lanes, turns and flows drawn to scale |

## What you need

- [CADCraft](https://github.com/storytold/cadcraft) 0.21 or later, on Linux or Windows.
- Python 3. On Windows, install it from python.org and tick "Add python.exe to PATH". `pip install pillow` is optional and gives smoother thumbnails.
- For the Sign Builder: the **Transport Medium** and **Transport Heavy** fonts. They are not included and Mini Signals cannot install them; without them signs are lettered in Arial, with the right spacing but the wrong letter shapes. See step 4 below.

## Getting started

1. Download this repository (the green **Code** button, then **Download ZIP**), or clone it:

   ```
   git clone https://github.com/StuDkn/MiniSignals.git
   ```

2. Start the ribbon: `start_Linux.sh` on Linux, or double-click `start_windows.bat` on Windows.
3. Press **Start CADCraft** on the ribbon's ☰ menu. The first time, use **Location...** on the same menu to show it where CADCraft is.
4. Install the sign fonts. Download `transportmedium.zip` and `transportheavy.zip` from [roads.org.uk/fonts](https://www.roads.org.uk/fonts) and unzip them. The fonts are Crown copyright under the Open Government Licence v1.0, and the site offers them for private, non-commercial use: check that your use is covered.
   - **Windows:** right-click each `.ttf` file and choose **Install**.
   - **Linux:** copy both `.ttf` files to `~/.local/share/fonts`, then run `fc-cache -f`.

   Keep the file names as they are, then close the ribbon and start it again.

The folder can go anywhere; nothing in it uses a fixed path. [CADCraft/README.md](CADCraft/README.md) has the full details, including using the commands without the ribbon.

## Folders

| Folder | What is in it |
|---|---|
| `CADCraft` | The commands (`MiniSignals.lsp`), the ribbon (`MiniSignalsRibbon.py`) and its settings |
| `TrafficModel` | The Traffic Model, which the ribbon opens in its own window |
| `ControllerForms` | Controller Forms, which the ribbon opens in its own window |
| `Shared` | The window for opening and saving files, and the keyboard, used by every program |
| `CADCraft/Blocks`, `Icons`, `LineTypes` | The symbols, the ribbon's button pictures and the line types |
| `Frames`, `Drawings` | The drawing frames and the drawing template |
| `StandardDetails` | Standard detail drawings: controller bases, loop boxes and loops |
| `User Manual` | The manual, in Word and PDF |

## Licence

Mini Signals is free software: you can share and change it under the terms of the [GNU General Public License](LICENSE), version 3 or any later version. It comes with no warranty. Check every drawing against the current standards before you use it.

Copyright © 2026 StuDkn
