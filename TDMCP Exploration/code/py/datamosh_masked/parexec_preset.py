# Applies a look from the Datamosh COMP's Preset menu.
# Choosing "Custom" leaves the current values alone, so you can tweak freely.
# After applying a preset, the mosh feedback is reset so the look starts from a clean frame.

BASE = {
	'Refresh': 0.0, 'Blockrefresh': 0.002, 'Rate': 8.0,
	'Blocksize': 16.0, 'Flowspread': 4.0, 'Displace': 1.5, 'Threshold': 0.3,
	'Drift1': 0.0, 'Drift2': 0.0, 'Residual': 0.6, 'Decay': 0.0,
}

PRESETS = {
	'default': {},
	'classic': {'Refresh': 0.0, 'Blockrefresh': 0.0, 'Threshold': 0.5, 'Residual': 0.3},
	'bloom':   {'Blockrefresh': 0.01, 'Rate': 4.0, 'Blocksize': 56.0, 'Flowspread': 8.0,
	            'Displace': 3.0, 'Residual': 0.8},
	'liquid':  {'Refresh': 0.02, 'Blockrefresh': 0.0, 'Blocksize': 4.0, 'Flowspread': 6.0,
	            'Displace': 2.5, 'Threshold': 0.0, 'Residual': 0.4},
	'melt':    {'Refresh': 0.01, 'Blockrefresh': 0.0, 'Displace': 1.0, 'Drift2': -2.0,
	            'Residual': 0.5, 'Decay': 0.005},
	'rewind':  {'Blockrefresh': 0.005, 'Blocksize': 24.0, 'Displace': -3.0, 'Residual': 1.0},
	'ghost':   {'Blockrefresh': 0.0, 'Displace': 1.0, 'Residual': 1.5, 'Decay': 0.03},
}


def onValueChange(par, prev):
	name = par.eval()
	if name not in PRESETS:
		return
	comp = par.owner
	values = dict(BASE)
	values.update(PRESETS[name])
	for parName, value in values.items():
		comp.par[parName] = value
	op('feedback_mosh').par.resetpulse.pulse()
	return
