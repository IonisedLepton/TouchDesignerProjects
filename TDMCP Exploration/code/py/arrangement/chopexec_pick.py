# + LANE pick mode: any left click in TouchDesigner -> Arrangement.OnGlobalClick
# (only active while picking; the extension turns this DAT on and off).

def onOffToOn(channel, sampleIndex, val, prev):
	parent.Arrangement.ext.ArrangementExt.OnGlobalClick()
	return

def whileOn(channel, sampleIndex, val, prev):
	return

def onOnToOff(channel, sampleIndex, val, prev):
	return

def whileOff(channel, sampleIndex, val, prev):
	return

def onValueChange(channel, sampleIndex, val, prev):
	return
