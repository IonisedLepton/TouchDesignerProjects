# ParNudge

A keyboard "value ladder" for any numeric parameter in the project.

You focus a parameter, then nudge it up and down with the arrow keys. Holding a ladder key (Z/X/C/V by default) chooses how big each step is.

| | |
|---|---|
| **Location** | `/project1/parnudge` (a Base COMP with parent shortcut `ParNudge`) |
| **Exported to** | `../Toxes/ParNudge.tox` |
| **Dependencies** | None. It has no inputs or outputs and works on any operator next to it. |

---

## Quick start

1. **Focus a parameter.** Either click its name or value field in any parameter dialog, or hover over it and press **F**.
2. **Nudge it.** Press **↑ / ↓** to move it by the **Base Step** (0.01).
3. **Take bigger steps.** Hold a ladder key while pressing an arrow:

| Hold | Step |
|---|---|
| *(nothing)* | 0.01 (Base Step) |
| **Z** | 0.1 |
| **X** | 1 |
| **C** | 10 |
| **V** | 100 |

If you hold several ladder keys at once, the biggest step wins.

The Status parameter shows the focused parameter and its new value. With **Show in Status Bar** on, the TouchDesigner status bar shows it too.

---

## Behaviour details

- **Which parameters can be nudged:** only numeric ones (Float, Int, XY, XYZ, XYZW, UV, UVW, WH, RGB, RGBA) that are not read-only.
- **Integer parameters** step by at least 1. The step is rounded to the nearest whole number.
- **Clamping:** a parameter's own min/max clamps are respected.
- **Driven parameters are skipped.** A parameter set by an expression, export or bind is left alone, and the status says how many were skipped.
- **Rounding:** values are rounded to 6 decimal places, so repeated nudges don't build up floating-point noise (no `0.30000000000000004`).
- **Arrows with modifiers do nothing.** Ctrl, Alt or Cmd plus an arrow is ignored, so the editor's own shortcuts still work.
- **Tuple parameters (XY, RGB …):** clicking the name focuses the first component. To focus a different one, click that component's value field.
- **Its own parameters are never focused.** ParNudge ignores clicks on its own parameters.
- **Keys work everywhere in TouchDesigner.** The keyboard is read globally, so the arrows nudge no matter which pane has focus. Turn **Active** off when you need the arrows for something else.

---

## Focusing many parameters at once

**Focused Operator** and **Focused Parameter** each take space-separated names, paths and wildcards.

Operators are looked up from ParNudge's parent (`/project1`), and the two fields combine, so every matched parameter on every matched operator is focused. Each one moves by the same step from its own current value.

| Focused Operator | Focused Parameter | Result |
|---|---|---|
| `rgbsplit` | `Amount` | One parameter |
| `rgbsplit level*` | `bright* opacity` | Those parameters on rgbsplit and every op whose name starts with `level` |
| `*` | `Amount` | `Amount` on every operator next to ParNudge |
| `/project1/*` | `tx ty` | Absolute paths work too |

Clicking a parameter replaces this focus. To keep a multi-parameter focus while you click around, turn off **Focus on Click**. The Focus Key (F) still works when Focus on Click is off.

---

## Custom parameters (page "Par Nudge")

| Parameter | Default | Notes |
|---|---|---|
| Active | On | Master on/off for the keyboard and click handling |
| Focus on Click | On | When on, clicking a parameter focuses it |
| Focus Key | `f` | Hover over a parameter and press this key to focus it. Leave empty to disable. |
| Base Step | 0.01 | Step size when no ladder key is held |
| Ladder Keys | `zxcv` | One character per rung |
| Ladder Steps | `0.1 1 10 100` | Step sizes, paired with the Ladder Keys by position |
| Show in Status Bar | On | Also show messages in TouchDesigner's status bar |
| Focused Operator | | Set by clicking, or type names, paths or wildcards |
| Focused Parameter | | Names or wildcards |
| Status | | The last action |

**Changing the ladder:** Ladder Keys and Ladder Steps are paired by position, so to add a rung, extend both. For example, keys `zxcvb` with steps `0.1 1 10 100 1000`. A step that isn't a valid number is treated as 1.

---

## Python API

```python
pn = op('/project1/parnudge')

pn.Focus(op('rgbsplit').par.Amount)   # focus one parameter (returns False if it isn't numeric)
pn.Nudge(+1)                          # one step up at the current ladder rung
pn.Nudge(-1)                          # one step down
pn.Targets()                          # list of the Par objects currently focused
pn.Step()                             # current step size
```

You can call `Nudge` from MIDI, OSC or a CHOP Execute DAT to drive the ladder from a controller.

---

## Network

| Operator | Role |
|---|---|
| `ParNudgeExt` | The extension (all the logic) |
| `keyboardin_nudge` (+ `_callbacks`) | Every key press and release → `OnKey`. Active is tied to **Active**. |
| `mousein_click` → `null_mouse` → `chopexec_click` | Global left-click detection → `OnClick`, which focuses the parameter under the mouse |

To find the parameter under the mouse, the extension uses `ui.rolloverPar`. Over a parameter's name, TouchDesigner reports a ParGroup instead, so the extension falls back to `ui.rolloverParGroup` and takes its first value.

### Source files (synced to disk)

```
code/py/parnudge/
  ParNudgeExt.py                  extension
  keyboardin_nudge_callbacks.py   keys → OnKey
  chopexec_click.py               left click → OnClick
```

---

## Using it in another project

1. Drag `Toxes/ParNudge.tox` into the network where your operators live. Wildcards resolve from its parent.
2. Click a parameter and press the arrows.

It needs nothing else.
