# Mini Signals for CADCraft

Mini Signals for CADCraft, ported from the old AutoCAD add-on (its Lisp routines and MiniSignalVBA.dll
are rewritten in `MiniSignals.lsp`; AutoCAD is not needed).

## Start

The `Mini_Signals` folder can be put anywhere: nothing in it uses a fixed path. Everything
is found from where the ribbon sits inside the folder.

1. Run `./start_Linux.sh` in the `Mini_Signals` folder.
2. If CADCraft isn't running, press **Start CADCraft** (it starts it with `--control 7979`).
   **Location...** sets which CADCraft program to start; it is saved in `ribbon_settings.json`
   (relative to the folder when CADCraft is inside it). A CADCraft kept in a subfolder of
   `Mini_Signals` (for example `Mini_Signals/CADCraft-App/`) is found without setting anything.

**Drawing units:** while the ribbon is open it checks the units of the drawing on show, when CADCraft
starts and when a drawing is opened, made or switched to. If they are not set, or are not metric (CADCraft's own
blank drawing is in inches), a window offers **Metres**, **Millimetres** or **Leave as it is**. What is already
drawn is not scaled. Settings, Other, **Units Not Set or Not Metric** turns the check off.

The ribbon loads `MiniSignals.lsp` into the current drawing the first time a button is
pressed, and creates the `Mini_Signals_Arial` text style. To use the commands without the
ribbon, load the Lisp yourself and type the command names (Mpri, M4-2, Msll, KeyBuild, ...):

    (setq *MS-ROOT* "<where you put it>/Mini_Signals/")
    (load (strcat *MS-ROOT* "CADCraft/MiniSignals.lsp"))

CADCraft's Lisp cannot tell where a loaded file lives, so `*MS-ROOT*` must be set first
(the ribbon sets it for you).

## Windows

1. Install Python 3 from python.org (tick "Add python.exe to PATH"), then (optional, for smoother thumbnails) `pip install pillow`.
2. Double-click `start_windows.bat` in the `Mini_Signals` folder (or `Mini Signals Ribbon.pyw` in the `CADCraft` folder).
3. Press **Start CADCraft**. If it can't find CADCraft, use **Location...** to pick `cadcraft.exe`.
   The ribbon uses the `cadcraft-cli.exe` in the same folder.

Without the ribbon, type the two lines above in CADCraft's command line without spaces
(a space ends command line input), for example `(setq*MS-ROOT*"D:/Mini_Signals/")`.

## Lamp columns

**Lamp Column** (`MLAMP`, Signals tab, beside the railing) places a generic street lighting column: post top (4, 5 and 6 m), single arm (6, 8, 10 and 12 m),
double arm (8, 10 and 12 m), curved arm (8 and 10 m), 5 m heritage and 20 m high mast. Pick where it stands, then the way its arm points. They are drawn
at true size on a layer of their own, `MS_Lamp_Columns` (**Settings, Signals**), and are counted under street furniture in the equipment schedule, the quantities and
the key. A signal head fixed to one counts as having a pole. They stand in the 3D drive at their own height. The sizes are typical ones, not any maker's;
`Tools/make_lamps.py` draws them.

## Urban 64

The Urban 64 tab, next to Signals, is for portable signals that stand on concrete blocks and are joined by overhead cables.

| Button | Command | What it does |
|---|---|---|
| Urban 64 Pole | `U64Pole` | A yellow concrete block, 1 m x 1 m, with a 7 m pole in its middle |
| Pole with Primary / Secondary Head | `U64Pri`, `U64Sec` | The block and pole with a signal head, placed together |
| Urban 64 Controller | `U64Cont` | The controller's cabinet, with its door open at the front. It has no block or pole: stand it by the first pole |
| Link All Poles | `U64LinkAll` | Joins the controller to the pole nearest to it, and every pole to the others, with a power and a data cable, by the shortest cables that will do it. It says so if the controller is more than 5 m from that pole, as its cables run along the ground. Cables already there are kept. After adding or moving poles press it again: cables left with an end at no pole are taken away and the gaps filled |
| Power and Data Cables | `U64Link` | Pick poles one after another to join them with both cables; Enter finishes |
| Power Cable, Data Cable | `U64Power`, `U64Data` | The same with one kind of cable |

The second row has the heads, louvres, box sign, push button, detector, bracket, numbers, letters and visibility of the Signals tab. They work
the same, but from this tab they go on Urban 64 layers, grouped like those of the Signals tab: `MS_Urban64_Signals` for all the signal equipment (poles,
controller, heads, push buttons, detectors and the rest), then `MS_Urban64_PhaseLetters`, `MS_Urban64_PoleNumbers`, `MS_Urban64_Visibility`,
`MS_Urban64_Power` and `MS_Urban64_Data`. (Their commands are the usual ones with `U64` in front, such as `U64Mpri`.) A louvre, box sign or second head
goes on the layer of the head it is fixed to. **Settings, Urban 64** has the name and colour of every layer; all start as magenta (6), but for the
cables: orange (30) for power and blue (150) for data. What was drawn before a change there stays on its old layer. The poles, controller and metres of each cable are in the Urban 64 tables (see Tables and schedules) and the key. The cable and chamber schedule leaves these poles out, as they have no ducts. Cable lengths are measured flat on
the plan, with nothing added for sag or for the drop down the poles. The controller's cabinet is drawn 0.8 m x 0.45 m, which is not a
maker's size: check it, and the cable runs, with the supplier. `Tools/make_urban64.py` draws the blocks and the buttons.

## Crossings

The Crossings tab, with dimensions and limits from the Traffic Signs Manual chapter 6:

| Button | Command | What it does |
|---|---|---|
| Signal Crossing | `MSCrossing` | Studs, stop lines and widths of a pedestrian, Toucan, equestrian or parallel (Pegasus) crossing. Add zig-zags, tactile paving and signals with their own buttons. A window of pictures sets the kind, the road and stop lines, the widths and the dimensions, then you pick the points |
| Complete Crossing | `MSFullCrossing` | Everything Signal Crossing draws, with zig-zags, blister paving and dropped kerbs at both kerbs, all following the kerbs when you select them. Signals and push buttons are added with their own buttons. A window of pictures sets the kind, road, widths, zig-zags, blister paving, dropped kerbs and dimensions, then you pick the points |
| Zebra Crossing | `MSZebra` | Stripes fitted to the road width, give way lines, zig-zags, a yellow globe at each end, blister paving and dropped kerbs, all following the kerbs when you select them. Only the white stripes are drawn. Stripe width, road studs and the globe's layer and colour are in Settings. A window of pictures sets the width, road and give way lines, zig-zags, blister paving, dropped kerbs and dimensions, then you pick the points |
| Zig-Zags | `MSZigZag` | One line of zig-zags that follows a kerb or the centre line of the road, straight or curved (a line, arc, circle, polyline or spline), drawn the same way as the crossings; on a centre line they are centred on it, and **Flip** sets which side the first mark starts on. A window of pictures sets the position, the terminal lines (far end only, or both ends) and the number of marks (fitted to the length picked, or 2 to 18). Then select the kerb or centre line and pick the start and the end (and, beside a kerb, the road side). The same window sets **Draw as** separate lines or one block; the choice is kept and the complete and zebra crossings use it too |
| Crossing Studs | `Mstds` | A row of crossing studs centred between two points |
| Detection Zone | `MSDetectZone` | Kerbside or on-crossing zone (the manual gives no sizes: follow the detector maker) |
| Dropped Kerb | `MSDropKerb` | Lowered kerb, droppers and footway ramp |
| Tactile Paving | `TactileStraight2`, `TactileStraight3`, `TactilePaving` | Blister paving: a strip two or three slabs deep, or an L shape with a stem to the back of the footway |
| Crossing Width | `MSCrossingDim` | A dimension, checked against the limits for the crossing type |

**Following the kerbs.** Signal Crossing, Complete Crossing and Zebra Crossing first ask for the kerb at each side of
the road: a line, arc, circle, polyline or spline, straight or curved. Press Enter at the second when it is parallel to
the first, or at the first for straight kerbs square to the crossing. The studs and stop lines stay straight and
parallel and end on the kerbs; the zig-zags, terminal lines, dropped kerbs and blister paving run along them, and the
centre zig-zags keep their place between them. Each mark stays 2 m long, so on a bend the lines do not end level with
each other. Past the end of a kerb line the zig-zags carry on straight, and the command line says so.

Cycle, tram and bus heads are types of the primary and secondary head; equestrian signals are
types of the pedestrian signal. `Tools/make_crossing_blocks.py` draws them. There is no
prescribed bus signal, so the BUS head is only a label for the drawing.

## Advanced stop lines

**Advanced Stop Line** (`MSASL`, Lining tab) draws an advanced stop line for cyclists (TSM chapter 6,
12.14). Its window has a picture of each approach: a nearside cycle lane (diagram 1001.2), a central
cycle lane, a gate (1001.2A) or neither (1001.2B). Set the distance between the stop lines (4 to
7.5 m), the stop line width (200 or 300 mm), the lane or gate width, the lane length, an advisory or
mandatory lane, coloured surfacing (none, green or red) and the line along the centre of the road;
it starts from the Settings values and remembers your last choices. Then select the nearside kerb
(a line or polyline, curved or straight; press Enter for a straight kerb) and pick the front stop
line at the nearside kerb and at the centre line (and, for a central lane, its middle). With a kerb
selected, the stop lines are square to it and the cycle lane, centre line, gate and surfacing follow
its curve, at their distances out from it. With Pick type
from pictures turned off in the ☰ menu it asks on the command line as before.

## Trimming yellow and red lines

**Trim Lines** (`MSLineTrim`, Lining tab, after Double Red Lines) cuts double or single yellow
lines, or double red lines, back to a point: pick on or between the lines where they are to end,
then a point on the part to remove. That part goes with its old end bar, and a new end bar is
drawn across the cut. Type `G` to cut a gap instead, picking its start and end; both new ends get
a bar. A double line is cut as a pair, and its bar runs 0.15 m past the kerb-side line and 0.05 m
past the other, found from the bar already on an end, as `Mdyw`, `Msyw` and `Mdrl` draw them.
It handles straight and curved (arc) polylines itself, as CADCraft's TRIM cannot be driven from
Lisp. One `U` undoes the command.

## Repeat Last Command

CADCraft's own Enter to repeat does not work for Mini Signals commands. The **Repeat Last Command** button, under Rotate Block
below the menu, runs the last one again with the same type and choices, without opening its window. Rest the mouse on it to see
what it will run. It repeats commands started from the ribbon, and signs inserted from the Sign Builder; buttons that only open
a window do not count, nor do commands typed into CADCraft.

## Speed limit roundels

**Speed Limit Roundel** (`Mspeed`, Lining tab, after Cycle SLOW) inserts the maximum speed limit
marking on the road, TSRGD 2016 Schedule 10 Part 2 item 9, diagram 1065: a white elliptical ring
1500 mm wide around the speed, in either size the diagram gives, 4300 mm long with 1600 mm numerals
or 7500 mm long with 2800 mm numerals. The numerals may be varied, so the types are 10, 15, 20, 30,
40, 50, 60 and 70 mph at each size. Like the other road marking blocks it is placed at the bottom
middle, with the direction of travel up the block. Where it shows the start of a limit it must go
with an upright speed limit sign (Schedule 10 Part 4 paragraph 5). The blocks are made by
`Tools/make_markings.py`.

## Bus stops

The bus stop clearway marking, TSRGD 2016 Schedule 7 Part 4 item 9, diagram 1025.1, in yellow:
a continuous 200 mm line along the kerb, a broken 100 mm outer line (1 m marks, 1 m gaps), broken
100 mm end lines from the kerb to the outer line (1 m marks, gaps of 1.25 m at most) with a corner
1 m each way, and BUS STOP in 1600 mm letters reading out from the kerb, the words 1 m apart.

**Bus Stop** (`MSBusStop`, Lining tab, after Trim Lines) draws the whole marking along a kerb.
Select the kerb (a line, an arc or a polyline, straight or curved; press Enter to draw one), pick
the two ends of the bus stop on the kerb and a point in the carriageway beside it. Then give the
width of the bay out from the kerb (3 m by default; 2.7 m on a narrow road), `Stop` or `Stand`
(Part 5 paragraph 9), and whether it is on a red route where taxis may not stop, which makes the
kerb line red (paragraph 12). Every line follows the kerb, the end lines are square to it and the
outer line's marks are spaced to fit its length. The legend is a block, `Mbusstop` (types Stop
and Stand, made by `Tools/make_markings.py`), put across the middle of the bay in the yellow lines
colour and narrowed across the bay if needed to keep it clear of the outer line. A bus stop needs at least 6 m of kerb.

The parts, for drawing by points (in a lay-by, for example, where the end lines may be left off,
Part 5 paragraph 7):

- **Bus Stop Kerb Line** (`MBusKerbLine`): the 200 mm kerb line through the points picked, yellow or red.
- **Bus Stop Outer Line** (`MBusOuterLine`): the broken outer line, as the other lining lines.
- **Bus Stop End Line** (`MBusEndLine`): pick the kerb end, the outer corner and a point along the
  outer line into the bay; draws the broken end line and the 1 m corner.
- **BUS STOP Legend** (`MBusLegend`): `Stop` or `Stand`, then the middle of the legend at the kerb
  and the outer line opposite.

## Staging

**Arrows to Stop** (`MSStageStop`, Staging tab) changes green staging arrows to red stop symbols
where they stand, for a movement held in the next stage: the traffic arrows (`GA0` to `GA5`) become
the T (`STP2`) and the pedestrian arrow (`GA6`) the I (`STP1`), at the same point, angle, size and
layer. Arrows selected before the button is pressed are all changed; otherwise pick them one at a
time, or type `W` and pick two corners of a box round several. One `U` puts them all back.
CADCraft's Lisp `ssget` does not wait for a selection inside a command, so the command uses picks
and box corners instead.

**Stage Diagram from Model** (`MSStageModel`, Staging tab) draws the stages of the drawing's Traffic Model as a stage diagram,
with the same boxes, arrows, stop symbols and letters. A window shows it first, with the junction, the boxes in a row and the all
red stage to choose. Only the phases at green have a letter, and the junction's name is over the top row in the same lettering. `TrafficModel/stage_diagram.py` works out the stages, numbered as Controller Forms numbers them, and where
everything goes; the ribbon passes that to the command, so it does nothing when typed. Sizes follow the staging sizes in Settings,
smaller where a junction is crowded. One `U` removes the diagram. It does not follow later changes to the model.
`TrafficModel/Tools/test_stages.py` tests it.

## Swept paths

**Swept Path** (`MSSweptPath`, Signals tab, next to Signal Visibility) is a basic low-speed check that a vehicle fits a turn.
A window of pictures sets the vehicle (car, bus, refuse vehicle, rigid HGV or articulated HGV), the tracks (wheels
only, or wheels and body corners), where the vehicle outline is drawn (start and end only, at the
clicks, or at the clicks and a spacing), and **Draw as** separate lines
or one block. Pick the middle of the front axle at the start and the way the vehicle faces, then
click the points it drives through. Grey circles show its tightest turns left and right: a point
inside them cannot be reached and is refused. A point within the turning limit is reached on one
steady turn; one further round is reached at full lock, then straight. Type `U` to undo a point,
`S` to drive a distance straight on, and Enter or Esc to finish: Esc finishes it the same way, so it
still gets its end outline and becomes one block when that is chosen. The rear axle follows the front one
wheelbase behind. The articulated HGV is a tractor unit and a semi-trailer: the trailer turns on
the kingpin over the fifth wheel and its axles follow the kingpin the same way. Its tracks add the
trailer's wheels and corners, the note gives the trailer's settled inside radius, and the command
line gives the most articulation, with a jack-knife warning past 90 degrees. Checked against the
steady-turn formulas on the tightest circle: within 12 mm. It does not do reversing, drawbar
trailers, more than one trailer or speed effects.
A note behind the vehicle at the start gives its name and minimum turning radius: kerb to
kerb (outer front wheel at full lock, at the body width) and wall to wall (outer front body
corner). Its text height is `SweptPathTextHeight` (mm, default 500).

The vehicle sizes (length, width, wheelbase, front overhang and steering lock) are on the
Settings **Swept Paths** page with the layer, the colour of the tracks and note (the layer's), the
vehicle outline colour (`SweptPathVehicleColour`, default 132) and the outline spacing. They are example
sizes: check them against the vehicles the scheme must take.

## Automatic loops

**Automatic Loops** (`MSAutoLoops`, Loops tab) places detector loops in every lane at set distances
from the stop line, measured along the kerb, so they follow a curved kerb and turn with it. A window
sets the loops (System D, SA, double SDE, triple SDE, MOVA or Custom), their distances, the shape (rectangular, MOVA diamond, butterfly or
chevron), the number of lanes, the lane width and labels with an optional prefix (`A` gives `AX1`,
`AX2`...). Then select the kerb line (a line or polyline, with arcs), pick the stop line at the kerb
and a point upstream in the lanes: lane 1 is beside the kerb. The loops
are sized as the loops in Standard Details: 0.3 m from the near side of the lane, 0.5 m from the off side,
and 1.0 m wide for a rectangular loop. Each loop's near edge is at its distance, or the centre of a MOVA
diamond, and the label gives the name and distance as the Loop Label with Distance button does.
The distances are a name and metres for each loop, such as `IN 100, X 40`. The window starts with those on the
Settings **Loops** page, and a change made in it is for that group of loops only. The defaults
are the typical layouts of DfT Traffic Advisory Leaflet 2/03, on top of System D (`X 39, Y 25, Z 12`):
SA adds speed loops at 151 m, double SDE (85th percentile 35-45 mph) at 79 m and triple SDE (over
45 mph) at 91 and 159 m, with MOVA `IN 100, X 40`. The actual distances depend on the approach speed
(MCE 0108, TR 2210): set them from the scheme's detection design. A loop whose name starts with SA or SD is a speed
pair, as on the Speed Discrimination standard detail: two loops 1.8 m deep, their upstream edges
3.66 m apart, the nearer one's upstream edge at the distance. Each pair is one closed polyline,
joined along the kerb side, so the equipment schedule counts it once as a "Speed loop pair
(SA/SD)" and the drawing check sees one labelled loop. The depth and spacing are Settings
(`LoopSpeedDepth`, `LoopSpeedSpacing`). Lane numbers follow a dash when the name ends in a number
(`SD1-2`). A loop past the end of the kerb line is left out and
reported. Layer, colour, line width and label settings are the Loops ones.

## Signs

Each kind of sign has a size in Settings, as a percentage of the normal size: Signs General,
Temporary, Advisory and Traffic Management (Signs page) and box signs (Signals page). It applies to signs as they are placed, not to ones
already on the drawing. Cones and barriers are not changed.

### Speed limit signs

The last row of the Signs General tab has the upright speed limit signs of TSRGD 2016 Schedule 10 Part 2, drawn to the
Department for Transport's working drawings:

| Button | Command | Diagram | Types |
|---|---|---|---|
| Speed Limit | `SGSpeedLimit` | 670 | 10, 15, 20, 30, 40, 50, 60 and 70 mph at 600 mm; repeaters for 20, 30 and 40 (300 mm) and 50 (450 mm) |
| National Speed Limit | `SGNational` | 671 | 600 mm, and a 450 mm repeater |
| Minimum Speed Limit | `SGMinimum` | 672 | 20, 30, 40 and 50 mph |
| End of Minimum Speed Limit | `SGMinimumEnd` | 673 | 20, 30, 40 and 50 mph |
| 20 mph Zone | `SGZone20` | 674 | without the lower panel for a place name, which may be left out |
| 20 mph Zone Ends | `SGZone20End` | 675A, 675B | followed by 30, 40, 50 or 60 mph, or the national limit |
| 40 mph Zone | `SGZone40` | 676 | |

A 600 mm sign is drawn 1.6 m across on the plan, like the other signs on the tab, and a repeater in proportion; the 3D
drive shows them at their real size. Repeater sizes are from the Traffic Signs Manual chapter 3, table 8-4. A 30 mph repeater
must not be used on a road with street lighting in England (Schedule 10 Part 4), nor a 20 mph one in Wales, and the 20 mph zone signs are
for England only. Chapter 3 also gives larger sizes for faster roads. The letters are outlines, so the signs do not need
the Transport fonts; `Tools/make_signs.py`, which makes the blocks, does.

## Sign Builder

The Sign Builder tab makes directional signs to TSRGD 2016 Schedule 12, laid out by the rules
of the Traffic Signs Manual chapter 7, and yellow diversion signs to Schedule 13 Part 9. Sign
Builder opens the last sign made; the next seven buttons start a sign of that type; Saved Signs
lists the ones in the open drawing.

- **Flag direction sign**: pointing left or right, with the chevron sized to the sign (figure 7-1).
- **Stack advance direction sign**: up to three directions, each with its arrow and an optional
  panel (green, white, brown or blue), and a junction name across the top (section 4).
- **Lane advance direction sign**: up to three destinations over their lanes (1 to 4 lanes each),
  with 18 sw ahead or curved turn arrows, a bar under a destination that serves two or more
  lanes, and broken lane lines; the widest lane is kept to no more than twice the narrowest
  (section 6.1, figures 6-1 and 6-2). The distance to the junction (`1/2`, `1 3/4` and so on)
  goes at the bottom left; only the distances listed in TSM 6.1.9 pass the checks. **Lane gain**
  (left or right, section 6.4, figure 6-10) adds a lane on that side whose arrow branches off the
  next lane's ahead arrow at 30°; the arrows grow taller to fit the branch, the lane line between
  them starts above it, and the sign's lower outer corner is cut at 30°. The bends are drawn
  sharp rather than to the figure's 8 sw radius.
- **Map-type advance direction sign** (section 5). Each arm is 6, 4 or 2.5 sw wide for a
  primary, a numbered or important, or a local route. Pick the junction:
  - **T-junction or crossroads**: side destinations go below level arms, which reach two thirds
    of the way along them; the forward arm reaches at least 12.5 sw above the side arms. The left
    and right arms can be **inclined** up 30°, 45° or 60° or down 30° or 45° (5.4): an upward
    arm has its destination above it, 1.5 sw clear (2.5 sw from a panel). Two arms inclined up
    with no ahead destination, and its stub unticked, make a Y-junction.
  - **Crossroads on a dual carriageway** (figure 5-10): the far carriageway is drawn beside the
    main arm, W wide with a W gap, reaching W beyond the right-hand arm.
  - **Roundabout** (5.10, figure 5-13): a ring 12 sw outside and 7 sw inside, exit arms at least
    12 sw, the approach at least 8.5 sw, legends outside 14.5 sw. The cut-out sits between the
    approach and the right turn (between -60° and -30°); if the right arm is inclined downwards
    it moves to midway between them, and the checks warn when it is narrower than 25°.
  - **Double roundabout** (figure 5-17): two rings 28 sw apart with a 5 sw connector; choose
    which roundabout each side arm leaves from. Ahead leaves the far one.
  - **Mini-roundabout** (5.13, figures 5-27 and 5-28): a ring 9 sw across with a 4 sw hole, or
    11 sw with a 5 sw hole when any arm is 6 sw; no cut-out.
  - **Double mini-roundabout** (figures 5-29, 5-30): centres 9.5 sw apart with a 4 sw
    connector, or 11 sw and 6 sw on a primary route.
  - **Grade separated junction** (5.9, figure 5-11): the exit slip road leaves the 5 sw
    vertical arm at 60° to the left, its lower edge meeting it 7 sw above the foot, at least
    24 sw long with a pointed end; the vertical arm is 4 sw from the right border. Put the
    exit's destinations on the Left tab (above the arm, or below it when there are forward
    destinations on the Ahead tab, which then go at the top, 12 or 14 sw clear).
  A direction with no destinations gets a stub as long as it is wide, unless you untick it.
  Arms meet the main arm and the rings with 1 sw fillets. Tick **No through road** on the left
  or right arm for figure 5-46: a 2.5 sw stub 6 sw long, then a red bar 4 sw by 10 sw with a
  1 sw gap, or on a dark sign the stub widens into a 5 sw by 11 sw frame round the bar. Curved
  approaches are not drawn.
- **Route confirmatory sign**: the route number at the top, then the destinations with their
  distances; tick Centred for a regional destination such as "The SOUTH WEST" (section 8).
- **Gantry sign** (section 9.1):
  - **Lane drop**: the legend centred, a bar 2.5 sw in from each side border, then a downward
    arrow (figure 9-3, 17 sw by 7 sw) over the middle of each lane covered. Give the number of
    lanes (1 to 4) and the lane width in metres: the sign is at least three quarters of a lane
    wider than the gaps between the arrows (9.1.4). The distance goes on a separate plate to
    the left (figure 9-1).
  - **No lane drop**: two signs drawn as one block. The upper one (the Exit tab) has the
    ahead-left arrow with the distance before it; the lower one (the Ahead tab) has the ahead
    arrow at the right. The upper sign starts 10 sw to the left of the lower and ends at least
    14.5 sw short of its right-hand end (figure 9-1).
  - **Against open sky** adds 2 sw at the top (9.1.9).
- **Diversion sign** (TSM 11.2, figures 11-4 to 11-6): yellow with a black border and legend,
  x-height 35 to 400 mm. Put a diversion symbol, words such as `Diverted/traffic`, or a route
  number and words on the Legend tab, with an arrow beside them or a pointed end like a flag sign.

Stack, lane, map-type and gantry signs can have the **junction name** in a band across the top
(TSM 3.11). The **junction number** goes in a black patch with a white border just before the first
motorway route number on the sign (TSM 10.1.4, figure 10-2): its numerals are 80% of the x-height,
the patch 8, 14 or 20 of their stroke widths wide for one, two or three characters. With no
motorway number on the sign it is left off, with a warning. The **distance to the junction** goes at
the bottom left of lane and map-type signs and on a separate plate beside a gantry sign; it must be
one of 2, 1¾, 1⅔, 1½, 1⅓, 1¼, 1, ¾, ⅔, ½ or ⅓ miles (TSM 3.9.3). Stack signs carry no
distance.

**Motorway signs.** Pick the background **Motorway (blue)** (Part 2 item 1, x-height 100 to 400 mm)
for any type except a diversion sign. The rules are those of TSM section 10:

- Route numbers are in the enlarged Motorway alphabet, 8 sw high, spaced as figure 10-7. Compass
  points such as `M5(N)` use their own tile, and `A1(M)` and `M1 (M18)` work too. The letters are
  outlines in `MotorwayAlphabet.py`, after DfT working drawing MW 1, so this alphabet needs no font.
  Place names still need Transport Medium.
- Full-size brackets keep 4 sw from a border, other numbers 2.5 sw.
- There is no junction name. The junction number goes in the bottom left corner of lane and map-type
  signs, before the motorway number on a flag sign, under the arrow of a slip road sign, and beside
  the distance on a gantry's plate (figure 10-12 A).
- **Flag signs** get the motorway symbol at the square end (figure 10-3).
- **Slip road signs** (figures 10-4 and 10-14) are stack signs with one direction and the arrow
  **Slip road left**; put the Motorway symbol on a row of its own for figure 10-4.
- **Map-type signs**, grade separated junction: the exit's destinations go beside the arm (figures
  10-6 and 10-8).
- **Gantry signs** put the exit's route number to the left of its destination. A number in brackets
  after a place name is in Transport Medium (10.3.8).

Not drawn: two exits on one sign (figure 10-9), the shared lane gantries of figure 10-6 (diagrams F
to I) and the tiger-tail lane sign (diagram E).

Any destination can have a symbol:

- from Schedule 12 Part 11: the motorway symbol (on blue only), airport, national railway station, vehicular ferry, public toilets,
  hospital with A&E (red H), hospital (blue H) and parking (P);
- the diversion route symbols (Part 11 item 13): open or solid triangle, square, circle and
  diamond. On a green, white or blue sign or panel they sit on a yellow patch 7.5 sw high; on a
  diversion sign they stand on the yellow, 7.7 sw high. The shapes follow the TSM figures, not
  working drawing S 56;
- from Part 14, the tourist and leisure symbols: tourist information, castle, historic house,
  picnic area, youth hostel, caravan site, camping site, woodland, light refreshments,
  restaurant and hotel. These may only go on a brown sign, a cycle sign or a brown panel
  (Part 13 para 7); where the diagram has brown parts they take the colour of the ground.

A symbol goes after its legend, centred on the letters and raised 0.5 sw (TSM 3.5); the P always
goes before it (TSM 6.1.11). The aircraft points the way of the arrow, or of the flag, and never
downwards. The regulations give symbol sizes only in their diagrams, so the sizes here are
approximations (the H and P patches are 9.5 sw, as a patched route number is, and the pictures
are 10 sw high), and the pictures are simplified drawings, not the DfT's working drawings: for a
sign to be made, check them against the diagrams. The checks list a symbol on a background, or
in a panel, that the regulations do not allow it on. The Part 14 viewpoint symbol (T 9), the
other Part 11 symbols and a fuel symbol are not included yet.

Pick the background (primary, non-primary, tourist, goods vehicle or cycle route, or motorway) and the x-height.
Each row is one destination: type `/` in the name for a second line, add the route number and
whether it is plain or on a green or blue patch, and the distance in miles (`12`, `2 1/2` or
`2.5`). A route number goes on its destination's line; type it on a row of its own to put it below.

All spacing is in stroke widths (a quarter of the x-height) to the letter tiles of the Transport
alphabets (working drawings TM 1-3 and TH 1-3). The size is rounded up as in TSM 2.6 unless you
untick it. The preview updates as you type, and the list below it gives the size and anything
that breaks the rules: an x-height outside the range for the background, a patch the same colour
as the sign, a motorway number not on a blue patch, fractions on distances of 3 miles or more,
more than three directions on a stack sign, arrows less than 45° apart, a flag sign taller than
59 stroke widths, a distance to the junction it cannot read, and too many destinations to read.

**Insert** draws the sign at full size in metres, saves it as a block in
`CADCraft/Blocks/Generated/Signs` (named like `MS-Flag-1A2B3C4D`, with its settings in a .json beside
it), and asks in CADCraft for the point and the rotation from north. It goes on the signs layer.
**Open a saved sign...** and the Saved Signs button list the signs in the open drawing, one row for each place a sign stands. The
button on a row goes to that sign in CADCraft. Double-click a row to open the sign, change it and insert it again. A sign made on
another computer is listed, but can only be opened where its .json file is.

**Replace** puts the sign in place of one on the drawing, at the same point, angle and scale and on the same layer. For a sign opened
from the list the button reads **Replace this sign** and changes that one only, not copies of it elsewhere. Otherwise it reads
**Replace a sign...** and asks you to click one made with the Sign Builder. One `U` puts the old sign back. A sign on a locked layer is left alone.

The tab's icons are drawn from the layouts by `Tools/make_sign_icons.py`.

The letters are drawn in the Transport Medium and Transport Heavy fonts when they are installed;
otherwise Arial stands in. The spacing and sizes are the same either way, but only the Transport
fonts give the right letter shapes. They are not included with Mini Signals, and it cannot install
them. Free versions are on www.roads.org.uk/fonts (`transportmedium.zip` and `transportheavy.zip`;
Crown copyright, Open Government Licence v1.0, offered there for private, non-commercial use).
Unzip them, then:

- **Windows**: right-click each .ttf and choose Install (for your user, no administrator rights).
- **Linux**: copy both .ttf files to `~/.local/share/fonts` and run `fc-cache -f`.

Restart the ribbon. Keep the file names: Mini Signals finds the fonts by names containing
"Transport" and "Medium" or "Heavy". Each letter is centred on its tile from the working drawings,
so the fonts' own spacing is not used. Signs inserted before the fonts were installed keep Arial:
open them with Open a saved sign... and insert them again.

## Street Works

**Street Works Layout** (`MSStreetWorks`, Street Works tab) draws one of five layouts of
*Safety at Street Works and Road Works, A Code of Practice* (2013) along a kerb: the basic layout
with a works vehicle (page 21), traffic control by give and take (page 57), by priority signs
(page 59), by portable traffic signals (page 65) and by Stop/Go boards (page 61). A window picks the layout from a picture of
each, the road from a list (single carriageway 30 mph or less, 40 mph, 50 mph or more, or an all-purpose dual carriageway of 40 mph or
less), the speed limit and the width of the works area, and shows the book's Setting out site table
(inside the back cover) for that road: click a width column (it starts at the works width plus the
sideways safety zone S, rounded up) and choose D and E within the table's ranges. L and C come from
the speed limit. Then select the kerb beside the works, or press Enter and draw it, pick the two ends
of the works along it and a point on the opposite kerb, which sets the carriageway width and the
side. Traffic keeps left, so the works direction follows from the side. Everything is measured along
the kerb, so the layout follows a curved kerb, and signs beyond its ends follow its end directions.
It uses the existing blocks on the Traffic Management layer: Cone, Traffic Barrier, Sign Symbolic for
each post, the Road Works Ahead (with End), Road Narrows Ahead (with the single file plate), Keep
Right, Give Way to Oncoming and Priority Over Oncoming signs, Signals Ahead, Wait Here (red light),
and a standard pole with a primary head for each portable signal. The lead-in taper of the basic
layout has the table's length and cones; with two-way control both tapers are at 45 degrees with
cones 1.2 m apart, as note 3 of the table says, and cones along the works are at most 9 m apart.
Lamps are orange rings on the cones: on the lead-in taper as the table, and along the works at
40 mph and over (or on every cone, or none). The far side gets no signs on a dual carriageway, and
the traffic control layouts are for single carriageways only. A note of the sizes can be placed,
and the command line warns when give and take is over 50 m or above 30 mph, priority signs over
80 m, or the WAIT HERE signs over 300 m apart. With portable signals and Stop/Go boards WAIT HERE
always comes after the warning signs: 15 m from the cones, or nearer when Road Works Ahead is too close
for that (under 45 m with signals, 35 m with boards). Stop/Go boards stand at the start of each taper with
a WAIT HERE (stop sign) before them; the note gives the manual boards' flow limit for the coned
length (page 60), and it warns when the boards are over 200 m apart (no remote boards) or the coned
area is over 500 m. The information board is not drawn.
The works are drawn as the book draws them: the works area green with a red edge (and the working
space inside it in the basic layout), the works vehicle a yellow van seen from above with its amber beacon, facing the traffic at the front of the
works area with the clearance C to the working space. The barrier stands 0.5 m before the works area
(and 0.5 m after it with traffic control). Each sign is turned to face the traffic it is for, its top pointing the way that
traffic goes. The signs are drawn at the Settings sizes for their kind of sign, or at a percentage
typed in the window for this layout only (Settings are not changed); cones, barriers and signals keep
their real size.

**Dual Carriageway Layout** (`MSDualWorks`, Street Works tab) draws the book's lane
closures on an all-purpose dual carriageway of 40 mph or less: works in the right lane, beside the
central reserve (page 41), or works in the left lane with a guide island (page 42). Its window has a
picture of each, and the table's dual carriageway row (D starts at 275 m, as in the book). Select the
nearside kerb (or draw it), pick the two ends of the works and a point on the central reserve kerb;
the carriageway is taken as two lanes. Right lane: a lead-in taper T out from the central reserve
with Keep Left signs, L, a barrier 0.5 m before the works, the works along the reserve and an exit
taper at 45 degrees. Left lane: a guide island in the right lane (taper T from the reserve to the
lane line with a barrier and Keep Left signs, 100 m along it, and a taper back), then the left lane
closed by a taper T with Keep Right signs. Road Works Ahead at D, Right or Left Lane Closed
(Temporary Lane Availability) at 2D/3 and D/3, each with a distance plate in yards (the Distance
Plate block for 100, 200 or 500 yds, otherwise a plate drawn with its distance), and Road Works with
the End plate at E stand on both the verge and the central reserve. The command line warns when
less than 3 m is left past the works or the island.

**Shuttle Works** (`MSShuttle`, Street Works tab) draws section 10 of the *ARTSM Guidance on the
Use of Portable Signals* (page 17): 2-way shuttle works under portable signals, with one signal for
each approach as drawn, or two. It sizes the tapers and signs like Street Works Layout, puts a
WAIT HERE sign before each signal and a barrier after the works, and can draw the all red
clearance distance between the WAIT HERE signs and the datum distances to a datum point at the
middle of the works, for setting the controller's clearance times. Two more pictures add a side
road: unsignalled (section 11, page 21: pick where it joins at its traffic's left kerb and where its
Road Works sign goes; it adds Traffic Under Signal Control (7021) there and Joining Traffic Not
Signal Controlled (7022) to the advance signs), or signalled as multi-phase control (section 12,
page 25: pick its stop point and a point up it; it adds its signal, 3-way WAIT HERE signs and datum
distance 3). The notes of the ARTSM layouts give the section 19 timings for the distances drawn.

**Shuttle Works with Pedestrian Crossing** (`MSShuttleWorks`, Street Works tab) draws section 14 of
the *ARTSM Guidance on the Use of Portable Signals* (page 33): 2-way shuttle works on a single
carriageway under portable signals, with a signalled pedestrian crossing at the start of the coned
area (as the guidance draws it) or at its end. The window has a picture of each, the crossing width W
(typically 3 to 4 m, 2.4 m to 10 m), the WAIT HERE distance before the signals (3 m at least), and the
same road, width column and lamps as Street Works Layout; the tapers are at 45 degrees. It draws the
crossing as a pale green band across the carriageway with traffic barriers across the closed lane on
either side, two signals for each approach (a primary at the stop point and a secondary across the
road), a pedestrian signal and push button behind each kerb at the ends of the crossing, and a WAIT
HERE sign before each signal; the advance signs of Safety at Street Works page 65 can be added at D
and E. It warns above 30 mph, when the crossing is outside 2.4 m to 10 m wide or more than 15 m from
the primary signal, and when the WAIT HERE signs are less than 3 m before the signals.

**Stand-Alone Pedestrian Crossing** (`MSPedCrossing`, Street Works tab) draws section 13 of the
ARTSM guidance (page 29) at a point picked on a kerb: the crossing W wide from kerb to kerb, two
vehicle signals for each approach (at least 2.5 m before it, facing each other across the road), a
pedestrian signal and push button at each end, the pedestrian WAIT HERE sign (7011.2) 3 m to 10 m
before it and Signals Ahead (543) before that. The Marked picture adds the stop lines and studs of
ARTSM 13.8, and Zig-zags too adds 8 zig-zag marks each side of the crossing along both kerbs and
the centre line. It warns above 30 mph and when W or the distances are outside
the guidance.

**Footway Works** (`MSFootwayWorks`, Street Works tab) draws the footway layouts of Safety at Street
Works: works entirely on the footway (page 33), at the back of it behind continuous barriers, with a
warning when less than 1.5 m (or 1.0 m) of footway is left; or works across the footway with a
walkway in the carriageway (page 34), 1.2 m wide, with wheelchair ramps, continuous barriers,
Temporary Footway Closure signs, the coned lead-in taper from the Setting out site table, an exit
taper at 45 degrees and the basic layout's signs. Select the kerb, pick the ends of the works, a
point on the back of the footway and, for the walkway, a point on the opposite kerb.

**Signal Timings** (`MSTimings`, Street Works tab) opens a calculator for ARTSM section 19: the all
red clearance from the WAIT HERE to WAIT HERE distance (and each datum distance), adjusted for no
line of sight, a 20 mph road, an uphill gradient and turning movements; the max green for a 2-way
shuttle; the min green; and the pedestrian invitation, blackout and clearance times from the
crossing length P (TSM or TfL). Draw the table places the results as a note (`MSTimingsText`).

## Base map

For a new drawing with no base to work on. **Base Map** on the Miscellaneous tab draws the streets around
a place. Type a postcode, a grid reference or a latitude and longitude and press Find, choose the size
(200 m to 800 m across), tick what you want and press Add to drawing. Click the map to move the middle.

- **Kerbs and footways are estimated**, from the middle line of each road and its width, or the usual width
  where the map does not say. They are not for setting out or measuring lanes. Real kerb lines
  need a survey or Ordnance Survey MasterMap, which has to be licensed.
- Buildings, walls, hedges, trees, street furniture, car parks, green areas, water and railways are
  drawn where the map has them. It does not have everything.
- True place draws at the National Grid position; At 0,0 puts the middle at 0,0. A drawing that is not
  in metres or millimetres is asked about first.
- Each kind has its own `MS_Base_` layer. Buildings go on `MS_Buildings`, as from the Traffic Model's
  Buildings button, so the 3D drive shows them. The 3D drive also uses the kerbs and walls.
- One undo takes it all out. The same area twice adds nothing; areas that overlap draw everything but
  the buildings twice where they do.

The map is © OpenStreetMap contributors (ODbL) and the building heights are © Environment Agency (Open
Government Licence). The text on `MS_Base_Note` says so and has to stay with the drawing.

`BaseMap.py` works it all out; `Tools/test_basemap.py` tests it without the internet.

## Tables and schedules

The Tables and Schedules tab has the key (below), the equipment schedule, the intergreen matrix and:

| Button | Command | What it does |
|---|---|---|
| Phase and Head Table | `MSPhaseTable` | A table of the phases, their types, and the heads and poles of each. A head belongs to its nearest phase letter; a head with an arrow of its own can have two letters, the later one for the arrow |
| Chamber Label (Ducts) | `MSChamberLabel` | Numbers the chambers and gives each a cover class, as text such as `CH1 B125` that can be edited |
| Cable and Chamber Schedule | `MSCableSchedule` | Chambers and covers, the length of each duct run, and the cable from the controller to each pole and loop box by the shortest duct route |
| Loop Table | `MSLoopTable` | A row for each loop label: its distance from the stop line (from the `@77m` line of a Loop Label with Distance), the distances from the near side (A) and off side (B), the width along the lane (C), the type, and notes. Name, distance, width and type are read from the drawing. A and B are asked for (0.3 and 0.5 m as the standard details, or `-` for blank), as the lane's edges can't be read from a survey; type over them where a loop differs. The MOVA and Stop Line standard details go in a box under the table, grouped with it: the button opens a window with a picture of each, to click in or out. Run it again to change that; it offers to keep what was typed in the old table. Loops sharing a label share a row, and one with no label within 5 m is shown as `?`. The command line lists what to check, such as labels with no distance |
| Update Table | `MSUpdateTable` | Works out the selected table again and refills it where it is: equipment schedule, phase and head table, cable and chamber schedule, loop table, intergreen matrix or key table. Select it before or after pressing the button. An edited title is kept, and so are the A, B, width and notes typed in a loop table (clear a width to have it measured again); other typing in the table is replaced |
| Export Tables to CSV | (window) | Lists every table on the drawing (key, equipment schedule, phase and head table, cable and chamber schedule, loop table, intergreen matrix) and saves the chosen ones, each as its own CSV file, or all of them to a folder. The title row names the file |
| Quantities and Cost | `MSQuantities` | Measures the drawing and prices it with your own rates, in its own window; nothing is drawn. It lists the equipment schedule's items, ducts and loops, the cable from the controller to the poles and to the loop boxes (duct route plus the spare at each end), road markings by line type, width and colour, arrows, symbols and road text, tactile paving, coloured surfacing, lowered and dropper kerbs, signs, Sign Builder signs with their sizes, and cones and barriers. Double-click a line to type its rate; Enter goes on to the next. No prices come with Mini Signals: a line with no rate says so and is left out of the total. Rates are kept for every drawing, and can be saved to and loaded from a CSV file (Section, Item, Type, Unit, Rate). Add item puts in something the drawing does not hold (traffic management, civils, a day's work), kept for that drawing once it is saved. Preliminaries are a percentage of the items, and contingency a percentage of both; VAT is not included. Lines marked * measure again what other lines count (the painted area of the lines, the length of loop slot, the total duct, the sign face area): price one or the other. The box beside each line takes it out of the CSV, the PDF and the total when it is unticked; the one beside a heading does all of its lines, and the one at the top everything. Each drawing keeps its own ticks. **Hide lines with no rate** leaves out every line that has no rate, until it is pressed again. Not measured: the paint in arrows, symbols and text (they are counted), thin lines with no width on the lining layer, and anything on a layout tab. The command alone measures and writes `ms-quantities.csv` for the window |
| Drawing Check | (window) | Lists what Mini Signals finds wrong, in its own window only; nothing is drawn. Errors: heads with no pole, mast arm or lamp column within 1.5 m (a head anywhere along a mast arm is on its pole, in the phase table too), a pole number used twice, no duct route from the controller. Warnings: poles with no number, numbers with no pole, heads with no phase letter, unlabelled chambers, chambers with no duct, loose duct ends, loops with no label (their tails are left out), phases of mixed head kinds. Notes: phase letters with no head (dummy phases), phases with no intergreens. Double-click an issue to zoom to it. `MSDrawingCheck` runs it from the command line |
| Traffic Model | (window) | Opens the Traffic Model in its own window, with its own buttons, linked to the same CADCraft; press it again to bring the window to the front. It builds a junction model on the drawing, to scale, and gives capacity, queues, delay and timings. The model is kept in the drawing, on layers starting `MS_Model_`. [TrafficModel/README.md](../TrafficModel/README.md) says how to use it and how far to trust it. It is separate from the phases and intergreens drawn with the Staging tab: it measures its own |

The second row is for Urban 64 equipment only:

| Button | Command | What it counts |
|---|---|---|
| Urban 64 Equipment Schedule | `U64MSSchedule` | The blocks and poles, controllers, heads and other signal equipment, and the metres of each overhead cable |
| Urban 64 Phase and Head Table | `U64MSPhaseTable` | The phases, heads and poles of the Urban 64 signals |
| Urban 64 Quantities and Cost | `U64MSQuantities` | The same equipment and cables, priced. Your rates are shared with the other list; the ticks and added items are its own |

The Equipment Schedule, Phase and Head Table, and Quantities and Cost buttons of the first row leave all of that out, so nothing is counted twice. What counts as
Urban 64 is what is on an Urban 64 layer (whatever was placed from the Urban 64 tab), and the Urban 64 block and controller on any layer. A head placed from the
Signals tab counts with the usual equipment, even on an Urban 64 pole: change its layer to move it. The two kinds of table have layers of their own, so both can be
on a drawing, and Update Table keeps each to its own kind. The key, Drawing Check, Controller Forms and 3D drive still take in everything.

Running a table again replaces the old one. Each also saves a CSV beside a saved drawing.
`ms-tags.csv`, `ms-table.csv`, `ms-schedule.scr` and `ms-check.csv` are working files the
tables and checks write.

## Key Builder

`KeyBuild` lists every symbol used on the drawing, including those inside combined blocks, and each type of duct line.
Settings, Key Builder, **Key Style** chooses how:

- **List**: symbols and text, placed as separate objects. Running it again adds another key.
- **Table**: a table like the schedules. Running it again replaces the old one, and Update Table
  refreshes it where it is. The table and its symbols are grouped, so they move together.

Each symbol is a block of its own (`MSKey-...`), so a key is never counted as equipment.
After changing one of the symbol blocks, or adding an item to `*ms-key-sections*`, run
`Tools/make_key_sizes.py`: it measures the symbols so that the key can space them.

## Files

| File | What it is |
|---|---|
| `MiniSignals.lsp` | All commands: the original Lisp and the DLL commands rewritten in Lisp |
| `MiniSignals.xml` | Settings (layers, colours, sizes, key headings). Edit with Settings in the ☰ menu |
| `MiniSignals defaults.xml` | The values the Reset button on each Settings page puts back, and the Default colour in the colour picker. To make the present settings the defaults, copy `MiniSignals.xml` over it |
| `MiniSignalsRibbon.py` | The ribbon app (Python 3 + Tk + Pillow) |
| `../Shared/filebox.py` | The window for opening and saving files, for the ribbon, the Traffic Model and Controller Forms. It is the computer's own: Windows' and macOS's through Tk, and on Linux the desktop's through zenity or kdialog, with Tk's plain one if there is neither. `../Shared/Tools/test_filebox.py` tests it |
| `Quantities.py` | The sums behind the Quantities and Cost window: rates, costs, totals, ticks and the files. `Tools/test_quantities.py` tests them |
| `ribbon.json` | Ribbon layout, first taken from `Menu/minisignalsmenu.cuix` |
| `Blocks/` | One plain block per visibility state of each dynamic block, the staging blocks without their block-editor objects, and the blocks the DLL used to build in code (`Generated/`), and the original drawings that are inserted as they are. `Originals (not used)` holds the old dynamic blocks the plain ones were made from, the old zig-zags and a duplicate; no command uses them |
| `Previews/` | Thumbnails for the type picker and the Standards dialog |
| `osnap1.txt`... | Saved snap settings (Moss1-3), replacing the registry |

## The rest of the folder

| Folder | What it is |
|---|---|
| `../Icons` | Ribbon button pictures |
| `../LineTypes` | `MiniSignals.lin` |
| `../StandardDetails` | Drawings for the Standards button |
| `../Frames` | The drawing frames, `MS Frame A4.dwg` to `MS Frame A0.dwg` and `MS Frame A4 Portrait.dwg` to `MS Frame A0 Portrait.dwg`, made by `Tools/make_frames.py`. Every frame has the same size of title block (A4 size) in its bottom right corner, and Drawing Template fills the rest with an L-shaped viewport |
| `../Drawings` | `Mini Signals.dwt`, the drawing template |
| `../User Manual` | The user manual, as Word and PDF files. User Manual in the ☰ menu opens the PDF |

## Differences from AutoCAD

- **Rotation**: every block insert asks for its rotation, measured from 0 (pointing right),
  so 0 inserts the block as drawn. The add-on no longer sets ANGBASE 90.
- **Dynamic blocks** become one block per state, e.g. `Mpri-P- RTA`. Choose the state from
  the thumbnails the ribbon shows (Pole with Head shows the pole and head types together), or from the numbered list at the command line.
  Flip, stretch and rotate grips inside the blocks are gone: use ROTATE or MIRROR instead.
- **Key Builder** recognises blocks by those state names.
- **Box Sign**: choose the plates in the ribbon dialog, then pick the head.
- **Standard Details**: pick from the ribbon dialog (with preview), then the point.
- Snap memories are saved to files rather than the registry.
- No version check or annotation scale list (MSScaleList).
