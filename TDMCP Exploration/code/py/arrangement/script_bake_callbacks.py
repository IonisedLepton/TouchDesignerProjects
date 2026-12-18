# Bakes every lane's breakpoints into one CHOP channel per lane (RES samples per beat).
# Re-cooks only when the arrangement is edited, never during playback.

def onSetupParameters(scriptOp):
	return

def onPulse(par):
	return

def onCook(scriptOp):
	parent.Arrangement.Bake(scriptOp)
	return
