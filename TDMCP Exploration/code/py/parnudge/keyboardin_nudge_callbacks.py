# Every key press/release goes to the ParNudge extension (arrows nudge, ZXCV pick the ladder rung).

def onKey(dat, keyInfo):
	parent.ParNudge.OnKey(keyInfo)
	return

def onShortcut(dat, shortcutName, time):
	return
