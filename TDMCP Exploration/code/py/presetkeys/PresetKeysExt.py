"""
PresetKeys - a generic "Macro Variations" style preset system for TouchDesigner.

Snapshot the parameters of any number of operators (COMPs, TOPs, CHOPs ...) into a slot,
and recall the whole snapshot with one key:

    key            recall the slot (all target operators at once)
    Shift + key    store the current state of all target operators into the slot

Setup (Targets page):
    Add a block per operator. Each block has
        Operator   the op to capture (drag it in)
        Scope      auto     - custom pars if the op has any, otherwise its built-in pars
                   custom   - custom pars only
                   builtin  - built-in pars only
                   all      - both
        Include    space separated name patterns to capture (default *). e.g. "Blob* Displace"
        Exclude    space separated name patterns to never capture or change
        Pulses     pulse pars on that op to fire after a recall (if Restart on Recall is on)

Presets live in table_presets (and the Preset File on disk, if set), one row per value:
    key | name | op | par | value
    op is the operator's path relative to this COMP's parent. Edit by hand if you like.

Callable from anywhere (MIDI, OSC, CHOP Execute ...):
    op('presetkeys1').Recall('3')
    op('presetkeys1').Store('3', 'my name')
    op('presetkeys1').Delete('3')
"""

import os
from fnmatch import fnmatchcase

HEADER = ['key', 'name', 'op', 'par', 'value']

SKIP_STYLES = ('Pulse', 'Momentary', 'Header', 'Python', 'Sequence',
			   'OP', 'COMP', 'TOP', 'CHOP', 'SOP', 'DAT', 'MAT', 'OBJ', 'POP',
			   'PanelCOMP', 'Object')
SKIP_NAMES = ('pageindex', 'externaltox', 'reloadtox', 'enablecloning', 'clone')
NUMERIC_STYLES =('Float', 'Int', 'XY', 'XYZ', 'XYZW', 'UV', 'UVW', 'WH', 'RGB', 'RGBA')
SKIP_BUILTIN_PAGES = ('Common', 'Extensions', 'Layout', 'Panel', 'Children', 'Drag/Drop',
					  'Instance', 'Instance 2', 'Look', 'Clone')


class PresetKeysExt:

	def __init__(self, ownerComp):
		self.ownerComp = ownerComp
		self.table = ownerComp.op('table_presets')
		self._morph = None
		self.Load()

	# ------------------------------------------------------------------ helpers

	def _base(self):
		return self.ownerComp.parent()

	def _filePath(self):
		path = self.ownerComp.par.Presetfile.eval()
		if not path:
			return None
		if not os.path.isabs(path):
			path = os.path.join(project.folder, path)
		return path

	def _status(self, msg, bar=None):
		self.ownerComp.par.Status = msg
		debug('[PresetKeys] ' + msg)
		if bar:
			ui.status = bar          # TouchDesigner's bottom status bar

	def _save(self):
		path = self._filePath()
		if not path:
			return
		os.makedirs(os.path.dirname(path), exist_ok=True)
		self.table.save(path)

	@staticmethod
	def _patterns(text):
		return text.split()

	@staticmethod
	def _matches(p, patterns):
		return any(fnmatchcase(p.name, pat) or fnmatchcase(p.tupletName, pat) for pat in patterns)

	def Targets(self):
		"""List of dicts, one per filled Targets block."""
		out = []
		seq = self.ownerComp.seq.Target
		for blk in seq.blocks:
			o = blk.par.Op.eval()
			if o is None:
				continue
			out.append({
				'op': o,
				'path': self._base().relativePath(o),
				'scope': blk.par.Scope.eval(),
				'include': self._patterns(blk.par.Include.eval()) or ['*'],
				'exclude': self._patterns(blk.par.Exclude.eval()),
				'pulses': self._patterns(blk.par.Pulses.eval()),
			})
		return out

	def _excludeFor(self, path):
		for t in self.Targets():
			if t['path'] == path:
				return t['exclude']
		return []

	def _capturePars(self, t):
		o = t['op']
		scope = t['scope']
		if scope == 'auto':
			scope = 'custom' if o.customPars else 'builtin'
		if scope == 'custom':
			cands = list(o.customPars)
		elif scope == 'builtin':
			cands = [p for p in o.pars() if not p.isCustom]
		else:
			cands = list(o.pars())
		pars = []
		for p in cands:
			if p.style in SKIP_STYLES or p.readOnly or p.name in SKIP_NAMES:
				continue
			if not p.isCustom and p.page is not None and p.page.name in SKIP_BUILTIN_PAGES:
				continue
			if p.mode != ParMode.CONSTANT:
				continue          # driven by an expression/export/bind: not a preset value
			if not self._matches(p, t['include']) or self._matches(p, t['exclude']):
				continue
			pars.append(p)
		return pars

	@staticmethod
	def _format(p):
		if p.isMenu:
			return str(p.eval())
		if p.style == 'Toggle':
			return '1' if p.eval() else '0'
		if p.isInt:
			return str(int(p.eval()))
		if p.isFloat:
			return '{:.6g}'.format(p.eval())
		return str(p.eval())

	def _rows(self, key):
		return [r for r in range(1, self.table.numRows) if self.table[r, 0].val == key]

	def _name(self, key):
		rows = self._rows(key)
		return self.table[rows[0], 'name'].val if rows else ''

	def _ensureHeader(self):
		t = self.table
		if t.numRows == 0 or t[0, 0] is None:
			t.clear()
			t.appendRow(HEADER)
			return
		header = [c.val for c in t.row(0)]
		if header == HEADER:
			return
		if header[:2] == ['key', 'name']:
			self._migrateWide(header)
		else:
			t.clear()
			t.appendRow(HEADER)

	def _migrateWide(self, header):
		"""Convert the old one-target table (key|name|<par>...) to the long format."""
		targets = self.Targets()
		path = targets[0]['path'] if targets else ''
		rows = []
		for r in range(1, self.table.numRows):
			key, name = self.table[r, 0].val, self.table[r, 1].val
			for c in range(2, len(header)):
				v = self.table[r, c].val
				if v != '':
					rows.append([key, name, path, header[c], v])
		self.table.clear()
		self.table.appendRow(HEADER)
		for row in rows:
			self.table.appendRow(row)
		self._save()

	# ------------------------------------------------------------------ public API

	def Load(self):
		"""Reload presets from the Preset File (if it exists)."""
		path = self._filePath()
		if path and os.path.exists(path):
			self.table.par.file = path
			self.table.par.loadonstartpulse.pulse()
		self._ensureHeader()

	def Keys(self):
		return list(self.ownerComp.par.Keys.eval())

	def Slots(self):
		"""{key: name} of every stored slot."""
		out = {}
		for r in range(1, self.table.numRows):
			out.setdefault(self.table[r, 0].val, self.table[r, 1].val)
		return out

	def Store(self, key, name=None):
		key = str(key)
		targets = self.Targets()
		if not targets:
			self._status('No target operators - add some on the Targets page')
			return
		self._ensureHeader()
		name = name or self._name(key) or ('preset ' + key)

		for r in reversed(self._rows(key)):
			self.table.deleteRow(r)
		count = 0
		for t in targets:
			for p in self._capturePars(t):
				self.table.appendRow([key, name, t['path'], p.name, self._format(p)])
				count += 1

		self._save()
		n = len(targets)
		self._status('Stored {} - {} ({} values, {} ops)'.format(key, name, count, n),
					 bar='{}: Slot {} stored for {} operator{} ("{}")'.format(
						 self.ownerComp.name, key, n, '' if n == 1 else 's', name))

	def Recall(self, key):
		key = str(key)
		rows = self._rows(key)
		if not rows:
			self._status('Slot ' + key + ' is empty')
			return

		base = self._base()
		morphTime = max(self.ownerComp.par.Morphtime.eval(), 0.0)
		morphs = []
		excludes = {}
		for r in rows:
			path, name, cell = self.table[r, 'op'].val, self.table[r, 'par'].val, self.table[r, 'value'].val
			o = base.op(path)
			if o is None:
				continue
			p = getattr(o.par, name, None)
			if p is None or p.mode != ParMode.CONSTANT:
				continue      # parameter removed, or driven by an expression/export: leave it
			if path not in excludes:
				excludes[path] = self._excludeFor(path)
			if self._matches(p, excludes[path]):
				continue
			try:
				if p.isMenu or p.isString:
					p.val = cell
				elif p.style == 'Toggle':
					p.val = bool(int(float(cell)))
				else:
					value = float(cell)
					if morphTime > 0 and p.style in NUMERIC_STYLES:
						morphs.append((p, float(p.eval()), value))
					else:
						p.val = int(round(value)) if p.isInt else value
			except Exception as e:
				debug('[PresetKeys] could not set {}:{} - {}'.format(path, name, e))

		if self.ownerComp.par.Restartonrecall.eval():
			for t in self.Targets():
				for pulseName in t['pulses']:
					pp = getattr(t['op'].par, pulseName, None)
					if pp is not None:
						pp.pulse()

		if morphs:
			self._morph = {'pars': morphs, 'start': absTime.seconds, 'dur': morphTime}
			run('args[0]._morphStep()', self, delayFrames=1)
		else:
			self._morph = None

		self._status('Recalled ' + key + ' - ' + self._name(key))

	def Delete(self, key):
		key = str(key)
		rows = self._rows(key)
		if not rows:
			return
		for r in reversed(rows):
			self.table.deleteRow(r)
		self._save()
		self._status('Deleted ' + key,
					 bar='{}: Slot {} deleted'.format(self.ownerComp.name, key))

	# ------------------------------------------------------------------ morph

	def _morphStep(self):
		m = self._morph
		if m is None:
			return
		t = min((absTime.seconds - m['start']) / max(m['dur'], 1e-6), 1.0)
		k = t * t * (3.0 - 2.0 * t)          # smoothstep ease
		for p, a, b in m['pars']:
			v = a + (b - a) * k
			p.val = int(round(v)) if p.isInt else v
		if t < 1.0:
			run('args[0]._morphStep()', self, delayFrames=1)
		else:
			self._morph = None

	# ------------------------------------------------------------------ input

	def OnKey(self, keyInfo):
		comp = self.ownerComp
		if not comp.par.Active.eval() or not keyInfo.state:
			return
		if keyInfo.ctrl or keyInfo.alt or keyInfo.cmd:
			return
		key = keyInfo.key
		if keyInfo.webCode.startswith('Digit'):
			key = keyInfo.webCode[-1]          # Shift+1 still means slot "1"
		key = key.lower()
		if key not in self.Keys():
			return
		if keyInfo.shift:
			self.Store(key)
		else:
			self.Recall(key)
