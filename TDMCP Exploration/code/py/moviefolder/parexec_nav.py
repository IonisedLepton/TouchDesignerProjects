# Previous / Next Clip pulses step the Clip Index, wrapping around the folder.

def onPulse(par):
	comp = par.owner
	count = max(comp.op('folder_movies').numRows - 1, 1)
	step = 1 if par.name == 'Next' else -1
	comp.par.Index = (comp.par.Index.eval() + step) % count
	return
