# Arrangement UI parameters -> extension calls.

REDRAW = ('Viewstart', 'Viewlength', 'Laneheight', 'Scrolly', 'Play', 'Loop', 'Loopstart', 'Loopend', 'Grid', 'Showwave', 'Waveaudio', 'Audiooffset')

def onValueChange(par, prev):
	comp = par.owner
	if par.name == 'Locate':
		comp.Locate(par.eval())
	elif par.name == 'Timebase':
		comp.OnTimebaseChange(prev)
		comp.Refresh()
	if par.name in ('Loop', 'Loopstart', 'Loopend'):
		comp.op('script_bake').cook(force=True)     # loop end can extend the baked length
	if par.name in REDRAW:
		comp.Refresh()
	return

def onPulse(par):
	comp = par.owner
	if par.name == 'Rewind':
		comp.Rewind()
	elif par.name == 'Addlane':
		comp.AddLane(comp.par.Track.eval() or 'Track 1', comp.par.Laneop.eval(), comp.par.Lanepar.eval())
	elif par.name == 'Releaseall':
		comp.ReleaseAll()
	elif par.name == 'Fullscreen':
		comp.ToggleFullscreen()
	elif par.name == 'Openpane':
		comp.OpenPane()
	elif par.name == 'Openwindow':
		comp.OpenWindow()
	return
