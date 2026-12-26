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
4. **Give Way**: click the movement that gives way, then the one it gives way to.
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
- **Intergreens** are measured from the drawing. Click one to see where the two paths meet, or to type your own.
- **Cycle** plots spare capacity and delay for each cycle time. Click one to use it.
- **All stages**, at the bottom left, opens one chart of every junction's stages, stage changes, intergreens and phases over the cycle, each
  junction at its offset. The dotted lines are the times stages start and end. It follows as you change timings. Drag a
  junction left or right to change its offset, with the total delay shown as you go; click one to work on it.

  ![The All stages chart](docs/all_stages.png)

- **Stage Diagram from Model**, on the ribbon's Staging tab, draws every period's stages as a stage diagram with that tab's blocks.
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
  calculated results and the report still have the crossing in every cycle.

**People** walk over each crossing, at the flow typed in for it, or 60 an hour where there is none (marked * in the window). They wait at the
kerb, step out while their green lasts, and never walk in front of a vehicle. A crossing with no phase letter has people crossing in the gaps
in the traffic; vehicles do not stop for them. When the traffic builds up from a percentage, so do the people.

**Layers** shows layers of your own drawing over the road, such as kerbs or lining. Tick them in the list, or select something in CADCraft and
press **From selection**. They follow the drawing when it changes, and appear in videos. Curves, line types, polyline widths, hatches and
blocks are shown; words are not. Only the area around the junction is read, up to 6000 objects.

**Video** saves an MP4 of what the window shows, from the beginning or from the yellow marker, at the chosen speed. Zoom and move the plan
first. It needs no other program. Expect about 25 MB for each minute of video.

It is an illustration, and the report's figures are the ones to use:

- Your hourly flows are shared out at random times, the same each time the same model is played.
- Vehicles leave a queue at the lane's saturation flow, and turn in gaps set to match the slope and intercept below. Tests that
  overload each approach in turn let through within about 15% of the calculated capacity, or 30% on small shared lanes with right turns.
- Its average delay comes out about a quarter lower than the calculated one, which allows for a whole hour of ups and downs in the traffic.
- Vehicles approach at 30 mph and slow down for bends. Their back wheels follow the same line as the front ones, so it does not show whether
  a long vehicle can make a turn.
- Vehicles choose their way at each junction from its own turning flows, so a single vehicle is not following one route from the matrix.
- Now and then two vehicles brush past each other where paths cross; it is not a safety check.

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
| `steps.py` | The checklist: what is done and what comes next |
| `flows.py`, `flows_window.py` | Flows between zones and putting them on the connectors; the Flows window |
| `search.py` | Looks for the best timings in separate processes, so that the window stays free |
| `sim.py`, `anim_window.py` | Traffic driving through one junction or several linked ones, worked out in a separate process; the Animate window that plays it |
| `backdrop.py` | Reads layers of the drawing to show with the animation |
| `scene.py`, `video.py`, `letters.dat` | What the animation looks like; writing it as an MP4; the letters used in it (from DejaVu Sans) |
| `cad.py`, `TrafficModel.lsp` | The link to CADCraft: drawing, reading back and picking |
| `Tools/make_icons.py`, `Tools/make_letters.py`, `Tools/make_gif.py` | Draw the button pictures, the letters for videos, and the moving picture on this page (need Pillow) |
| `Tools/test_model.py`, `Tools/test_signals.py`, `Tools/test_flows.py`, `Tools/test_steps.py`, `Tools/test_linsig3.py`, `Tools/test_sim.py`, `Tools/test_video.py`, `Tools/test_backdrop.py`, `Tools/test_links.py`, `Tools/make_test.py`, `Tools/make_links.py` | Checks, a sample junction, and a sample of two linked ones |
