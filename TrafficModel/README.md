# Traffic Model for CADCraft

Build a traffic signal model graphically, to scale, on top of a real drawing. It is part of Mini Signals,
and opens in its own window.

![The palette beside CADCraft](docs/palette.png)

## Starting

On the Mini Signals ribbon, open the **Tables and Schedules** tab and press **Traffic Model**, the last button. Press it again to
bring the window to the front.

It also runs without the ribbon: start CADCraft with `cadcraft --control 7979`, then run `start_Linux.sh`, or `start_windows.bat` on
Windows. Python 3 with tkinter is needed, nothing else, and the `Shared` folder beside this one.

## Building a model

The main window has a **checklist** of what a model needs, in order: arms, connectors, zones, flows, crossings, phase letters, give way,
stages, results and report. Each line ticks itself as the drawing gains what it needs, says what is missing, and opens the right tool when
clicked. The next one to do is lit. A dash marks something the site may not need. While an item is selected, the list shrinks to one line above the
picture; click that to bring it back. Flows and stages are ticked for each period on its own. **Check** looks deeper, for mistakes as well as gaps.
It lists what it finds in the same place, worst first. Click a line to go to that item, then the line above the picture to go back to the list,
which gets shorter as you put things right. Press **Check** again for the checklist.

1. **Trace Arm** over an existing layout: click each lane edge across the stop line, then Finish, then
   back along the kerb, then Finish. Lane widths and staggered stop lines are measured from the clicks.
   For a new layout use **Two-Way** (along the centre line), **Entry Arm** or **Exit Arm** (along the nearside kerb).
2. **Lane Left / Right** and **Short Left / Right** add lanes.
3. **Connect** joins the lane traffic leaves to the lane it goes to: an exit lane, or, round a signalled roundabout, the lane
   on to the next stop line.
   Its path is worked out for you. To set it yourself, choose **Draw it** and click the points it goes through after the two lanes, or
   press **Draw it** on a connector you already have; **Automatic** puts it back. Lengths, radii, intergreens and the animation follow it.
   For lanes that only lead on to others, such as a slip road that widens before its stop lines, press **Only joins** on the arm, or
   choose it while tracing. They need no signal, phase or give way, are drawn without a stop line, and hold no traffic back.
   It works on an exit arm too, for the piece between two links: from a set of signals to a roundabout, say.
   Press it, then connect the arm on to the next lane.
   Drawn an exit that should be an entry, or the other way about? Click the arm. Under **Swap to an entry** (or **an exit**), **Turn round**
   sends its traffic the other way on the same piece of road, and deletes its connectors, as they no longer fit. **Other end** keeps the
   traffic running the same way and the connectors that lead on to it, and makes the arm an entry to the junction at its far end: for an
   exit from one junction that should be a link up to the next one's stop line.
   To move a stop line, click its lane, press **Stop line** and click the new place on the drawing. The whole arm's stop line moves, with any
   stagger, short lanes and detectors, and it stops you where there would be no room left before the lanes it leads to. On an exit the button
   is **Start**. **Redraw** gives an arm a new line: click the nearside kerb at the stop line, then along the road. Both keep the arm's
   settings, flows and connectors. Paths drawn by hand are kept too where they still fit. Crossings stay where they are.
   To put a junction in the middle of an arm, press **Split Arm**, choose the gap to leave, and click the lane where the middle of the
   junction goes. The arm becomes two, each lane goes straight over the gap with its flow, and the connectors at both ends stay. Click the
   other side of the road as well, and both share the new junction. It has no signals until you give it some. Then add the side road.
   Click a connector for its settings. Where several lie on top of each other, the ◀ ▶ buttons beside its name, or the left and right
   arrow keys, go through them all in order: each lane's from left to right, then the next lane.
4. **Give Way**: click the movement that gives way, then the one it gives way to. Or click a connector and press **Add**: ◀ ▶ then go
   through the movements that meet it, with the one offered in red, and **Give way** adds or removes it. **Suggested** picks them for you.
   At a roundabout without signals, **Roundabout** sets every entry in one press, to give way to what goes round in front of it. It also
   takes the signals off entries that have no phase letter.
   A T junction without signals works the same way: click one of its connectors and press **Junction**. The road with no way straight on
   is the side road. It gives way to the main road, and right turns give way to what they cross. If that is not the side road, as at a
   crossroads or where the main road bends, set the lane's **Control** to None and press **Main road** or **Side road**. The road
   opposite follows. **Suggested** does the same for one movement.
   Where two opposite ways cross each other, as in one lane past street works, only one gives way. **Junction** picks the one that swings
   out further, or keeps the one you have chosen with **Give Way**.
5. **Zone** and **Crossing** finish the layout. **Check** lists what is missing.
6. **Flows** takes a table of the traffic from each zone to each other one. Or type the flow of each turn on its connector.

Click anything, in CADCraft or in the palette's picture, to see and change its settings.
A tool repeats until Stop, or Esc in CADCraft. A right click is the same as Finish.

## Signals and results

Give the lanes and crossings their phase letters, type the flows on the connectors, then press **Signals**.

![The signals window](docs/signals.png)

- **Suggest** makes stages that give every phase a turn and picks a cycle time. Treat them as a first draft.
- **Stage pictures**: click a movement, or its lettered lamp, to run or stop it in that stage. Green runs, red conflicts
  with something running, grey could run.
- **Timing bars**: drag a yellow marker to move seconds from one stage to the next, or the white one to change the cycle time.
  Results follow as you drag. Click a phase's letter to change its least green. Amber bars are shorter than their least green.
- **Most spare** and **Least delay** share out the green at the current cycle time, and say what they gained. **Best cycle** also
  looks for the cycle time, up to 120 s, with the least delay. Timings do not change by themselves when flows or growth do: press one of these again. **Best offset** links two or more junctions.
- **Same cycle** keeps every junction at one cycle time, as round a signalled roundabout. Switching it on finds the cycle time, greens and
  offsets with the least total delay over all the junctions together. While it is on, a cycle time set at one junction is set at them all,
  **Most spare** and **Least delay** work on them all, and **Best cycle** looks for the best cycle time again after flows change.
- **Intergreens** are measured from the drawing. Click one to see where the two paths meet, or to type your own. Two phases that meet only where
  one gives way to the other can share a stage, and have no intergreen while they do. In separate stages they have the full one.
- **Cycle** plots spare capacity and delay for each cycle time. Click one to use it.
- **All stages**, at the bottom left, opens one chart of every junction's stages, stage changes, intergreens and phases over the cycle, each
  junction at its offset. The dotted lines are the times stages start and end. It follows as you change timings. Drag a
  junction left or right to change its offset, with the total delay shown as you go; click one to work on it.

  ![The All stages chart](docs/all_stages.png)

- **Stage Diagram from Model**, on the ribbon's Staging tab, draws the stages of every period that has flows as a stage diagram with that tab's blocks.
  It says which stages are only in one period.
- **Model Only**, on the palette, turns off every layer that is not part of the model, such as kerbs, ducting and signals. Press it again to
  turn them back on; layers that were off before stay off. The list is saved with the drawing, and one Undo reverses it.
- **Results**, on the palette, draws each queue on its lane at its real length. They are redrawn with each change made in the palette,
  but not when you move things with CADCraft's own commands: press Refresh after that.

![Queues drawn to scale](docs/results.png)

- **Delays**: pick a stage change, then drag a phase's yellow edge. A phase that stops can run on after its stage; one that starts can wait
  longer than its intergreens need. Each delay belongs to one stage change, and goes if that change no longer exists. Each period has its own.
- **Intergreen lines**, on the timing bars and the Delays tab, are drawn as in Mini Signals: from where a phase stops to the earliest that lets another
  start. Blue lines set a start; green ones have time to spare, so the phase they come from could run on. Red dotted arrows are phase delays.
- **Lost time**, on the Delays tab, looks for green that costs nothing: phases that could run on after their stage without moving any other
  phase or making the cycle longer. It is shown as dashed bars. Click one to use it, or **Use all** for every traffic phase. Use all leaves
  walkers' greens alone, and any phase that right turns wait for if their own green would end first: those drivers may take their own amber to mean
  that the oncoming traffic is stopping too.
- **Streams**: sets of stages that run side by side, such as a crossing worked apart from the junction. Add one and click the phases that
  belong to it. All streams share the junction's cycle time; a further one can run twice in it, or start some seconds after the first. Phases that
  conflict must share a stream. The numbers in the toolbar choose which stream's stages and timings are shown.

### Flows

**Flows** opens a table with a row and column for each zone. **Add zones** puts one at the end of every arm. Each figure goes straight onto
the connectors along the way; click one to see that way. Where there is a choice of lanes the stop lines are filled evenly, and a short lane is given less, by its
length. Only ways nearly as quick as the quickest are used. A flow typed on a connector afterwards stays until the table next changes: totals that
no longer agree turn amber. **From turns** fills the table from the connectors, for a model with one junction.

![The Flows window](docs/flows.png)

**Growth** multiplies a period's traffic, such as 1.15 for a future year. The flows you typed are kept; the drawing and the results show the
grown ones. Walkers are not grown. Signals shows the growth beside the results, as two periods with the same flows differ if their growth does.

### Walkers

A crossing's settings have a flow of people for each period. The results show each crossing's average wait and total delay. They do not change what a lane can
carry. To let them sway **Least delay**, set what a walker counts for, in PCU, in the Signals toolbar: 0 leaves them out.
Each crossing is taken on its own, so the two halves of a staggered crossing are not linked.

### Periods

**AM peak**, **PM peak** and **Off peak** each keep their own flows, stages, green times and offset. Click one to show it. A connector's
settings have a flow for all three. A period used for the first time starts with the stages and timings you were looking at, and no
flows. Intergreens, least greens and which phases belong to which stream are shared by all three.

### Report

**Report** saves an A4 PDF and opens it: a summary, the plan and a close-up of each junction, then for every period with flows its stages,
timings, lane results and queues drawn on the lanes, then the data behind them. Plans are at a usual scale, such as
1:500, with a scale bar. Print at actual size (100%) to measure from them.

![A page of the report](docs/report.png)

### Animate

![Traffic driving through a sample junction](docs/simulation.gif)

**Animate** plays traffic driving through your junctions, at true size, with its lights, queues and right turners waiting for gaps. It opens in
its own window and draws nothing in CADCraft. Choose 5, 15 or 60 minutes of traffic and play it at 1 to 20 times real speed. Drag along
the graph at the bottom to move through time, turn the wheel to zoom, and drag the plan to move it. It follows the period
shown, and starts again when flows, timings or lanes change.

Beside the clock it says how the signals are controlled: **Fixed time control**, **Vehicle actuated (VA) control** or **Look-ahead control**, as
chosen in [Control](#signal-control). Videos and the 3D drive say it too. When linked junctions differ, each is named.

Vehicles keep behind the one in front until their paths are far enough apart to pass. So a right turner waiting in a shared lane holds up those
behind it unless the paths you have drawn leave room to get by.

Right turners give way to every opposing vehicle they cross or join, those turning left into the same exit too, even if **Gives way to** lists
only some of them. The results and the report use just the movements listed there. Press
**Suggested** in the connector's settings to add the rest.

![The Animate window](docs/animate.png)

**Linked junctions** play together: where an exit lane is connected to a lane of another junction, vehicles drive on to it, in the groups the
first signals let go, so a good or bad offset shows. A full link holds traffic back at the junction before it. **All** shows every linked junction,
and **J1**, **J2** and so on show one of them, with its own lanes, delay and graph. A signalled junction with no stages yet is left out. If a
lane has more flow than the junction before it sends, the rest of its vehicles appear where the lane starts, and the window says so.

![Two linked junctions](docs/animate_links.png)

The row of numbers under the buttons is kept in the drawing. Vehicle kinds and the build-up are shared by linked junctions; crossings are set
one by one:

- **Vans, Buses, HGVs**: the percentage of vehicles of each kind; the rest are cars. Your flows stay as they are, in PCU: a car or van counts
  as 1, a bus as 2 and an HGV as 2.3, so more HGVs means fewer vehicles. Buses are 12 m long and HGVs 16.5 m.
- **Flows start at, Full flow after**: begin with a percentage of the flows and build up evenly to all of them over so many minutes.
- **Crossing: 1 in N cycles**: how often a crossing's stage comes up. In the other cycles it is left out and its time goes to the stage
  before it, so the cycle time stays the same. If traffic shares the stage, the traffic still runs. This changes the animation only: the
  calculated results and the report still have the crossing in every cycle. It is not shown for actuated signals, where walkers ask for their stage.

**People** walk over each crossing, at the flow typed in for it, or 60 an hour where there is none (marked * in the window). They wait at the
kerb, step out while their green lasts, and never walk in front of a vehicle. A crossing with no phase letter has people crossing in the gaps
in the traffic; vehicles do not stop for them. When the traffic builds up from a percentage, so do the people.

**Control** opens the Signal Control window, where you choose between fixed times and signals that respond to traffic. See below.

**Layers** shows layers of your own drawing over the road, such as kerbs or lining. Tick them in the list, or select something in CADCraft and
press **From selection**. They follow the drawing when it changes, and appear in videos. Curves, line types, polyline widths, hatches and
blocks are shown; words are not. Only the area around the junction is read, up to 6000 objects.

**Video** saves an MP4 of what the window shows, from the beginning or from the yellow marker, at the chosen speed. Zoom and move the plan
first. It needs no other program. Expect about 25 MB for each minute of video.

**Drive** makes a 3D view of the same traffic, from the driver's eye. It opens in your default web browser from a temporary file, which is
cleared away the next time you press Drive once it is two days old. To keep it, press **Save** in the page:

- **Web page (HTML)** saves the whole drive with every movement, and the heights and speed you have set in Checks. It is one file, usually
  under 4 MB, and works without Mini Signals or the internet, so you can send it to a client.
- **Video (MP4)** records the drive you are on from start to end, at 1920 by 1080, in the view and at the speed you have chosen, with the
  signal checks if they are open. The browser makes it itself. Expect it to take up to about as long as the drive, and up to 60 MB a minute.
  Keep the tab open until it is done.
- **Picture (PNG)** saves what you see now, 1920 across, with the speed, movement and stage but without the buttons. **Picture** in the drive's
  buttons does the same, once you have paused.

Some browsers ask where to save. The others put the file in your downloads.

![Driving up to a red light](docs/drive.png)

- **Choose where you come from and where you go**, on the plan or from the lists, and press **Drive**. A way with no flow gets one car of its own, so that
  you can still drive it. You ride in one of the animation's own
  vehicles, so you queue, stop at red and wait for gaps as it does. **Next** takes the next vehicle that makes the same movement.
- Look from the **Driver**'s eye, from **Behind**, from **Above**, or **Fly**. Drag to look around, and double-click to look ahead again. From above, turn
  the wheel to go nearer.
- **Fly** moves the camera anywhere while the traffic runs, or while it is paused. W A S D or the arrows move, E and Q go up and down, and Shift is
  faster. Drag to look, drag with the right button to slide, and turn the wheel to go nearer. Double-click to go back to your vehicle. The bar then
  covers the whole run, not just your drive. **Or fly round the whole model**, on the first page, starts there without choosing a movement.
- **Indicators** flash on vehicles that turn, from 35 m before the stop line until they are round. At a roundabout they go as the Highway Code says:
  left for the first exit, right to go right round, and left past the exit before yours. In your own vehicle a green arrow shows by the speed.
  A bend with no other way to go needs none. They do not show changes of lane.
- Keys: Space plays and pauses, the left and right arrows move 5 seconds, V changes the view, F flies and stops flying, N is Next, R starts again, M chooses again, C opens the
  checks, B shows or hides the buildings, P saves a picture when paused and S saves.
- **Buildings** shows or hides whatever is on a layer with BUILD in its name. To bring in the real ones, see [Real buildings](#real-buildings). Walls, hedges, fences and hoardings stay. The checks still count
  buildings while they are hidden: to leave them out of the checks too, set their height to 0 there. A saved page remembers your choice.
- **The road** follows the kerbs in your drawing, on any layer with KERB in its name (not kerb tops). Lining comes from
  layers named for lining or markings, from tactile paving layers, and from those ticked in **Layers**. Without them, the model's own lanes
  and stop lines are drawn.
- **Signals, poles, mast arms and the controller** are the Mini Signals blocks in the drawing, each facing the way it is drawn. A head
  shows the phase of the letter beside it, or of the lane it faces if there is none. A junction with no signals drawn gets them where they
  usually go, and the page says so.
- **Footpaths** are level with the tops of the kerbs, 0.1 m above the road. Kerbs drop to the road, with a slope of about 0.9 m each side, across the
  model's crossings, where tactile paving is drawn behind a kerb, and where a dropped kerb is drawn (Mini Signals' **Dropped Kerb**, or any closed
  shape on a layer with both DROP and KERB in its name). They also come down where there is no kerb. With no kerbs drawn, all of the ground is flat.
- **Guard railing** is the Mini Signals railing blocks (1 m and 2 m), 1 m high, standing on the footpath.
- Apart from the kerbs, the ground is level, and heights are the usual ones, not measured: 3 m to the middle of a head on a pole, 5.2 m for a high level head,
  6.1 m on a mast arm, and a car driver's eye at 1.05 m. A far side pedestrian signal's green is level with a vehicle's. To change them, edit `HIGH` in `drive.py` and `RISE` in `drive.html`.

- **Push button units** stand where they are drawn, with the button 1.1 m above the ground. A pole with a pedestrian signal and none drawn gets one too, facing whoever waits there.
- **Street works** from the Traffic Management and Street Works tabs: cones (flashing, where the layout gives them a lamp), barriers 1 m high, the dug
  area, the works vehicle with its beacons, the ramps to a walkway, and portable signals. The ones placed from a button and the ones in a layout look
  the same. Dimensions and notes are left out. Traffic keeps to the model's lanes, so it drives through works drawn across them, and the page says so: move the
  lanes to take it round.
- **Portable signals** are the ones a Street Works layout draws, and any signal placed on a Temporary Base. They have a yellow battery box on wheels with a solar panel set into its flat lid, a
  thin pole with the amber 2.2 m up, and a plain head with no backing board. They stay dark unless the model has phases for them.
- **Lamp columns** placed from the Signals tab stand where they are drawn, at their own height, with their arms the way they are drawn. A signal head, sign or
  push button drawn at one is fixed to it, with no pole of its own.
- **Urban 64** blocks, 7 m poles, controller and overhead cables are shown as drawn with the Urban 64 tab: power orange, data blue. The cables hang
  from pole to pole with a small sag, 6.5 m up at the lowest, and go down the nearest pole and along the ground to the controller. These colours
  are the 3D drive's own, whatever the layers' are. That is a picture, not a check of the clearance.

![Urban 64 poles joined by overhead cables](docs/urban64.png)

**Signs** in the drawing stand beside the road with their own faces, so what you see is what you drew.

![A traffic signals ahead sign with a distance plate](docs/drive_signs.png)

- These are the signs from the Signs General, Temporary, Advisory and Traffic Management tabs, those made in the Sign Builder, and other blocks on a
  layer with "sign" in its name. Cones, barriers, railings and lamp columns are shown as themselves.
- Each faces the traffic in the lane nearest to it. If two directions are about as near, it goes by which way the sign is turned on the drawing. No
  entry signs face the drivers who may not enter.
- A plate drawn just under a sign shares its post. A sign drawn at a signal pole goes on the pole.
- Signs from the tabs are drawn large on a plan, so here they are their usual size for a 30 mph road: 750 mm triangles and 600 mm circles. Signs
  from the Sign Builder are the size they were made. They are 2.1 m above the ground, or lower for temporary signs and big ones on two posts.
- A survey's sign symbol only says where a sign is, so it is shown as a plain grey plate.
- Signs drawn on the edge of a lane are moved just off it, and those more than 30 m from any lane are left out, as they may be in a key.
- Temporary signs stand on a folding frame. Where the Road Sign Symbol is drawn beside one, as the Street Works layouts do, the sign stands at the symbol.
- Box signs are part of their signal head, inside its white border, lit, as 300 mm squares: the top ones level with the amber and the bottom ones with the green. Left and right
  are as the driver sees them. Your own words appear in black on white.

**Checks**, in the drive's buttons, looks at whether drivers can see the signals.

![An HGV hiding one of the two signals ahead](docs/drive_checks.png)

- **During a drive** a ring goes round each signal ahead: green if the driver can see it, orange if a vehicle hides it, red if something fixed
  does, and grey if it is off to the side. The coloured lines under the time bar show the same for the whole drive, one line for each head.
- **For every lane with signals** it steps back from the stop line a metre at a time, and compares what it finds with the Traffic Signs Manual,
  chapter 6: at least two heads, one of them a primary (3.1.1); the distance the primary is seen from (table 5-1); where the primary stands
  (3.1.2); a signal in view from the stop line, within 30° and 50 m (3.1.6); and the distance the stop line is seen from (table 2-1).
- A tick meets the manual, a cross does not, and a question mark needs a look, for example when the lane is drawn shorter than the distance
  wanted. **Show** stops the drive at that spot, so you can see for yourself.
- Set the 85th percentile speed, from 20 to 40 mph, whose eyes to look through, and how high they are. **Print** prints the checks, or saves a PDF.
- An outline with a Thickness, such as those from Real buildings, is as high as that. The rest go by their layer.
- **What blocks the view** is anything drawn on a layer with BUILD, WALL, HEDGE, FENCE or HOARD in its name. It is taken as 6 m high for a
  building, 2.4 m for a hoarding, 2 m for a wall or hedge and 1.8 m for a fence, until you put in the real heights. 0 leaves a layer out.
- A head counts as hidden once its green cannot be seen, or when it is turned more than 45° away. Heads are for the lane whose phase they show,
  and are primary or secondary as their block says.
- The drawing's signs count as something fixed that can hide a signal.
- It leaves out slopes, poles, trees and parked vehicles, so it helps you find problems but does not prove a junction is clear. Check on site.

The cars, the van and the single-deck bus are by Michael van Bonn, [3dcity.live](https://github.com/mvb78/3dcity-assets). The double-deck bus and
the lorry's cab are "Double-Decker Bus" and "Tractor Unit" by [vinish.dev](https://vinish.dev/free-3d-models/). Both sets are under
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). They have been changed: made simpler, mirrored to be right-hand drive with the doors
on the left, and given yellow rear number plates. The credit is also inside every page that is saved. The trailer was drawn for Mini Signals.

It is an illustration, and the report's figures are the ones to use:

- Your hourly flows are shared out at random times, the same each time the same model is played.
- Vehicles leave a queue at the lane's saturation flow, and turn in gaps set to match the slope and intercept below. Tests that
  overload each approach in turn let through within about 15% of the calculated capacity, or 30% on small shared lanes with right turns.
- Its average delay comes out about a quarter lower than the calculated one, which allows for a whole hour of ups and downs in the traffic.
- Vehicles approach at 30 mph and slow down for bends. Round a roundabout without signals they drive at what its bends allow, up to 20 mph:
  about 15 mph on a small one, and less when it is busy. Their back wheels follow the same line as the front ones, so it does not show whether
  a long vehicle can make a turn.
- Vehicles choose their way at each junction from its own turning flows, so a single vehicle is not following one route from the matrix.
- Now and then two vehicles brush past each other where paths cross; it is not a safety check.

### Real buildings

**Buildings**, in the main window, brings the real buildings round the junction into the drawing, so that the 3D drive shows them and its
checks count them.

1. If the drawing is in Ordnance Survey coordinates, it knows where to look. If not, type a postcode, a grid reference or a latitude and
   longitude and press **Find it**. Click a place on the map, then the same place in CADCraft, and do it again for a second place well away
   from the first. Corners of buildings are best. This is kept in the drawing; **Match again** starts over.
2. Choose how far from the junction to look, and press **Find**. The map shows the buildings with their heights in metres, and your model on top:
   brown ones were measured, yellow ones have a height on the map, and purple ones are taken as 6 m. Drag the map to move it and turn the wheel to zoom.
3. Press **Add**. They go on the layer `MS_Buildings`, and one Undo takes them out. Buildings that are there already are not added twice.

- Each is an outline whose **Thickness** is its height. Change it in Properties, or move or erase the outline, as you would anything else.
  Any closed polyline of your own on a layer with BUILD in its name works the same way.
- The outlines are from OpenStreetMap. The heights are from the Environment Agency's laser survey, which covers nearly all of England. Elsewhere, and for
  buildings newer than the survey, the height is the map's own, or a guess of 6 m.
- Pitched roofs are worked out from the same survey: which way the ridge runs, how steep it is, and any lower part at the back. The Thickness is the
  middle height of the whole building, so changing it moves the roof up or down with the walls. Small buildings with no survey get a usual house roof.
  Yours have flat tops. The checks take each wall as high as it is drawn.
- **Windows, doors, chimneys and most of the brick, stone and render are made up**, to look like a street. They are not what is really there. The same building
  always looks the same. To choose the colour of its walls, give the outline that colour in Properties, in place of ByLayer.
- Outlines added before roofs came in (30 December 2026) get a usual roof. To have them measured, erase them and press **Add** again.
- The ground is level, so a building up or down a hill is not raised or lowered.
- OpenStreetMap is drawn by volunteers. Outlines can be missing, out of date or a metre or so out. Do not set anything out from them.
- It needs the internet. Only the area is sent to OpenStreetMap and the Environment Agency, and a postcode to postcodes.io.
- Both ask to be credited. The 3D drive does it for you. On a drawing you issue with the buildings showing, add:
  "Building outlines © OpenStreetMap contributors (ODbL). Heights © Environment Agency (Open Government Licence)."

### Signal control

**Control** compares fixed times with signals that respond to traffic, at one junction. It opens from the palette or from Animate. It is for trying
ideas: a test in this program's own simulation, not proof for a design or settings for a real controller. The calculated results and the report
always use the fixed times.

![The Signal Control window](docs/control.png)

- **Fixed time**, **Actuated** or **Look-ahead** chooses what Animate, videos and the 3D drive show for this junction. It is kept in the drawing.
- **Actuated** is vehicle actuation. A green is held while vehicles keep coming, and ends at a gap or at its longest green. Stages nobody asks for
  are missed out, and with nobody waiting the signals stay as they are. A phase cut off by its longest green asks to come back. Walkers press a
  button when they reach the kerb. Least greens, intergreens and phase delays are always those set in Signals.
- **Look-ahead** plans. It keeps a list of the vehicles on their way in each lane, and twice a second plays forward what would happen if this stage
  ended now, or after each vehicle it has seen, with the other stages in every order. It takes the one with the least delay, stops and waiting on
  foot. Stages may run in any order. Least greens, intergreens and phase delays are kept here too.
- **Detectors** for actuated signals start as three loops in each lane, 12, 25 and 39 m from the stop line. Choose loops, magnetometers, radar, video or tracking radar, move them, add
  more, or give one lane its own. Click a detector's small picture to change its kind. **Holds green** is how long a vehicle keeps the green after
  leaving the detector. Loops, magnetometers, video and tracking radar see vehicles that are moving or standing; plain radar sees only moving ones. A short lane's
  detectors go no further back than the short lane.
- **Detectors for look-ahead** are its own: one 100 m back that sees vehicles coming, and one at the stop line that sees them leave. In a shorter lane
  the far one goes at the start of the lane.
- **Tracking** is radar that follows each vehicle, up to 150 m back for look-ahead: where it is and how fast it goes, a little out each time. One does the work of both
  detectors. It is taken to see past other vehicles, which a real one on a low pole may not.
- **Fault** makes the detectors go wrong when the animation starts: **Stuck on**, **Dead**, or **Misses some** (3 vehicles in 10), for all lanes or the one chosen, and the
  nearest, the furthest or all of them. The signals are not told. A triangle marks lanes with a fault.
- **Check detectors** has the signals look for detectors that cannot be right: on through a whole minute of green, on when the road in front is empty, or silent far
  longer than usual. It usually takes one to eight minutes. A lane that could be overlooked is then asked for every time, and one with no good detector left gets the plan's
  green or, for look-ahead, vehicles at the usual rate. A detector that changes again is believed again. Tracking radar drops a vehicle that others drive through. One that only
  misses some is not found out. In heavy traffic a good detector is doubted now and then, which does little harm.
- **Longest wait** and **A walker counts as** are what look-ahead aims for. Once somebody has waited that long, their stage is next. A walker's wait counts
  for more the longer it has been, and three times as much while queues clear in their greens. Raise the number to put walkers first, or lower it for vehicles.
- **Longest greens**, for actuated signals, are counted from when another stage is wanted. **Best limits** tries shorter and longer ones, and keeps those with the least delay.
- **Compare** runs the same vehicles and people through all three, 8 times at each of 50, 75, 100 and 125% of the flows. Click a level for more about it.
  The figure after ± is how far out the difference could be, from how much the runs vary. Where that is too much to tell, it says **not
  clear**. Actuated is set against fixed, and look-ahead against actuated.

For a fair test set the fixed times with **Best cycle** in Signals, and press **Best limits**, before comparing. All linked junctions are compared
together, and lose their offsets when actuated or looking ahead: each junction then works on its own. In Animate, detectors light up when something is on them.

If a vehicle waits at a red for 60 seconds with no detector having seen it, it is let go all the same, and the window says how many there were. A
real controller might leave it there.

Look-ahead was tried on five sample layouts at 50, 100 and 125% of their flows, 9 runs of 20 minutes each, against actuated signals with the better of
two sets of longest greens:

- **Delay** was 16% less on the crossroads at 125%. In ten cases there was no clear difference. In the other four, the linked junctions and the one where walkers
  cross with the traffic, both at 100 and 125%, it was 7 to 10% more.
- **Walkers** waited 12 to 21% less in six of the nine cases that have a crossing, and about the same in the rest.
- **Stops** were up to 24% more in heavy traffic.

So it is not always the better choice: use Compare. It gains most where stages compete for time, and least in light traffic.
Tracking radar gave about the same results as its two loops.

With every detector on the crossroads faulty, 8 runs at 100% (average delay in seconds a vehicle; with good detectors 20 actuated and 18 look-ahead):

| Loops | Actuated, unchecked | Actuated, checked | Look-ahead, unchecked | Look-ahead, checked |
|---|---|---|---|---|
| Dead | 153 | 28 | 90 | 26 |
| Stuck on | 23 | 22 | 17, but walkers wait 70 s | 20, walkers wait 39 s |
| Miss 3 in 10 | 20 | 20 | 20 | 20 |

### How it is worked out

- Intergreens: Traffic Signs Manual chapter 6, Table 6-1, on the path distances, as Mini Signals does. After a pedestrian phase: the time to
  walk the crossing at 1.2 m/s, plus 2 s. Distances past the end of the table (73 m) are given 12 s.
- Effective green starts 2 s after green and ends 3 s after it. Least greens: 7 s for traffic, 4 s for an arrow, 6 s for walkers.
- Queues and uniform delay come from a typical cycle in one-second steps; the random and oversaturation part is added by formula for one hour.
- Right turns that give way use the gaps left by the opposing traffic (intercept 1439, slope 1.09), and up to 2 PCU waiting in the
  junction clear as the lights change (half that with an arrow). Change the 2 with **Can wait past the stop line** in the lane's
  settings.
- Where ahead or left traffic shares the lane, **Others held up behind** says how many turners can wait before the rest of the lane is
  stuck behind them. It starts the same as the number that can wait; set it to 0 where nothing can get past. This is LinSig's
  non-blocking storage, and it matters a lot on one-lane approaches.
- A short lane and the lane that feeds it are worked out together: when either is full back to where they part, nobody gets past. They
  show one degree of saturation and one queue, the longer lane's.
- Spare capacity (PRC) is measured against 90% on the fullest lane.
- Traffic between junctions keeps its platoons, spreading out on the way, when both run the same cycle time.

It is not LinSig. It has been compared with LinSig's own reports, with the same saturation flows, intergreens and greens. Cycle times
were the same.

**LinSig 3** (two four-arm junctions with waiting right turns on every arm, 11 sets of flows and timings, from the published Brigg Link
Road appendices):

| | Furthest from LinSig's capacity |
|---|---|
| Lanes with nothing opposing them, and right turns with a short lane of their own | 2% |
| Right turns sharing the approach's only lane | 15% (half of them within 5%), or 12% high where most of the lane turns right |

The rules for shared lanes were chosen using those junctions, so for them it is not an independent check. `Tools/test_linsig3.py` repeats
the comparison.

**Older LinSig versions** (two four-arm junctions, 2008 and 2011): lanes with nothing opposing them were within 1%. Approaches where right turns
wait for gaps were up to 21% out at normal cycle times, and over 50% out in the worst overloaded case. LinSig 2 is told how much
traffic uses a short lane each cycle; here it is worked out from the turning flows. Its queue also counts every lane of an approach; the
one here is the longer lane's.

Check anything you rely on.

Where right turners can wait beside the queue without holding it up, draw a short right turn lane. Do not raise the number waiting in the
junction instead: that gives too little capacity.

## What is to scale

Lanes, short lanes and their tapers, stop lines, turn arrows and crossings are drawn at true size in the drawing's
units. Turning radii, distances, cruise times, walking times and RR67 saturation flows are measured from them.
Between two stop lines the cruise time covers the whole drive: the exit lane, the connector and the lane up to the second stop line.
Lane numbers, labels, zones and the junction box are symbols, but they are also sized in metres.

Traffic drives on the left. One PCU is taken as 5.75 m.

## Where the model is kept

In the drawing: hidden data on the objects, on layers starting `MS_Model_`. It is saved with the DWG and
CADCraft's own undo works on it. Items can be moved, rotated, copied or erased with CADCraft's commands. **Refresh** then
turns amber: press it to redraw the connectors that join on.

## Not in it yet

Staggered crossings with their halves linked, growth that differs from zone to zone, and choosing routes by delay.

## Files

| File | What it does |
|---|---|
| `TrafficModel.py` | The palette |
| `model.py` | The model, its geometry and its checks; no window or CADCraft in it |
| `signals_window.py`, `cycle_chart.py` | The signals window; its chart of every junction's stages |
| `report.py` | The PDF report; no window or CADCraft in it |
| `signals.py` | Phases, intergreens, timings, queues and delay; no window or CADCraft in it |
| `buildings.py`, `site_panel.py` | Real buildings: the map, the heights and the National Grid; and their page in the window |
| `steps.py` | The checklist: what is done and what comes next |
| `flows.py`, `flows_window.py` | Flows between zones and putting them on the connectors; the Flows window |
| `search.py` | Looks for the best timings in separate processes, so that the window stays free |
| `sim.py`, `anim_window.py` | Traffic driving through one junction or several linked ones, worked out in a separate process; the Animate window that plays it |
| `control.py`, `trials.py`, `control_window.py` | Detectors and signals that respond to them; comparing them with fixed times; the Signal Control window |
| `backdrop.py` | Reads layers of the drawing to show with the animation |
| `signs.py` | Reads the signs in the drawing and their faces, and stands them up in the 3D drive |
| `works.py` | Finds the street works in the drawing for the 3D drive: cones, barriers, the dug area, the works vehicle |
| `drive.py`, `drive.html` | The 3D drive: gathers the road, lining, signals and traffic; the web page that shows them, and checks what drivers can see |
| `vehicles.json`, `Tools/make_vehicles.py` | The 3D vehicles, and what made them from the models credited above |
| `scene.py`, `video.py`, `letters.dat` | What the animation looks like; writing it as an MP4; the letters used in it (from DejaVu Sans) |
| `cad.py`, `TrafficModel.lsp` | The link to CADCraft: drawing, reading back and picking |
| `Tools/make_icons.py`, `Tools/make_letters.py`, `Tools/make_gif.py` | Draw the button pictures, the letters for videos, and the moving picture on this page (need Pillow) |
| `Tools/test_model.py`, `Tools/test_signals.py`, `Tools/test_flows.py`, `Tools/test_steps.py`, `Tools/test_typing.py`, `Tools/test_buildings.py`, `Tools/test_linsig3.py`, `Tools/test_sim.py`, `Tools/test_control.py`, `Tools/test_video.py`, `Tools/test_windows.py`, `Tools/test_backdrop.py`, `Tools/test_drive.py`, `Tools/test_links.py`, `Tools/make_test.py`, `Tools/make_links.py` | Checks, a sample junction, and a sample of two linked ones |
