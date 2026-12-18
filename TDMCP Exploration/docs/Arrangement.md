# Arrangement

An Ableton-style automation timeline for TouchDesigner parameters.

**Location:** `/project1/arrangement` (a Base COMP, parent shortcut `Arrangement`)

**What it does:** you organise **tracks**. Each track holds **lanes**, and each lane automates one parameter anywhere in the project. You draw breakpoints on a timeline, and a playhead moves through them, locked to TouchDesigner's global tempo.

**Self-contained:** it has no inputs or outputs and does not depend on any other component in the project (parnudge, presetkeys and the rest).

---

## Concepts

| Term | Meaning |
|---|---|
| **Track** | A named group, such as "Look" or "Mosh". It is purely organisational and has a colour. |
| **Lane** | Belongs to one track and drives one parameter (`op` + `par`). It has a min/max display range and can be turned on or off. It is shown either as a **curve** or as **steps** (on/off cells). |
| **Point** | A breakpoint in a lane: `beat`, `value`, and `curve`. The curve is the shape *leaving* the point: `linear`, `smooth` or `hold`. |
| **Time** | Always stored in **beats**. BPM comes from TouchDesigner's global tempo (`root.time.tempo`). **Timebase** changes only how times are displayed and typed (beats or seconds). |

### How playback works (no per-frame Python)

1. Every edit re-bakes all the curves into a CHOP (`script_bake`), at 32 samples per beat.
2. `speed_playhead` runs the playhead. It loops when **Loop** is on.
3. `lookup_values` reads every lane at the playhead and feeds `null_values`.
4. Each automated parameter gets an expression: `op('…/null_values')['l3']`.
   - A lane is **bound** when it is enabled and has at least one point.
   - Otherwise the parameter is **released**: it goes back to a constant and keeps its current value.

Python runs only when something changes (edits, zoom, scroll, transport state), never every frame.

---

## Using the view

The visual editor lives in `arrangement/view`, a Container COMP. To work in it, choose one of:
- **Docked pane:** click **PANE** in the header, or pulse **Open Pane (docked)** on the View page. This splits the network editor and shows the view in a Panel pane below it. Drag the divider to resize. Click **CLOSE PANE**, or pulse again, to close it.
- **Window:** pulse **Open View Window**, which opens a 1400×800 window that you can resize.
- **Fullscreen:** pulse **Fullscreen**.

Only one of these is open at a time, because each one sets the view's size. Opening the window or fullscreen closes the pane, and opening the pane closes the window.

The view follows the pane or window size and renders at your monitor's DPI scale, so it stays sharp on a 4K screen at 250% scaling.

### Layout

- **Header bar:** the buttons, the BPM, and the live position readout.
- **Ruler:** bar/beat or seconds labels. The loop region is shaded.
- **Name column (left):** track headers in the track colour, with the lanes listed under them as `op:par`, plus each lane's min/max range.
- **Plot:** the curves, the points and the playhead.

### Header buttons

| Button | Action |
|---|---|
| **PLAY / STOP** | Same as Space: plays from the start marker, or stops. |
| **\|<** | Rewind: goes to the loop start if looping, otherwise to 0. |
| **LOOP** | Toggles looping. |
| **BEATS \| SECONDS** | Two-segment timebase switch. The lit (orange) segment is the current mode; click the other one to switch. |
| **FIT** | Zooms so all points (and the loop) fit in the view. |
| **PANE / CLOSE PANE** | Docks the view in a pane below the network editor, or closes that pane. |
| **SNAP** | Toggles snapping to the grid. |
| **−  GRID …  +** | Grid size (beats mode only). **−** is coarser, **+** is finer, and clicking the label toggles between Auto and a fixed size. See [Grid](#grid). |
| **+ TRACK** | Creates "Track N" and selects it. |
| **+ LANE** | Arms **pick mode** (the button turns orange and reads **PICKING**). See below. |
| **FULLSCREEN / EXIT FULL / CLOSE** | Toggles fullscreen, or closes the view window. |

### Mouse

| Gesture | Where | Action |
|---|---|---|
| Click | Empty lane area | Adds a point (snapped). Keep holding and drag to place it. |
| Click + drag | A point | Moves it. It can't pass its neighbours. Values on integer and toggle parameters are rounded. |
| Ctrl while dragging or adding | Plot | Turns snapping off temporarily. |
| Shift + drag | Lane | **Pencil:** draws points along the grid and replaces the points it passes over. Add Ctrl for a finer grid (¼ step). |
| Double-click | A point | Cycles its curve: linear → smooth → hold. |
| Right-click | A point | Deletes it. |
| Right-click | Lane name | Turns the lane on or off. |
| Click | **STEPS / CURVE** badge (name column) | Switches the lane between step view and curve view. |
| Click | Lane name | Selects the lane. |
| Click | Track header | Selects the track. |
| Click / drag | Ruler or waveform row | Scrubs the playhead. |
| Ctrl + drag | Waveform row | Slides the audio (Audio Offset). Add Shift for fine moves. |
| Alt + drag | Plot | Pans the timeline. |
| Wheel | Plot | Zooms around the mouse. |
| Shift + wheel | Plot | Pans left and right. |
| Wheel | Name column | Scrolls the lanes up and down. |

> **Trackpad note:** TouchDesigner receives no horizontal scroll events, so sideways two-finger swipes do nothing. Use **Alt+drag** or **Shift+wheel** to pan instead.

### Start marker (Ableton style)

Play always starts from the **start marker**: the last place you put the playhead, by clicking or dragging on the ruler or waveform row, with **|<**, or with `Locate()`. Stop and press Space again and you're back at the same spot, which is handy for repeating a section. **Shift+Space** continues from where it stopped instead.

The marker is kept in the component's storage, so it survives extension reloads and saving.

### Waveform row

Set **Waveform Audio** (View page) to an Audio File In CHOP, and its file is drawn as a waveform row pinned under the ruler. It stays visible while you scroll the lanes, so you can line steps up with drum hits.

- **Drawing:** peaks are drawn as a grey outline, with a brighter loudness (RMS) core so transients stand out. Levels are normalised to the file's loudest peak. The grid and playhead run through the row.
- **Scrubbing:** click or drag in the row to scrub, like the ruler.
- **Formats:** **WAV and AIFF**, any bit depth (including 32-bit float), any channel count and any sample rate. The file is read whole by a File In CHOP. MP3 and other compressed formats show no waveform.
- **Tempo:** the song's tempo is assumed to match TouchDesigner's BPM. An offset can't fix a tempo mismatch: the hits drift off the grid lines further into the song.
- **Audio Offset (ms):** where the audio starts relative to beat 0. Positive means the audio starts later, with silence until then; negative means playback starts that far into the file. The waveform row is drawn shifted by the offset, and its label shows it when it isn't 0.
- **Ctrl+drag in the waveform row** slides the audio against the grid; the waveform follows the mouse. Hold Shift as well for fine moves (1/4 speed). Line a kick up with a beat line by eye.

**Syncing an Audio File In CHOP:** set its Play mode to *Specify Index*, Index Unit to *Seconds*, then:

| Audio File In parameter | Expression |
|---|---|
| Index | `op('arrangement').AudioSeconds()` |
| Play | `op('arrangement').AudioPlaying()` |

`AudioSeconds()` is the playhead time minus the offset, never below 0. `AudioPlaying()` is true while the Arrangement plays and the playhead is past the audio's start, so a paused or not-yet-started song stays silent instead of clicking.
- **Detail:** up to 128 slices per beat, capped at 16,384 slices in total, so longer songs get coarser detail when zoomed far in.
- **Show Waveform** hides the row.

### Grid

In **beats mode** the grid can be fixed to a musical size, as in Ableton:

| Grid | Step |
|---|---|
| **Auto** (default) | Follows the zoom level |
| 8 / 4 / 2 / 1 Bars | That many bars, using TouchDesigner's time signature |
| 1/2, 1/4, 1/8, 1/16, 1/32 | Note values. 1/4 = one beat, so 1/16 = ¼ beat. |

- **Snapping and pencil:** both use the exact grid step. With the pencil, Ctrl still divides the step by 4, and Ctrl while dragging still places points freely.
- **Dense grids:** if a fixed step would draw lines closer than 5 px when you're zoomed out, only every 2nd, 4th … line is drawn. Snapping still uses the exact step.
- **From Auto:** **+** / **−** step from the fixed size closest to what Auto is showing.
- **Seconds mode:** the grid is always Auto, and the grid control is hidden.

### Step lanes

Step lanes work like a drum sequencer or piano roll for on/off parameters. Each grid step is a cell, and a lit cell means **on (1)**; an unlit cell means **off (0)**.

| Gesture | Action |
|---|---|
| Click a cell | Flips it on or off |
| Click + drag | Paints across cells. The first cell decides whether the drag paints on or erases. |
| Right-click a cell | Erases it |
| Click the **gate %** label | Gate 100 → 90 → 75 → 50 → 25 → 100 %. Right-click goes the other way. |

- **Which lanes:** toggle parameters start as step lanes. You can switch any lane (float or int too) with the **STEPS / CURVE** badge or the **T** key. On means 1 and off means 0, whatever the parameter's range.
- **Cell size:** cells follow the grid, so set a fixed size (for example 1/16) with the [Grid](#grid) control. With Auto, the cell size changes as you zoom.
- **Height:** step lanes are compact (28 px) so many fit on screen. Curve lanes use **Lane Height**.
- **Gate length (per lane, default 100%):** how much of each step a lit cell stays on.
  - At **100%**, neighbouring cells merge into one held block, so the parameter stays on across them.
  - Below 100%, each cell is its own pulse, on for that share of the step and then off. Four lit cells become four separate on/off hits, which is what you want for anything that reacts to off → on (strobes, triggers).
  - Changing a lane's gate re-applies it to the existing blocks, cell by cell, using the current grid, and it can be undone. Partial cells are rounded up to whole cells. A lane in step view with values other than 0/1 is rewritten to 0/1.
  - Pulses shorter than about 1/32 beat (one bake sample) can't be resolved.
- **Same data as curves:** blocks are stored as ordinary *hold* points, so switching a lane between steps and curve never changes it. Neighbouring on-cells merge into one block, and undo works as usual.
- **Mixed values:** a step lane shows a cell as on wherever the value is ≥ 0.5. Painting in it writes 1 or 0.
- **Anchor at 0:** each edited step lane keeps a point at beat 0, so everything before the first block is off.
- **Pulse parameters** (Reset, Restart …) can't be automated, because they can't be driven by an expression.

### Keyboard (when the view has focus)

| Key | Action |
|---|---|
| Space | Stopped: play from the **start marker**. Playing: stop (the playhead stays where it stopped). |
| Shift + Space | Continue from where playback stopped. |
| Ctrl+Z | Undo (up to 50 steps) |
| Ctrl+Shift+Z / Ctrl+Y | Redo |
| Delete / Backspace | Deletes the selected point. If no point is selected, deletes the selected lane, otherwise the selected track. |
| 1 / 2 / 3 | Sets the selected point's curve to linear / smooth / hold |
| F | Fit |
| S | Toggle snap |
| T | Selected lane: step view ↔ curve view |
| Ctrl+1 / Ctrl+2 | Grid finer / coarser (beats mode) |
| Ctrl+4 | Toggle fixed grid ↔ Auto |
| Esc | Leave fullscreen |

The undo history is held in memory. Reloading the extension (or reopening the project) clears it.

### Adding lanes from the view (pick mode)

1. Optionally select a track (click its header) or a lane on the track you want.
2. Click **+ LANE**. The status bar tells you which track the new lane will go on.
3. Click any parameter, on its name or its value, in any parameter dialog in TouchDesigner.
4. The lane is created and selected, and pick mode turns off.

Details:
- **Target track:** the selected lane's track, otherwise the selected track, otherwise the last track, otherwise "Track 1".
- **Allowed parameters:** only numeric and toggle parameters. Anything else shows a message and pick mode stays on.
- **Ignored clicks:** clicks on empty space, and on the arrangement's own parameters.
- **Cancel:** click **PICKING** again.
- **Tip:** use the docked pane or the view window (not fullscreen), so that a parameter dialog is visible at the same time.

---

## Custom parameters

### Transport

| Parameter | Notes |
|---|---|
| Play | Toggle |
| Return to Start (`Rewind`) | Pulse |
| Position | Read-only text readout of the playhead |
| Locate / Scrub | Setting it jumps the playhead (in Timebase units) |
| Loop, Loop Start, Loop End | Loop region (in Timebase units) |
| Timebase | `beats` / `seconds`. Switching converts the loop and locate values so they stay in the same place. |
| BPM (global) | Shows `root.time.tempo` |
| Status | Last message from the component |

### Lanes

Use these to add lanes without the view: set **Track**, **Operator** and **Parameter**, then pulse **Add Lane**.

| Parameter | Notes |
|---|---|
| Track | Name of the track the lane goes on |
| Operator | The operator to automate |
| Parameter | The parameter name on that operator |
| Add Lane | Pulse |
| Release All Parameters | Hands every automated parameter back as a plain value |

### View

| Parameter | Notes |
|---|---|
| View Start / View Length | The visible window, in beats |
| Lane Height | In px. Default 64. |
| Scroll | Vertical scroll, in px |
| Open Pane (docked) | Pulse. Toggles the docked pane. |
| Open View Window | Pulse |
| Fullscreen | Pulse |
| Snap to Grid | Toggle |
| Grid (beats mode) | Auto, 8 / 4 / 2 / 1 Bars, 1/2, 1/4, 1/8, 1/16 or 1/32 |
| Waveform Audio | An Audio File In CHOP whose WAV or AIFF file is drawn as the waveform row |
| Show Waveform | Toggle |
| Audio Offset (ms) | Where the audio starts relative to beat 0. Ctrl+drag in the waveform row to set it by eye. |

---

## Python API

Call these on `op('/project1/arrangement')`. Times are in the current Timebase units unless you pass `beats=True`.

```python
a = op('/project1/arrangement')

a.AddTrack('Mosh')
lane = a.AddLane('Mosh', op('rgbsplit'), 'Amount')   # -> 'l4' (creates the track if needed)
a.AddPoint(lane, 0, 5)
a.AddPoint(lane, 4, 40, 'smooth')
a.DeletePoint(lane, 4)
a.ClearLane(lane)
a.SetLaneEnabled(lane, False)
a.SetLaneMode(lane, 'steps')            # or 'curve'
a.SetStepRange(lane, 4, 6, True)        # on from beat 4 to 6 (beats)
a.SetLaneGate(lane, 0.5)                # 50% gate, re-applied to the lane's blocks
a.RemoveLane(lane)
a.RemoveTrack('Mosh')

a.Play(); a.Stop(); a.Rewind(); a.Locate(8)
a.TogglePlay()              # like Space: from the start marker, or stop
a.TogglePlay(resume=True)   # like Shift+Space
a.StartMarker()             # beats
a.Tracks(); a.Lanes('Mosh'); a.Points(lane)
a.ReleaseAll()

# view
a.OpenPane(); a.ClosePane(); a.OpenWindow(); a.ToggleFullscreen(); a.Fit(); a.Refresh()
a.Undo(); a.Redo(); a.DeleteSelected(); a.SetSelectedCurve('hold')
a.AddTrackFromView(); a.SetPicking(True)
```

**Private methods:** methods whose names start with `_` are not promoted onto the COMP. Reach them through the extension, for example `a.ext.ArrangementExt._button('play')`.

---

## Data

The arrangement's data is stored in three table DATs inside the COMP and is saved with the `.toe` file. You can edit the tables by hand; call `a.ext.ArrangementExt._changed()` afterwards to re-bake.

| Table | Columns |
|---|---|
| `table_tracks` | `track`, `color` |
| `table_lanes` | `lane`, `track`, `op` (absolute path), `par`, `min`, `max`, `enabled`, `mode` (`curve` / `steps`), `gate` (0.05–1, default 1) |
| `table_points` | `lane`, `beat`, `value`, `curve` |

When a lane is created, its min/max range defaults to the parameter's normalised range (0–1 for toggles). The view widens the range automatically when points fall outside it.

---

## Network

### `/project1/arrangement`

| Operator | Role |
|---|---|
| `ArrangementExt` | The extension (all the logic) |
| `table_tracks`, `table_lanes`, `table_points` | The data |
| `script_bake` (+ `_callbacks`) | Bakes the curves into channels, one per lane |
| `filein_wave` | Reads the Waveform Audio file whole. Its file is set by the `WaveFile()` expression. |
| `constant_rate` → `speed_playhead` → `null_playhead` | The playhead, in beats |
| `lookup_values` → `null_values` | Lane values at the playhead. Bound parameters reference these channels. |
| `parexec_ui` | Turns custom-parameter changes into extension calls |
| `mousein_pick` → `null_pick` → `chopexec_pick` | Global click detection for pick mode. Active only while picking. |
| `window_view` | Window COMP for the view window and fullscreen. The docked pane is created from Python (`OpenPane`) and needs no operator. |
| `view` | The visual editor (Container COMP) |

### `/project1/arrangement/view`

| Operator | Role |
|---|---|
| `script_layout` | Writes a row-layout texture (rgba32float): bands, ranges, colours |
| `script_wave` (+ `_callbacks`) | Peak and RMS per time slice, as a one-row rgba32float texture (input 2 of `glsl_view`). Cooks only when the file changes. |
| `chopto_curves` | The baked curves as a texture |
| `glsl_view` (+ `_pixel`, `_info`) | Draws everything except text. Rendered at window size × DPI scale. |
| `table_text` → `text_labels` | Bright labels: buttons, track and lane names |
| `table_text_dim` → `text_dim` | Dim labels: BPM, ruler, ranges |
| `text_position` → `null_view` | Live position readout. `null_view` is the view's background TOP. |
| `panelexec_view` | Mouse input (lselect, rselect, u, v, wheel) → `OnPanel` |
| `keyboardin_view` (+ `_callbacks`) | Keyboard shortcuts |
| `constant_size` → `chopexec_resize` | Redraws the labels when the view is resized |

### Source files (synced to disk)

```
code/py/arrangement/
  ArrangementExt.py              extension
  parexec_ui.py                  custom-parameter handler
  script_bake_callbacks.py       curve baking
  script_layout_callbacks.py     layout texture
  script_wave_callbacks.py       waveform texture
  panelexec_view.py              mouse
  keyboardin_view_callbacks.py   keyboard
  chopexec_resize.py             resize → Refresh
  chopexec_pick.py               pick-mode click → OnGlobalClick
code/glsl/arrangement/
  glsl_view_pixel.glsl           view shader
```

Edit these files on disk and TouchDesigner reloads them. After changing `ArrangementExt.py`, the extension reinitialises, which clears the undo history and the selection.

---

## Limits and known gaps

- **Arrangement length:** the view can draw curves up to beat 1024 (32,768 texture px ÷ 32 samples per beat). Points beyond that still play back but are not drawn. Every edit re-bakes up to the last point, so a stray point far out makes the timeline longer than needed. The bake is vectorised with numpy, so it costs only a few ms even at about 1600 beats.
- **No horizontal trackpad swipe** (a TouchDesigner limitation). Use Alt+drag or Shift+wheel.
- **Track names** can't be edited in the view yet. Edit `table_tracks` instead.
- **No record mode:** you can't yet write parameter movements in live.
- **Not yet tested with a real mouse:** pick-mode clicks on real parameters.
