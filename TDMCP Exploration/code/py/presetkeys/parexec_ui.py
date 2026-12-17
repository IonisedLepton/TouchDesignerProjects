# Recall / Store / Delete pulses on the PresetKeys COMP act on the "Slot" parameter.
# Store uses "Slot Name" (if filled) as the slot's name.

def onPulse(par):
	comp = par.owner
	slot = comp.par.Slot.eval()
	if par.name == 'Recall':
		comp.Recall(slot)
	elif par.name == 'Store':
		comp.Store(slot, comp.par.Slotname.eval() or None)
	elif par.name == 'Delete':
		comp.Delete(slot)
	return
