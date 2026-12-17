# Restart Blob pulse: shrink the blob back to its start size and clear the mosh,
# so the corruption grows out again from a clean frame.

def onPulse(par):
	op('speed_growth').par.resetpulse.pulse()
	op('feedback_mosh').par.resetpulse.pulse()
	return
