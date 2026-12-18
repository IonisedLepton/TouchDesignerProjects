# Builds the waveform texture (peak / RMS per time slice) from filein_wave.
# Cooks only when the audio file or the tempo changes, never per frame.

def onSetupParameters(scriptOp):
	return

def onPulse(par):
	return

def onCook(scriptOp):
	parent.Arrangement.FillWave(scriptOp)
	return
