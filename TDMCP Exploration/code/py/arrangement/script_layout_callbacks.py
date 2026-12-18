# Builds the row-layout texture for glsl_view (only when the arrangement or view changes).

def onSetupParameters(scriptOp):
	return

def onPulse(par):
	return

def onCook(scriptOp):
	parent.Arrangement.FillLayout(scriptOp)
	return
