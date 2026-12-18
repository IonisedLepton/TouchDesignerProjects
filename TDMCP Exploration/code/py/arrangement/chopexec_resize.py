# The view was resized (window opened/closed, viewer resized): re-place the text labels.

def onValueChange(channel, sampleIndex, val, prev):
	run('parent.Arrangement.Refresh()', delayFrames=1, fromOP=me)
	return

def onOffToOn(channel, sampleIndex, val, prev):
	return

def whileOn(channel, sampleIndex, val, prev):
	return

def onOnToOff(channel, sampleIndex, val, prev):
	return

def whileOff(channel, sampleIndex, val, prev):
	return
