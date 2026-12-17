"""
ParNudge - keyboard value ladder for any numeric parameter.

    Click a parameter      focus it (any operator, any parameter dialog)
    Hover + F              focus the parameter under the mouse (Focus Key, works without clicking)
    Up / Down arrow        nudge the focused parameter by the base step
    hold Z/X/C/V + arrow   nudge by that rung of the ladder (default 0.1 / 1 / 10 / 100)

Ladder Keys and Ladder Steps on the component are paired by position, so you can add rungs
(e.g. keys "zxcvb", steps "0.1 1 10 100 1000").

Focus several parameters at once: Focused Operator and Focused Parameter take space-separated
names, paths and wildcards. Operators are looked up from this component's parent, so
    Focused Operator  *              every operator next to this component
    Focused Operator  rgbsplit level*
    Focused Operator  /project1/*    absolute paths work too
    Focused Parameter Amount bright*
Each match moves by the same step from its own current value. Turn off "Focus on Click" to
keep a multi-op focus while you click around.

Callable from anywhere:
    op('parnudge').Focus(op('rgbsplit').par.Amount)
    op('parnudge').Nudge(+1)        # one step up at the current ladder rung
"""

ARROWS = {'ArrowUp': 1, 'ArrowDown': -1}
NUMERIC_STYLES = ('Float', 'Int', 'XY', 'XYZ', 'XYZW', 'UV', 'UVW', 'WH', 'RGB', 'RGBA')


class ParNudgeExt:

	def __init__(self, ownerComp):
		self.ownerComp = ownerComp
		self.held = set()          # ladder keys currently held down

	# ------------------------------------------------------------------ focus

	@staticmethod
	def _nudgeable(p):
		return p.style in NUMERIC_STYLES and not p.readOnly

	def Targets(self):
		"""Every parameter matched by Focused Operator x Focused Parameter."""
		comp = self.ownerComp
		opPats = comp.par.Focusop.eval().split()
		parPats = comp.par.Focuspar.eval().split()
		if not opPats or not parPats:
			return []
		base = comp.parent()
		seen, ops_ = set(), []
		for pat in opPats:
			for o in base.ops(pat):
				if o.id not in seen and o != comp:
					seen.add(o.id)
					ops_.append(o)
		pars = []
		for o in ops_:
			pars.extend(p for p in o.pars(*parPats) if self._nudgeable(p))
		return pars

	def Focus(self, par):
		if par is None or not self._nudgeable(par):
			return False
		comp = self.ownerComp
		comp.par.Focusop = par.owner.path
		comp.par.Focuspar = par.name
		self._show('Focused {}  {} = {}'.format(par.owner.path, par.name, self._fmt(par.eval())))
		return True

	def OnClick(self):
		"""Left mouse pressed: focus the parameter under the mouse, if it is numeric."""
		if not self.ownerComp.par.Active.eval():
			return
		par = self._parUnderMouse()
		if not self.ownerComp.par.Clickfocus.eval():
			return
		if par is not None and par.owner != self.ownerComp:
			self.Focus(par)

	def OnHoverKey(self):
		"""Focus key pressed: focus the parameter under the mouse (works even with Focus on Click off)."""
		par = self._parUnderMouse()
		if par is None:
			self._show('Hover over a numeric parameter, then press the Focus Key')
		elif par.owner != self.ownerComp and not self.Focus(par):
			self._show('{} is not a numeric parameter'.format(par.name))

	@staticmethod
	def _parUnderMouse():
		"""The parameter under the mouse: its value field, or its name/label.
		Over the name TD reports a ParGroup rather than a Par - take its first value
		(for a tuple like XY, click a single value field to focus that component)."""
		par = ui.rolloverPar
		if par is not None:
			return par
		grp = ui.rolloverParGroup
		if grp is None:
			r = ui.rollover
			if isinstance(r, td.Par):
				return r
			if isinstance(r, td.ParGroup):
				grp = r
		if grp is not None and len(grp) > 0:
			return grp[0]
		return None

	# ------------------------------------------------------------------ ladder

	def _ladder(self):
		keys = self.ownerComp.par.Ladderkeys.eval().lower()
		steps = []
		for s in self.ownerComp.par.Laddersteps.eval().split():
			try:
				steps.append(float(s))
			except ValueError:
				steps.append(1.0)
		return list(zip(keys, steps))

	def Step(self):
		"""Current step size: the biggest held ladder key wins, else the base step."""
		step = None
		for k, s in self._ladder():
			if k in self.held:
				step = s if step is None else max(step, s)
		return self.ownerComp.par.Basestep.eval() if step is None else step

	def Nudge(self, direction):
		pars = self.Targets()
		if not pars:
			self._show('Nothing focused - click a parameter, or check Focused Operator / Parameter')
			return
		base = self.Step()
		moved, driven = [], 0
		for p in pars:
			if p.mode != ParMode.CONSTANT:
				driven += 1          # driven by an expression/export/bind: leave it
				continue
			step = max(1, round(base)) if p.isInt else base
			v = p.eval() + direction * step
			if p.clampMin:
				v = max(v, p.min)
			if p.clampMax:
				v = min(v, p.max)
			p.val = int(round(v)) if p.isInt else round(v, 6)   # avoid 0.30000000000000004 creep
			moved.append(p)
		skipped = '   ({} driven, skipped)'.format(driven) if driven else ''
		if len(moved) == 1:
			p = moved[0]
			self._show('{} {} = {}   (step {}){}'.format(p.owner.name, p.name, self._fmt(p.eval()), self._fmt(base), skipped))
		elif moved:
			owners = len(set(p.owner.id for p in moved))
			self._show('{} {} on {} ops   (step {}){}'.format(
				'+' if direction > 0 else '-', ' '.join(sorted(set(p.name for p in moved))), owners, self._fmt(base), skipped))
		else:
			self._show('All {} focused parameters are driven by expressions/exports - nothing nudged'.format(driven))

	# ------------------------------------------------------------------ input

	def OnKey(self, keyInfo):
		if not self.ownerComp.par.Active.eval():
			return
		key = keyInfo.key.lower()
		focusKey = self.ownerComp.par.Focuskey.eval().lower()
		if focusKey and key == focusKey:
			if keyInfo.state and not (keyInfo.ctrl or keyInfo.alt or keyInfo.cmd):
				self.OnHoverKey()
			return
		ladderKeys = self.ownerComp.par.Ladderkeys.eval().lower()
		if len(key) == 1 and key in ladderKeys:
			if keyInfo.state:
				self.held.add(key)
			else:
				self.held.discard(key)
			return
		if keyInfo.webCode in ARROWS and keyInfo.state:
			if keyInfo.ctrl or keyInfo.alt or keyInfo.cmd:
				return
			self.Nudge(ARROWS[keyInfo.webCode])

	# ------------------------------------------------------------------ display

	@staticmethod
	def _fmt(v):
		return '{:.6g}'.format(v) if isinstance(v, float) else str(v)

	def _show(self, msg):
		self.ownerComp.par.Status = msg
		if self.ownerComp.par.Statusbar.eval():
			ui.status = 'ParNudge: ' + msg
