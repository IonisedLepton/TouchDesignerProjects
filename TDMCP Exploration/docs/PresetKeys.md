# PresetKeys

A generic preset system in the style of Ableton's "Macro Variations".

It snapshots the parameters of any number of operators (COMPs, TOPs, CHOPs …) into a **slot**. You can then recall the whole snapshot with one key press.

| Key | Action |
|---|---|
| **key** | Recall the slot onto every target operator at once |
| **Shift + key** | Store the current state of every target operator into the slot |

- **Exported to:** `../Toxes/PresetKeys.tox`
- **Parent shortcut:** `PresetKeys`
- **Dependencies:** none. It has no inputs or outputs.

## Instances in this project

| COMP | Controls | Slot keys | Preset file |
|---|---|---|---|
| `/project1/presetkeys_datamosh` | `datamosh` | `1234567890` | `presets/presetkeys_mosh.tsv` |
| `/project1/presetkeys_slicesmear` | `slicesmear` | `[ ] \ '` | `presets/presetkeys_slicesmear.tsv` |

Give every instance its **own** Preset File: each store or delete overwrites the whole file with that instance's table, so two instances sharing one file would wipe each other's presets.

---

## Quick start

1. Drop the COMP in the same network as the operators it will control. Operator paths are stored relative to the COMP's parent.
2. On the **Targets** page, press **+** to add a block, and drag the operator into **Operator**. Add one block per operator.
3. Set up the look you want, then press **Shift+1** to store it in slot 1.
4. Change things, then press **1** to recall the look.

If you prefer the mouse:
1. Set **Slot** (and, optionally, **Slot Name**).
2. Pulse **Store Slot**, **Recall Slot** or **Delete Slot**.

The status bar confirms only stores and deletes. Recalls appear in the Status parameter only, so they stay quiet while you perform.

---

## What gets captured

Each Targets block decides which parameters of its operator belong in the preset:

| Field | Meaning |
|---|---|
| **Operator** | The op to capture. Any family works. |
| **Scope** | Which parameters are candidates (values below). |
| **Include** | Space-separated name patterns to capture (default `*`). Example: `Blob* Displace`. |
| **Exclude** | Patterns that are never stored *or* changed on recall. Example: `Preset Blobrestart`. |
| **Pulses After Recall** | Pulse parameters on this op to fire after a recall. They fire only when **Restart on Recall** is on. Example: clearing a feedback. |

**Scope** values:
- `auto`: the op's custom parameters if it has any, otherwise its built-in ones.
- `custom`: custom parameters only.
- `builtin`: built-in parameters only.
- `all`: both custom and built-in.

These are always skipped:
- Parameters driven by an expression, export or bind. They aren't preset values.
- Pulse, momentary, header, Python, sequence, and operator-reference (OP/COMP/TOP…) parameters.
- Read-only parameters.
- Built-in housekeeping pages: Common, Extensions, Layout, Panel, Children, Drag/Drop, Instance, Look, Clone.
- `externaltox`, `clone`, `pageindex`, and similar housekeeping parameters.

Patterns match both the parameter name and its tuplet name. So `Color` matches `Colorr`, `Colorg` and `Colorb`.

---

## Recall behaviour

- **Morph Time.** When it is above 0, number sliders glide to the new values over that many seconds, with a smoothstep ease. Menus, toggles and strings switch immediately.
- **Driven parameters are left alone.** If a parameter has since been bound to an expression (for example by the Arrangement timeline), recall leaves it as it is.
- **Missing operators or parameters** are skipped silently.
- **Restart on Recall.** When it is on, each target's **Pulses After Recall** fire once the values have been set.
- **Recall applies every row stored under the key.** That includes rows for operators that are no longer on the Targets list.

---

## Keys

- **Slot keys:** each character of **Slot Keys** is one slot. Letters and symbols work too, for example `1234567890qwe` or `[]\'`.
- **Number keys:** Shift + a number key is read as that digit, so **Shift+1** stores slot `1` rather than `!`.
- **Modifiers:** key presses with Ctrl, Alt or Cmd are ignored.
- **Sharing keys:** several PresetKeys COMPs can share keys (one key recalls all of them) or use separate keys.
- **Perform Window Only:** limits the keys to Perform mode, so typing in the editor doesn't fire presets.

---

## Custom parameters

### Page "Preset Keys"

| Parameter | Default | Notes |
|---|---|---|
| Active | On | Master on/off for the keys |
| Perform Window Only | Off | Keys work only in Perform mode |
| Slot Keys | `1234567890` | One character per slot |
| Morph Time (sec) | 0 | Glide time on recall; 0 jumps instantly |
| Restart on Recall | On | Fire the targets' Pulses After Recall |
| Preset File | | Optional `.tsv`, relative to the project folder. Saved on every store and delete, and loaded at startup. |
| Slot | `1` | The slot the buttons below act on |
| Slot Name | | Name given when you pulse Store. Key-press stores keep the slot's existing name, or default to `preset N`. |
| Recall Slot / Store Slot / Delete Slot | | Pulses |
| Status | | The last action |

### Page "Targets"

A sequence of blocks: Operator, Scope, Include, Exclude, Pulses After Recall. See [What gets captured](#what-gets-captured).

---

## Data format

Presets live in `table_presets`, one row per value. If **Preset File** is set, they are also saved to that file.

```
key  name             op          par           value
2    classic crumble  ./datamosh  Iframe        1
2    classic crumble  ./datamosh  Refresh       0.01
```

`op` is relative to the PresetKeys COMP's parent. You can edit the file by hand; call `Load()` (or reopen the project) to read it back in.

Older single-target tables in the wide format (`key | name | <par> …`) are converted automatically to this format.

---

## Python API

```python
pk = op('/project1/presetkeys_datamosh')

pk.Recall('3')
pk.Store('3', 'my name')    # name optional
pk.Delete('3')
pk.Slots()                  # {key: name} for every stored slot
pk.Keys()                   # the slot keys
pk.Targets()                # resolved Targets blocks
pk.Load()                   # reload from the Preset File
```

You can call these from MIDI, OSC, a CHOP Execute DAT, or the Arrangement timeline.

---

## Network

| Operator | Role |
|---|---|
| `PresetKeysExt` | The extension (all the logic) |
| `table_presets` | The stored presets |
| `keyboardin_slots` (+ `_callbacks`) | Key presses → `OnKey`. **Active** and **Perform** are tied to the COMP's parameters. |
| `parexec_ui` | Recall / Store / Delete pulses → extension calls |

### Source files (synced to disk)

```
code/py/presetkeys/
  PresetKeysExt.py                extension
  keyboardin_slots_callbacks.py   keys → OnKey
  parexec_ui.py                   button pulses
```

---

## Known issues

- **Shared preset files overwrite each other.** If two instances point at the same Preset File, a store or delete in one rewrites the file without the other's presets. Always give each instance its own file.
  - The two instances in this project used to share `presetkeys_mosh.tsv`. On 2026-12-17 the slicesmear presets were moved into `presetkeys_slicesmear.tsv`.
