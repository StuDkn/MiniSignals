# Controller Forms

Fills in a copy of the ITS1827E traffic signal controller specification (Rev 1.04, an Excel workbook) from the drawing that is open in CADCraft and its Traffic Model.

The forms are the publisher's copyright and are not part of Mini Signals. Download your own copy.

## Using it

![The Controller Forms window after filling in](docs/window.png)

1. Press **Controller Forms** on the Tables and Schedules tab. The first time, it asks where your blank forms are, and remembers.
2. With more than one junction in the Traffic Model, choose one: each controller has its own workbook.
3. Check the details. What the title block says is there already, and your own details are remembered. **Minimum intergreen (s)**, 5 unless you change it, goes on Form IX in the same positions as the intergreens on Form VIII; leave it empty to leave Form IX blank.
4. In the table of sections, untick any under **Fill in** that you want left blank, and tick any under **Hide** that you do not want in the workbook. Sections the drawing has something for start ticked; a dash means there is nothing to put in. The tick at the top of **Hide** hides every section that is not being filled in. Continuation sheets go with their section. **Hide spare** keeps a section but hides its continuation sheets that have nothing on them once the forms are filled in, such as Form V(b). Hidden sheets are still in the workbook, and Excel's Unhide shows them again.
5. Press **Fill in** and choose where to save. The blank forms are never changed.

## Choosing the area for the site layout

The site layout on Form IV shows all the signals and loops, unless you choose the area yourself:

1. Press **Layout area**.
2. In CADCraft, click the top left corner of the area. Move down and right until the box covers it, then click again. The box keeps the shape of the space on the form.
3. Press Enter, or click, to use the box. To undo, type U and press Enter, here or while moving the mouse, and start again from the first corner. Press Esc there, or **Stop** in the window, to give up.
4. Press **Fill in**, or **Update one** and then Form IV if the workbook is filled in already.

The form shows just what is in the box, and it fills the space. The box is taken off the drawing again. The box is remembered for each junction of a saved drawing. **Automatic** forgets it and shows all the signals and loops again.

## What the window lists

The window lists what was filled in and from where, the usual values that were used, anything that does not agree, and what is still to fill in. The same list is saved beside the workbook, and what needs checking is on Form III.

## Updating one form

When something changes after the workbook has been filled in, **Update one** fills in just one form again and leaves every other one as it is.

![Choosing the form to update](docs/update.png)

1. Save and close the workbook, then press **Update one**. It reads the drawing again and compares it with the workbook last filled in for this junction; **Workbook** chooses another.
2. Choose a form. Those marked **needs updating** do not match the drawing, because it has changed or because the form was changed by hand. Continuation sheets go with their form.
3. Press **Update**. The workbook keeps its name, and the one before is kept beside it, ending in "previous".

Everything the drawing has a value for is put back, even where it was typed over, and the pictures are drawn again. What was typed in cells that the drawing has nothing for is kept. The window lists both. To know which those are, Mini Signals keeps a record of what it filled in inside the workbook. A workbook filled in before there was a record can be updated too, but nothing old is taken out of it: the cells to check are listed.

## Where things come from

| From | Forms |
|---|---|
| Traffic Model | Stage diagrams (V), phases (VI), conflicts and intergreens (VII, VIII), phase delays (XI), use of stages (XII), maxima (XVII), timing plans (XXI), pedestrian periods (XXVII) |
| Drawing | Site layout (IV), types of phase, detectors (XVIII), speed loops (XX), tactile signals, quantities (XXXII) |
| Drawing, with no model | Stage diagrams from the Staging tab, phase letters, intergreen labels, nearest road names |

On Form XVIII(a), **Location / Title** is just the name on the loop's label, such as AIN1, and **Special Instructions** is its distance from the stop line, such as 77m FSL.

Engineering choices, such as extension times, start-up stages, prohibited moves and lamp monitoring, are left for the designer. Everything filled in must be checked by the designer.

## Files

`ControllerForms.py` is the window, `gather.py` works out the specification, `forms.py` puts it into the forms, `update.py` fills in one form again, and `book.py` edits the workbook without disturbing its locks, notes and lists. `ControllerForms.lsp` reads the drawing. It needs only Python, and the `TrafficModel` and `Shared` folders beside it.

`python3 Tools/test_forms.py blank.xlsx` runs the tests, and `Tools/check_filled.py blank.xlsx filled.xlsx` checks a filled-in workbook.
