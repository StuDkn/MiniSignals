# Controller Forms

Fills in a copy of the ITS1827E traffic signal controller specification (Rev 1.04, an Excel workbook) from the drawing that is open in CADCraft and its Traffic Model.

The forms are the publisher's copyright and are not part of Mini Signals. Download your own copy.

## Using it

![The Controller Forms window after filling in](docs/window.png)

1. Press **Controller Forms** on the Tables and Schedules tab. The first time, it asks where your blank forms are, and remembers.
2. With more than one junction in the Traffic Model, choose one: each controller has its own workbook.
3. Check the details. What the title block says is there already, and your own details are remembered.
4. In the table of sections, untick any under **Fill in** that you want left blank, and tick any under **Hide** that you do not want in the workbook. Sections the drawing has something for start ticked; a dash means there is nothing to put in. The tick at the top of **Hide** hides every section that is not being filled in. Continuation sheets go with their section. **Hide spare** keeps a section but hides its continuation sheets that have nothing on them once the forms are filled in, such as Form V(b). Hidden sheets are still in the workbook, and Excel's Unhide shows them again.
5. Press **Fill in** and choose where to save. The blank forms are never changed.

The window lists what was filled in and from where, the usual values that were used, anything that does not agree, and what is still to fill in. The same list is saved beside the workbook, and what needs checking is on Form III.

## Where things come from

| From | Forms |
|---|---|
| Traffic Model | Stage diagrams (V), phases (VI), conflicts and intergreens (VII, VIII), phase delays (XI), use of stages (XII), maxima (XVII), timing plans (XXI), pedestrian periods (XXVII) |
| Drawing | Site layout (IV), types of phase, detectors (XVIII), speed loops (XX), tactile signals, quantities (XXXII) |
| Drawing, with no model | Stage diagrams from the Staging tab, phase letters, intergreen labels, nearest road names |

Engineering choices, such as extension times, start-up stages, prohibited moves and lamp monitoring, are left for the designer. Everything filled in must be checked by the designer.

## Files

`ControllerForms.py` is the window, `gather.py` works out the specification, `forms.py` puts it into the forms, and `book.py` edits the workbook without disturbing its locks, notes and lists. `ControllerForms.lsp` reads the drawing. It needs only Python.

`python3 Tools/test_forms.py blank.xlsx` runs the tests, and `Tools/check_filled.py blank.xlsx filled.xlsx` checks a filled-in workbook.
