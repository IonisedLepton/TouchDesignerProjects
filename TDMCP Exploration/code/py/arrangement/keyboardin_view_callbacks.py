# Keys while the timeline view has focus.
#   Space            play from the start marker / stop      Shift+Space  continue from where it stopped
#   Esc              leave fullscreen
#   F                fit everything in view
#   S                snap on / off
#   T                selected lane: step view <-> curve view
#   Delete / Bksp    delete the selected point (or the selected lane when no point is selected)
#   1 / 2 / 3        curve after the selected point: linear / smooth / hold
#   Ctrl+Z           undo      Ctrl+Y or Ctrl+Shift+Z   redo
#   Ctrl+1 / Ctrl+2  grid finer / coarser (beats mode)     Ctrl+4  fixed grid <-> auto

CURVE_KEYS = {'Digit1': 'linear', 'Digit2': 'smooth', 'Digit3': 'hold',
			  'Numpad1': 'linear', 'Numpad2': 'smooth', 'Numpad3': 'hold'}

def onKey(dat, keyInfo):
	if not keyInfo.state:
		return
	arr = parent.Arrangement
	ext = arr.ext.ArrangementExt
	code = keyInfo.webCode
	ctrl = keyInfo.ctrl or keyInfo.cmd
	if ctrl and code == 'KeyZ':
		ext.Redo() if keyInfo.shift else ext.Undo()
	elif ctrl and code == 'KeyY':
		ext.Redo()
	elif ctrl and code in ('Digit1', 'Digit2'):
		ext.StepGrid(code == 'Digit1')
	elif ctrl and code == 'Digit4':
		ext.ToggleGridAuto()
	elif ctrl or keyInfo.alt:
		return
	elif code == 'Space':
		ext.TogglePlay(resume=keyInfo.shift)
	elif code == 'Escape':
		if arr.op('window_view').isOpen:
			arr.ToggleFullscreen()
	elif code == 'KeyF':
		arr.Fit()
	elif code == 'KeyS':
		arr.par.Snap = not arr.par.Snap.eval()
		arr.Refresh()
	elif code == 'KeyT':
		ext.ToggleLaneMode()
	elif code in ('Delete', 'Backspace'):
		ext.DeleteSelected()
	elif code in CURVE_KEYS:
		ext.SetSelectedCurve(CURVE_KEYS[code])
	return

def onShortcut(dat, shortcutName, time):
	return
