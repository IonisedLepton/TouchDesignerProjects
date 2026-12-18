"""
Arrangement - an Ableton-style automation timeline for TouchDesigner parameters.

Self-contained: no inputs or outputs, no other components needed.

    Tracks   named groups (e.g. "Mosh", "Look"). Purely organisational.
    Lanes    each lane belongs to a track and automates ONE parameter anywhere in the project.
    Points   breakpoints in a lane: time (beats), value, and the curve shape leaving the point:
             linear | smooth | hold

Time is stored in BEATS. BPM is TouchDesigner's global tempo (root.time.tempo), so automation
stays locked to the music. "Timebase" only changes how times are shown and typed (beats/seconds).

Playback costs no per-frame Python: every edit re-bakes the curves into a CHOP (script_bake),
a Speed CHOP runs the playhead, a Lookup CHOP reads all lanes at the playhead, and each automated
parameter gets an expression pointing at its lane channel in null_values.

Python API (op('arrangement').X):
    AddTrack('Mosh')
    lane = AddLane('Mosh', op('rgbsplit'), 'Amount')        -> lane id, e.g. 'l3'
    AddPoint(lane, 0, 5)                                     time in the current Timebase units
    AddPoint(lane, 4, 40, 'smooth')
    DeletePoint(lane, 4) / ClearLane(lane) / RemoveLane(lane) / RemoveTrack('Mosh')
    SetLaneEnabled(lane, False)
    Play() / Stop() / Locate(8) / Rewind()
"""

import math

RES = 32                     # baked samples per beat (display texture limit: 16384 / RES beats)
CURVES = ('linear', 'smooth', 'hold')
TRACK_COLORS = ['#e8754a', '#4ab3e8', '#8de84a', '#e84a9b', '#e8d84a', '#9b4ae8', '#4ae8c6', '#e84a4a']


class _Tracked:
	"""A table DAT that counts writes made through it (owner._ver), so caches of the parsed
	tables can tell they are stale without re-reading the whole table every time."""
	MUTATORS = ('appendRow', 'appendRows', 'insertRow', 'deleteRow', 'deleteRows', 'appendCol',
				'insertCol', 'deleteCol', 'deleteCols', 'clear', 'setSize', 'replaceRow', 'replaceCol')

	def __init__(self, dat, owner):
		object.__setattr__(self, '_dat', dat)
		object.__setattr__(self, '_owner', owner)

	def __getattr__(self, name):
		a = getattr(self._dat, name)
		if name in _Tracked.MUTATORS:
			def wrapped(*args, **kw):
				self._owner._ver += 1
				return a(*args, **kw)
			return wrapped
		return a

	def __setattr__(self, name, value):           # e.g. .text = ...
		self._owner._ver += 1
		setattr(self._dat, name, value)

	def __getitem__(self, key):
		return self._dat[key]

	def __setitem__(self, key, value):
		self._owner._ver += 1
		self._dat[key] = value


class ArrangementExt:

	def __init__(self, ownerComp):
		self.ownerComp = ownerComp
		self._ver = 0
		self.tracks = _Tracked(ownerComp.op('table_tracks'), self)
		self.lanes = _Tracked(ownerComp.op('table_lanes'), self)
		self.points = _Tracked(ownerComp.op('table_points'), self)
		self._ensureTables()

	# ================================================================== helpers

	@property
	def Bpm(self):
		return float(root.time.tempo)

	@property
	def Signature(self):
		return int(op('/local/time').par.signature1.eval())

	def _secondsMode(self):
		return self.ownerComp.par.Timebase.eval() == 'seconds'

	def ToBeats(self, t):
		"""Current Timebase units -> beats."""
		return float(t) * self.Bpm / 60.0 if self._secondsMode() else float(t)

	def FromBeats(self, b):
		"""Beats -> current Timebase units."""
		return float(b) * 60.0 / self.Bpm if self._secondsMode() else float(b)

	def FormatTime(self, beats):
		"""Playhead text: bar.beat.sixteenth (beats mode) or m:ss.ms (seconds mode)."""
		if self._secondsMode():
			s = beats * 60.0 / self.Bpm
			return '{}:{:06.3f}'.format(int(s // 60), s % 60)
		sig = max(self.Signature, 1)
		bar = int(beats // sig) + 1
		beat = int(beats % sig) + 1
		six = int((beats % 1.0) * 4) + 1
		return '{}.{}.{}'.format(bar, beat, six)

	LANE_COLS = ['lane', 'track', 'op', 'par', 'min', 'max', 'enabled', 'mode', 'gate']

	def _ensureTables(self):
		# lanes from older versions: add the missing columns (mode, gate) instead of clearing the table
		cols = [c.val for c in self.lanes.row(0)] if self.lanes.numRows else []
		if cols and cols != self.LANE_COLS and cols == self.LANE_COLS[:len(cols)]:
			for name in self.LANE_COLS[len(cols):]:
				vals = [name]
				for r in range(1, self.lanes.numRows):
					if name == 'mode':
						o = op(self.lanes[r, 'op'].val)
						p = getattr(o.par, self.lanes[r, 'par'].val, None) if o is not None else None
						vals.append('steps' if p is not None and p.isToggle else 'curve')
					else:
						vals.append(1)
				self.lanes.appendCol(vals)
		for t, header in ((self.tracks, ['track', 'color']),
						  (self.lanes, self.LANE_COLS),
						  (self.points, ['lane', 'beat', 'value', 'curve'])):
			if t.numRows == 0 or [c.val for c in t.row(0)] != header:
				t.clear()
				t.appendRow(header)

	def _laneRow(self, lane):
		for r in range(1, self.lanes.numRows):
			if self.lanes[r, 'lane'].val == lane:
				return r
		return None

	def _trackRow(self, name):
		for r in range(1, self.tracks.numRows):
			if self.tracks[r, 'track'].val == name:
				return r
		return None

	def _status(self, msg):
		self.ownerComp.par.Status = msg
		debug('[Arrangement] ' + msg)

	def _changed(self):
		"""Re-bake the curves, refresh which parameters are driven, redraw the view."""
		self.ownerComp.op('script_bake').cook(force=True)
		self.Bind()
		self.Refresh()

	# ================================================================== tracks / lanes

	def Tracks(self):
		return [self.tracks[r, 'track'].val for r in range(1, self.tracks.numRows)]

	def Lanes(self, track=None):
		"""List of lane dicts (optionally only one track's)."""
		out = []
		for r in range(1, self.lanes.numRows):
			row = {c: self.lanes[r, c].val for c in self.LANE_COLS}
			row['mode'] = 'steps' if row['mode'] == 'steps' else 'curve'
			if track is None or row['track'] == track:
				out.append(row)
		return out

	def AddTrack(self, name):
		name = str(name).strip()
		if not name:
			return None
		if self._trackRow(name) is None:
			color = TRACK_COLORS[(self.tracks.numRows - 1) % len(TRACK_COLORS)]
			self.tracks.appendRow([name, color])
			self._status('Added track ' + name)
		return name

	def RemoveTrack(self, name):
		for lane in [l['lane'] for l in self.Lanes(name)]:
			self.RemoveLane(lane)
		r = self._trackRow(name)
		if r is not None:
			self.tracks.deleteRow(r)
			self._status('Removed track ' + name)

	def AddLane(self, track, target, parName):
		"""Automate target.par.<parName> on a lane in <track> (track is created if needed)."""
		o = target if not isinstance(target, str) else self.ownerComp.parent().op(target)
		if o is None:
			self._status('Operator not found: {}'.format(target))
			return None
		p = getattr(o.par, parName, None)
		if p is None or not (p.isNumber or p.isToggle):
			self._status('{} has no numeric parameter "{}"'.format(o.path, parName))
			return None
		for l in self.Lanes():
			if l['op'] == o.path and l['par'] == p.name:
				self._status('{}:{} already has lane {}'.format(o.name, p.name, l['lane']))
				return l['lane']
		self.AddTrack(track)
		lane = self._newLaneId()
		lo, hi = (0, 1) if p.isToggle else (p.normMin, p.normMax)
		self.lanes.appendRow([lane, track, o.path, p.name, lo, hi, 1, 'steps' if p.isToggle else 'curve', 1])
		self._status('Lane {} -> {}:{} on track {}'.format(lane, o.name, p.name, track))
		self._changed()
		return lane

	def _newLaneId(self):
		used = {self.lanes[r, 'lane'].val for r in range(1, self.lanes.numRows)}
		i = 1
		while 'l{}'.format(i) in used:
			i += 1
		return 'l{}'.format(i)

	def RemoveLane(self, lane):
		self._release(lane)
		for r in reversed(range(1, self.points.numRows)):
			if self.points[r, 'lane'].val == lane:
				self.points.deleteRow(r)
		r = self._laneRow(lane)
		if r is not None:
			self.lanes.deleteRow(r)
		self._status('Removed lane ' + lane)
		self._changed()

	def SetLaneEnabled(self, lane, enabled):
		r = self._laneRow(lane)
		if r is None:
			return
		self.lanes[r, 'enabled'] = 1 if enabled else 0
		if not enabled:
			self._release(lane)
		self._changed()

	# ================================================================== points

	def Points(self, lane):
		"""Sorted list of (beat, value, curve) for a lane."""
		return list(self._pointsByLane().get(lane, ()))

	def _tablesKey(self):
		"""Changes whenever the tracks / lanes / points tables change. Writes made by this extension
		bump _ver; the tables' text is compared at most once per frame, which also catches hand edits."""
		f = absTime.frame
		k = getattr(self, '_tk', None)
		if k is not None and k[0] == f and k[1] == self._ver:
			return k[2]
		texts = (self.tracks.text, self.lanes.text, self.points.text)
		if k is not None and k[3] == texts:
			key = k[2]                                # nothing actually changed
		else:
			key = (k[2] + 1) if k is not None else 0
		self._tk = (f, self._ver, key, texts)
		return key

	def _pointsByLane(self):
		"""All points grouped per lane, parsed in one pass and cached until the table's text changes
		(the view asks for every lane's points several times per redraw)."""
		t = self.points
		key = self._tablesKey()
		cache = getattr(self, '_ptsCache', None)
		if cache is not None and cache[0] == key:
			return cache[1]
		out = {}
		if t.numRows > 1:
			hdr = [cell.val for cell in t.row(0)]
			iL, iB, iV, iC = (hdr.index(n) for n in ('lane', 'beat', 'value', 'curve'))
			for line in self._tk[3][2].splitlines()[1:]:
				if not line:
					continue
				f = line.split('\t')
				out.setdefault(f[iL], []).append((float(f[iB]), float(f[iV]), f[iC] or 'linear'))
			for v in out.values():
				v.sort(key=lambda p: p[0])
		self._ptsCache = (key, out)
		return out

	def AddPoint(self, lane, time, value, curve='linear', beats=False):
		"""Add (or replace) a point. time is in the current Timebase units unless beats=True."""
		if self._laneRow(lane) is None:
			self._status('No lane ' + str(lane))
			return
		b = float(time) if beats else self.ToBeats(time)
		curve = curve if curve in CURVES else 'linear'
		for r in range(1, self.points.numRows):
			if self.points[r, 'lane'].val == lane and abs(float(self.points[r, 'beat'].val) - b) < 1e-6:
				self.points[r, 'value'] = '{:.6g}'.format(value)
				self.points[r, 'curve'] = curve
				break
		else:
			self.points.appendRow([lane, '{:.6g}'.format(b), '{:.6g}'.format(value), curve])
		self._changed()

	def DeletePoint(self, lane, time, beats=False):
		b = float(time) if beats else self.ToBeats(time)
		for r in reversed(range(1, self.points.numRows)):
			if self.points[r, 'lane'].val == lane and abs(float(self.points[r, 'beat'].val) - b) < 1e-4:
				self.points.deleteRow(r)
		self._changed()

	def ClearLane(self, lane):
		for r in reversed(range(1, self.points.numRows)):
			if self.points[r, 'lane'].val == lane:
				self.points.deleteRow(r)
		self._release(lane)
		self._changed()

	# ================================================================== baking

	def LengthBeats(self):
		"""How far the baked curves reach: last point / loop end, plus a bar of headroom."""
		last = max([pts[-1][0] for pts in self._pointsByLane().values() if pts] + [0.0])
		last = max(last, self.LoopBeats()[1])
		return max(16.0, math.ceil(last) + self.Signature)

	@staticmethod
	def _evaluate(pts, b):
		if b <= pts[0][0]:
			return pts[0][1]
		if b >= pts[-1][0]:
			return pts[-1][1]
		for i in range(len(pts) - 1):
			b0, v0, curve = pts[i]
			b1, v1, _ = pts[i + 1]
			if b0 <= b < b1:
				f = (b - b0) / (b1 - b0) if b1 > b0 else 1.0
				if curve == 'hold':
					f = 0.0
				elif curve == 'smooth':
					f = f * f * (3.0 - 2.0 * f)
				return v0 + (v1 - v0) * f
		return pts[-1][1]

	@staticmethod
	def _bakeLane(pts, t):
		"""Vectorised _evaluate over all sample times t: one searchsorted for every sample, no loop."""
		import numpy as np
		B = np.array([p[0] for p in pts], dtype=np.float64)
		V = np.array([p[1] for p in pts], dtype=np.float64)
		K = np.array([2 if p[2] == 'hold' else 1 if p[2] == 'smooth' else 0 for p in pts], dtype=np.int8)
		n = len(pts)
		seg = np.searchsorted(B, t, side='right') - 1            # point at or before each sample
		vals = np.empty(len(t), dtype=np.float64)
		before, after = seg < 0, seg >= n - 1
		vals[before] = V[0]                                       # before the first point: its value
		vals[after] = V[-1]                                       # from the last point on: its value
		m = ~(before | after)
		if m.any():
			s_ = seg[m]
			b0, b1, v0, v1, k = B[s_], B[s_ + 1], V[s_], V[s_ + 1], K[s_]
			span = b1 - b0
			f = np.where(span > 0, (t[m] - b0) / np.where(span > 0, span, 1.0), 0.0)
			f = np.where(k == 1, f * f * (3.0 - 2.0 * f), f)
			f = np.where(k == 2, 0.0, f)
			vals[m] = v0 + (v1 - v0) * f
		return vals.astype(np.float32)

	def Bake(self, scriptOp):
		"""Called by script_bake's onCook: one channel per lane that has points."""
		scriptOp.clear()
		scriptOp.rate = RES
		length = self.LengthBeats()
		n = int(length * RES) + 1
		scriptOp.numSamples = n
		t = None
		cache = getattr(self, '_bakeCache', None)
		if cache is None:
			cache = self._bakeCache = {}
		for l in self.Lanes():
			pts = self.Points(l['lane'])
			if not pts:
				continue
			ch = scriptOp.appendChan(l['lane'])
			key = (n, tuple(pts))
			hit = cache.get(l['lane'])
			if hit is None or hit[0] != key:                     # only re-bake lanes whose points changed
				if t is None:
					import numpy as np
					t = np.arange(n, dtype=np.float64) / RES
				hit = cache[l['lane']] = (key, self._bakeLane(pts, t))
			ch.copyNumpyArray(hit[1])
		if not scriptOp.chans():
			scriptOp.appendChan('none')

	# ================================================================== binding

	def _valuesPath(self):
		return self.ownerComp.op('null_values').path

	def _expr(self, lane):
		return "op('{}')['{}']".format(self._valuesPath(), lane)

	def Bind(self):
		"""Drive every enabled lane that has points; release the rest."""
		for l in self.Lanes():
			o = op(l['op'])
			p = getattr(o.par, l['par'], None) if o is not None else None
			if p is None:
				continue
			want = l['enabled'] in ('1', 'True') and bool(self.Points(l['lane']))
			if want:
				expr = self._expr(l['lane'])
				if p.mode != ParMode.EXPRESSION or p.expr != expr:
					p.expr = expr
					p.mode = ParMode.EXPRESSION
			else:
				self._release(l['lane'])

	def _release(self, lane):
		"""Hand the parameter back as a plain value (keeping whatever it is now)."""
		r = self._laneRow(lane)
		if r is None:
			return
		o = op(self.lanes[r, 'op'].val)
		p = getattr(o.par, self.lanes[r, 'par'].val, None) if o is not None else None
		if p is not None and p.mode == ParMode.EXPRESSION and p.expr == self._expr(lane):
			v = p.eval()
			p.mode = ParMode.CONSTANT
			p.val = v

	def ReleaseAll(self):
		for l in self.Lanes():
			self._release(l['lane'])

	# ================================================================== transport

	def LoopBeats(self):
		c = self.ownerComp
		a, b = self.ToBeats(c.par.Loopstart.eval()), self.ToBeats(c.par.Loopend.eval())
		return (min(a, b), max(a, b, min(a, b) + 0.25))

	def PlayheadBeats(self):
		return float(self.ownerComp.op('null_playhead')['beats'])

	def Play(self):
		self.ownerComp.par.Play = True

	def Stop(self):
		self.ownerComp.par.Play = False

	def Locate(self, time, beats=False):
		"""Jump the playhead (current Timebase units unless beats=True). Also moves the start
		marker: the next play (Space / PLAY) starts here."""
		b = max(0.0, float(time) if beats else self.ToBeats(time))
		self.ownerComp.store('startMarker', b)
		sp = self.ownerComp.op('speed_playhead')
		sp.par.resetvalue = b
		sp.par.resetpulse.pulse()

	def Rewind(self):
		self.Locate(self.LoopBeats()[0] if self.ownerComp.par.Loop.eval() else 0.0, beats=True)

	def OnTimebaseChange(self, prev=None):
		"""Keep the loop and locate positions where they are when switching beats <-> seconds.
		Remembers the last converted timebase, so a late or repeated callback never converts twice."""
		c = self.ownerComp
		now = c.par.Timebase.eval()
		last = c.fetch('timebase', prev or 'beats', storeDefault=True)
		if last == now:
			return
		c.store('timebase', now)
		f = 60.0 / self.Bpm if now == 'seconds' else self.Bpm / 60.0
		for name in ('Loopstart', 'Loopend', 'Locate'):
			par = getattr(c.par, name)
			par.val = round(par.eval() * f, 6)

	# ================================================================== view (Phase 2)
	#
	# The view lives in ./view (a Container COMP). glsl_view draws everything except text;
	# text_labels draws static text from table_text; text_position shows the live position.
	# Python runs only when something changes (edits, zoom/scroll, transport state), never per frame.

	HEADER = 40          # header bar height (px)
	RULER = 26           # ruler height (px)
	LEFT = 250           # lane name column width (px)
	TRACK_H = 24         # track header row height (px)

	def _view(self):
		return self.ownerComp.op('view')

	@property
	def Scale(self):
		"""Render pixels per layout pixel: the DPI scale of the monitor (2.5 on a 4K screen at 250%)."""
		try:
			m = monitors.primary
			win = self.ownerComp.op('window_view')
			if win is not None and win.isOpen:
				m = monitors.locate(win.x + 10, win.y + 10) or m
			return max(1.0, float(m.dpiScale))
		except Exception:
			return 1.0

	def ViewSize(self):
		v = self._view()
		return max(v.width, 200), max(v.height, 120)

	def Rows(self):
		"""Visible row layout, top to bottom: dicts with y0/y1 (px from top), type, names, colours.
		Cached until the tables, scroll, lane height, waveform row or baked channels change."""
		c = self.ownerComp
		key = (self._tablesKey(),
			   c.par.Laneheight.eval(), self.Top, tuple(ch.name for ch in c.op('script_bake').chans()))
		cache = getattr(self, '_rowsCache', None)
		if cache is None or cache[0] != key:
			cache = self._rowsCache = (key, self._buildRows(), {})
		base, shifted = cache[1], cache[2]
		sy = c.par.Scrolly.eval()
		if sy not in shifted:                     # scrolling only moves rows: shift copies of the cached ones
			shifted.clear()
			shifted[sy] = [dict(r, y0=r['y0'] - sy, y1=r['y1'] - sy) for r in base]
		return shifted[sy]

	def _buildRows(self):
		"""Rows at scroll 0 (Rows() applies the scroll)."""
		c = self.ownerComp
		laneH = max(int(c.par.Laneheight.eval()), 24)
		y = self.Top
		chans = [ch.name for ch in c.op('script_bake').chans()]
		rows = []
		for r in range(1, self.tracks.numRows):
			track = self.tracks[r, 'track'].val
			color = self.tracks[r, 'color'].val
			rows.append({'type': 1, 'track': track, 'color': color, 'y0': y, 'y1': y + self.TRACK_H})
			y += self.TRACK_H
			for l in self.Lanes(track):
				o = op(l['op'])
				pts = self.Points(l['lane'])
				steps = l['mode'] == 'steps'
				lo, hi = (0.0, 1.0) if steps else (float(l['min']), float(l['max']))
				if pts and not steps:
					lo = min([lo] + [p[1] for p in pts])
					hi = max([hi] + [p[1] for p in pts])
				rows.append({'type': 2, 'track': track, 'color': color, 'lane': l['lane'],
							 'name': '{} : {}'.format(o.name if o is not None else '(missing)', l['par']),
							 'min': lo, 'max': hi,
							 'enabled': l['enabled'] in ('1', 'True'),
							 'curveRow': chans.index(l['lane']) if l['lane'] in chans else -1,
							 'points': pts, 'mode': l['mode'], 'gate': self._gateOf(l),
							 'y0': y, 'y1': y + (self.STEP_H if steps else laneH)})
				y += self.STEP_H if steps else laneH
		return rows

	@staticmethod
	def _rgb(hexcol):
		h = hexcol.lstrip('#')
		try:
			return tuple(int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4))
		except ValueError:
			return (0.7, 0.7, 0.7)

	def FillLayout(self, scriptOp):
		"""script_layout onCook: rows -> float texture for glsl_view."""
		import numpy as np
		rows = self.Rows()
		maxPts = max([len(r.get('points', [])) for r in rows] + [1])
		arr = np.zeros((max(len(rows), 1), 3 + maxPts, 4), dtype=np.float32)
		for i, r in enumerate(rows):
			rr, gg, bb = self._rgb(r['color'])
			if r['type'] == 1:
				arr[i, 0] = (r['y0'], r['y1'], 1, -1)
				arr[i, 1] = (rr, gg, bb, 0)
				arr[i, 2] = (0, 1, 1, 0)
			else:
				pts = r['points']
				arr[i, 0] = (r['y0'], r['y1'], 2, r['curveRow'])
				steps = r['mode'] == 'steps'
				arr[i, 1] = (rr, gg, bb, 0 if steps else len(pts))     # step lanes draw no point dots
				arr[i, 2] = (r['min'], r['max'], 1 if r['enabled'] else 0, 1 if steps else 0)
				for j, (b, v, _) in enumerate(pts):
					arr[i, 3 + j] = (b, v, 0, 0)
		scriptOp.store('numRows', len(rows))
		scriptOp.copyNumpyArray(arr)

	# Fixed grid (beats mode): Grid menu name -> step in bars ('b') or note value ('n', 1/4 = 1 beat).
	GRID_ORDER = ('auto', 'b8', 'b4', 'b2', 'b1', 'n2', 'n4', 'n8', 'n16', 'n32')     # coarse -> fine

	def SnapStep(self):
		"""Exact grid step in beats used for snapping and the pencil."""
		g = self.ownerComp.par.Grid.eval()
		if self._secondsMode() or g == 'auto':
			return self.GridSteps()[0]
		return self._gridBeats(g)

	def _gridBeats(self, g):
		if g.startswith('b'):
			return float(self.Signature * int(g[1:]))
		return 4.0 / int(g[1:])

	def GridLabel(self):
		g = self.ownerComp.par.Grid
		return 'AUTO' if g.eval() == 'auto' else g.menuLabels[g.menuIndex].upper()

	def StepGrid(self, finer):
		"""One grid step finer/coarser (fixed grid). From Auto, step from the fixed size closest to what is drawn."""
		c = self.ownerComp
		order = self.GRID_ORDER
		g = c.par.Grid.eval()
		if g == 'auto':
			g = self._closestFixed()             # from Auto: start at what is drawn, then step
		i = order.index(g) + (1 if finer else -1)
		g = order[min(max(i, 1), len(order) - 1)]
		c.par.Grid = g
		self.Refresh()

	def _closestFixed(self):
		"""The fixed grid step closest to the auto grid currently drawn."""
		cur = self.GridSteps()[0]
		return min(self.GRID_ORDER[1:], key=lambda n: abs(math.log(self._gridBeats(n) / cur)))

	def ToggleGridAuto(self):
		c = self.ownerComp
		c.par.Grid = self._closestFixed() if c.par.Grid.eval() == 'auto' else 'auto'
		self.Refresh()

	def GridSteps(self):
		"""(minor, major) grid steps in beats to DRAW for the current zoom, timebase and Grid."""
		w, _ = self.ViewSize()
		pxPerBeat = (w - self.LEFT) / max(self.ownerComp.par.Viewlength.eval(), 0.25)
		g = self.ownerComp.par.Grid.eval()
		if not self._secondsMode() and g != 'auto':
			step = self._gridBeats(g)
			minor = step
			while minor * pxPerBeat < 5:             # too dense to draw: thin the lines, snap stays exact
				minor *= 2
			sig = self.Signature
			major = next((sig * m for m in (1, 2, 4, 8, 16, 32, 64) if sig * m >= minor and sig * m * pxPerBeat >= 60), sig * 64.0)
			return float(minor), float(max(major, minor))
		if self._secondsMode():
			bps = self.Bpm / 60.0
			steps = [0.05, 0.1, 0.25, 0.5, 1, 2, 5, 10, 15, 30, 60, 120]
			minor = next((s for s in steps if s * bps * pxPerBeat >= 14), steps[-1])
			major = next((s for s in steps if s * bps * pxPerBeat >= 70), steps[-1])
			return minor * bps, major * bps
		sig = self.Signature
		steps = [0.0625, 0.125, 0.25, 0.5, 1, 2] + [sig * m for m in (1, 2, 4, 8, 16, 32, 64)]
		minor = next((s for s in steps if s * pxPerBeat >= 12), steps[-1])
		major = next((s for s in steps if s >= sig and s * pxPerBeat >= 60), steps[-1])
		return float(minor), float(major)

	def _buttons(self):
		"""Header buttons: (id, label, x0, x1, active)."""
		c = self.ownerComp
		w, _ = self.ViewSize()
		secs = self._secondsMode()
		items = [('play', 'STOP' if c.par.Play.eval() else 'PLAY', 10, 66, c.par.Play.eval()),
				 ('rewind', '|<', 76, 100, False),
				 ('loop', 'LOOP', 110, 160, c.par.Loop.eval()),
				 ('tb_beats', 'BEATS', 170, 230, not secs),      # timebase switch: two segments,
				 ('tb_secs', 'SECONDS', 230, 310, secs),         # the lit one is the current mode
				 ('fit', 'FIT', 316, 351, False),
				 ('snap', 'SNAP', 361, 416, c.par.Snap.eval()),
				 ('pane', 'CLOSE PANE' if self._pane() else 'PANE', w - 440, w - 350, False),
				 ('addtrack', '+ TRACK', w - 340, w - 240, False),
				 ('addlane', 'PICKING' if self.Picking else '+ LANE', w - 230, w - 130, self.Picking),
				 ('fullscreen', self._windowLabel(), w - 120, w - 10, False)]
		if not secs:                                     # fixed grid control (beats mode only)
			items[7:7] = [('grid_down', '-', 426, 444, False),
						  ('grid', 'GRID ' + self.GridLabel(), 444, 536, False),
						  ('grid_up', '+', 536, 554, False)]
		return items

	def Refresh(self):
		"""Redraw layout texture + static text. Call after any edit / view / transport change."""
		c = self.ownerComp
		if c.op('view') is None:
			return
		rows = self.Rows()
		if rows is not getattr(self, '_layoutRows', None):      # rows unchanged (e.g. a sideways pan): keep the texture
			c.op('view/script_layout').cook(force=True)
			self._layoutRows = rows
		g = c.op('view/glsl_view')
		sel = self._selUniform(rows)
		wave = self._waveUniform()
		for i in range(g.par.vec.sequence.numBlocks):
			name = getattr(g.par, 'vec%dname' % i).eval()
			vals = sel if name == 'uSel' else wave if name == 'uWave' else None
			if vals is not None:
				for comp, val in zip('xyzw', vals):
					getattr(g.par, 'vec%dvalue%s' % (i, comp)).val = val
		self._fillText()

	def _fillText(self):
		"""Two label layers: table_text (bright, 13px) and table_text_dim (grey, 11px).
		The Text TOP spec table only honours text/x/y, so style is per layer."""
		c = self.ownerComp
		w, h = self.ViewSize()
		bright, dim = [['text', 'x', 'y']], [['text', 'x', 'y']]
		S = self.Scale
		def add(text, x, ytop, faint=False, clip=False):
			if clip and ytop < self.Top + 6:
				return                        # row label scrolled under the header/ruler: hide it
			(dim if faint else bright).append([text, round(x * S, 1), round((h - ytop) * S, 1)])

		# header
		for bid, label, x0, x1, active in self._buttons():
			add(label, x0 + 8, self.HEADER / 2)
		add('BPM {:g}'.format(self.Bpm), 690, self.HEADER / 2, True)

		# ruler labels at major grid lines
		minor, major = self.GridSteps()
		vs, vl = c.par.Viewstart.eval(), c.par.Viewlength.eval()
		pxPerBeat = (w - self.LEFT) / max(vl, 0.25)
		b = math.ceil(vs / major) * major
		while b <= vs + vl:
			x = self.LEFT + (b - vs) * pxPerBeat + 4
			if self._secondsMode():
				sec = b * 60.0 / self.Bpm
				label = '{}:{:02d}'.format(int(sec // 60), int(round(sec % 60))) if abs(sec - round(sec)) < 1e-3 else '{:.2f}s'.format(sec)
			else:
				sig = max(self.Signature, 1)
				label = str(int(b // sig) + 1) if abs(b % sig) < 1e-6 else '{}.{}'.format(int(b // sig) + 1, int(b % sig) + 1)
			add(label, x, self.HEADER + self.RULER / 2, True)
			b += major

		# waveform row label
		if self.WaveH:
			import os
			name = os.path.splitext(os.path.basename(self.WaveFile()))[0]
			off = self.AudioOffsetMs()
			label = name if len(name) <= 22 else name[:21] + '…'
			if abs(off) >= 0.05:
				label += '   {:+.1f} ms'.format(off)
			add(label, 14, self.HEADER + self.RULER + self.WaveH / 2, True)

		# row labels
		for r in self.Rows():
			if r['y1'] < self.Top or r['y0'] > h:
				continue
			mid = (r['y0'] + r['y1']) / 2
			if r['type'] == 1:
				add(r['track'].upper(), 12, mid, clip=True)
			else:
				if r['mode'] == 'steps':
					name = r['name'] if len(r['name']) <= 20 else r['name'][:19] + '…'
					add(name + ('' if r['enabled'] else '  (off)'), 14, mid, not r['enabled'], clip=True)
					add('{:d}%'.format(int(round(r['gate'] * 100))), self.GATE_X, mid, r['gate'] >= 0.999, clip=True)
					add('STEPS', self.BADGE_X, mid, True, clip=True)
				else:
					add(r['name'], 14, mid - 9, not r['enabled'], clip=True)
					add('{:g} .. {:g}{}'.format(r['min'], r['max'], '' if r['enabled'] else '   (off)'), 14, mid + 10, True, clip=True)
					add('CURVE', self.BADGE_X, mid + 10, True, clip=True)
		for table, rows in ((c.op('view/table_text'), bright), (c.op('view/table_text_dim'), dim)):
			table.clear()
			for row in rows:
				table.appendRow(row)

	def ButtonRect(self, bid):
		"""(x0, x1, active) of a header button, for the shader highlight."""
		for b, _, x0, x1, active in self._buttons():
			if b == bid:
				return (x0, x1, 1.0 if active else 0.0)
		return (0, 0, 0)

	# ---------------------------------------------------------------- view navigation

	def Fit(self):
		"""Zoom to show everything (loop region and all points)."""
		c = self.ownerComp
		last = max([p[0] for l in self.Lanes() for p in self.Points(l['lane'])] + [self.LoopBeats()[1], 4.0])
		c.par.Viewstart = 0
		c.par.Viewlength = math.ceil(last / self.Signature + 0.5) * self.Signature
		self.Refresh()

	def Zoom(self, factor, anchorBeat):
		c = self.ownerComp
		vs, vl = c.par.Viewstart.eval(), c.par.Viewlength.eval()
		nl = min(max(vl * factor, 0.5), 4096.0)
		c.par.Viewlength = nl
		c.par.Viewstart = max(0.0, anchorBeat - (anchorBeat - vs) * nl / vl)
		self.Refresh()

	def Pan(self, fraction):
		"""Scroll the timeline sideways by a fraction of the visible length (+ = later)."""
		c = self.ownerComp
		c.par.Viewstart = max(0.0, c.par.Viewstart.eval() + fraction * c.par.Viewlength.eval())
		self.Refresh()

	@staticmethod
	def _modifiers():
		"""(shift, ctrl, alt) held right now. The panel only reports modifiers on click, so ask the OS."""
		try:
			import ctypes
			ks = ctypes.windll.user32.GetKeyState
			return tuple(bool(ks(k) & 0x8000) for k in (0x10, 0x11, 0x12))
		except Exception:
			return False, False, False

	def ScrollRows(self, pixels):
		self.SetScroll(self.ownerComp.par.Scrolly.eval() + pixels)

	def SetScroll(self, value, refresh=True):
		"""Vertical lane scroll in px, clamped to the content height."""
		c = self.ownerComp
		rows = self.Rows()
		total = (rows[-1]['y1'] + c.par.Scrolly.eval() - self.Top) if rows else 0
		_, h = self.ViewSize()
		maxScroll = max(0.0, total - (h - self.Top) + 20)
		c.par.Scrolly = min(max(value, 0.0), maxScroll)
		if refresh:
			self.Refresh()

	# ---------------------------------------------------------------- mouse

	def _xToBeat(self, x):
		c = self.ownerComp
		w, _ = self.ViewSize()
		return c.par.Viewstart.eval() + (x - self.LEFT) / (w - self.LEFT) * c.par.Viewlength.eval()

	def OnPanel(self, name, val):
		"""view panel values -> actions. Coordinates: layout px from the top-left."""
		v = self._view()
		w, h = self.ViewSize()
		if name == 'wheel' and val != 0:
			x = v.panel.insideu * w
			y = (1 - v.panel.insidev) * h
			shift, ctrl, alt = self._modifiers()
			if x >= self.LEFT and shift:
				self.Pan(-val * 0.012)                      # Shift + swipe: left / right (trackpads send fractional steps)
			elif x < self.LEFT and y > self.Top:
				self.ScrollRows(-val * 12)
			elif x >= self.LEFT:
				self.Zoom(0.96 ** max(min(val, 8), -8), self._xToBeat(x))
			return
		if name == 'rselect':
			if val:
				self._rightClick(v.panel.u * w, (1 - v.panel.v) * h)
			return
		if name == 'lselect' and val:
			self._press(v.panel.u * w, (1 - v.panel.v) * h)
			return
		if name == 'lselect' and not val:
			self._drag = None
			return
		drag = getattr(self, '_drag', None)
		if name in ('u', 'v') and drag and v.panel.lselect:
			x, y = v.panel.u * w, (1 - v.panel.v) * h
			if drag == 'scrub':
				self.Locate(max(0.0, self._xToBeat(x)), beats=True)
			elif drag == 'pan':
				self.PanDrag(x, y)
			elif drag == 'point':
				self._dragPointTo(x, y)
			elif drag == 'pencil':
				self._pencilAt(x, y)
			elif drag == 'offset':
				self._dragOffsetTo(x)
			elif drag == 'steps':
				sp = self._stepPaint
				cell = self._cellAt(x)
				if cell != sp['last']:
					self.SetCells(sp['lane'], min(cell, sp['last']), max(cell, sp['last']), sp['on'])
					sp['last'] = cell

	def _press(self, x, y):
		c = self.ownerComp
		self._drag = None
		shift, ctrl, alt = self._modifiers()
		if y < self.HEADER:
			for bid, _, x0, x1, _ in self._buttons():
				if x0 <= x <= x1:
					self._button(bid)
					return
			return
		if alt and x >= self.LEFT:
			# Alt + drag on the ruler or lanes: grab the timeline and move it (left/right and up/down)
			self._drag = 'pan'
			self._panStart = (x, y, c.par.Viewstart.eval(), c.par.Scrolly.eval())
			return
		if ctrl and x >= self.LEFT and self.WaveH and self.HEADER + self.RULER <= y < self.Top:
			# Ctrl + drag in the waveform row: slide the audio against the grid (Audio Offset)
			self._drag = 'offset'
			self._offsetStart = (x, self.AudioOffsetMs())
			return
		if y < self.Top:                                  # ruler or waveform row: scrub
			if x >= self.LEFT:
				self._drag = 'scrub'
				self.Locate(max(0.0, self._xToBeat(x)), beats=True)
			return
		hit = self._hit(x, y)
		if hit is None:
			self._select(None)
			return
		kind, row = hit[0], hit[1]
		if kind == 'track':
			self._sel = None
			self._selTrack = row['track']
			self.Refresh()
			return
		if kind == 'badge':
			self._snapshot()
			self.ToggleLaneMode(row['lane'])
			return
		if kind == 'gate':
			self._snapshot()
			self.CycleGate(row['lane'], +1)
			return
		if kind == 'name':
			self._select(row['lane'])
			return
		if kind == 'steps':
			self._snapshot()
			cell = self._cellAt(x)
			on = not self.CellOn(row['lane'], cell)        # the first cell decides: paint on or erase
			self._drag = 'steps'
			self._stepPaint = {'lane': row['lane'], 'on': on, 'last': cell}
			self.SetCells(row['lane'], cell, cell, on)
			self._select(row['lane'])
			return
		if kind == 'point':
			beat = row['points'][hit[2]][0]
			now = absTime.seconds
			last = getattr(self, '_lastClick', None)
			self._lastClick = (row['lane'], beat, now)
			if last and last[0] == row['lane'] and abs(last[1] - beat) < 1e-6 and now - last[2] < 0.35:
				self.CycleCurve(row['lane'], beat)      # double-click: linear -> smooth -> hold
				return
			self._snapshot()
			self._startPointDrag(row, beat)
			return
		if kind == 'lane':
			self._snapshot()
			if shift:
				self._drag = 'pencil'
				self._pencil = {'row': row, 'last': None}
				self._pencilAt(x, y)
				return
			beat = self._snapBeat(self._xToBeat(x), ctrl)
			value = self._yToValue(row, y)
			self._setPointRaw(row['lane'], beat, value, self._curveAt(row['lane'], beat))
			self._changed()
			self._startPointDrag(self._rowFor(row['lane']) or row, beat)

	def _rightClick(self, x, y):
		hit = self._hit(x, y) if y >= self.Top else None
		if hit is None:
			return
		kind, row = hit[0], hit[1]
		if kind == 'gate':
			self._snapshot()
			self.CycleGate(row['lane'], -1)
		elif kind == 'steps':
			self._snapshot()
			cell = self._cellAt(x)
			self.SetCells(row['lane'], cell, cell, False)    # right-click: erase the cell
			self._select(row['lane'])
		elif kind == 'point':
			self._snapshot()
			self.DeletePoint(row['lane'], row['points'][hit[2]][0], beats=True)
			self._select(row['lane'])
		elif kind == 'name':
			self._snapshot()
			self.SetLaneEnabled(row['lane'], not row['enabled'])
			self._status('Lane {} {}'.format(row['name'], 'on' if not row['enabled'] else 'off'))

	def PanDrag(self, x, y):
		"""Move the view so the point grabbed at _panStart follows the mouse."""
		c = self.ownerComp
		x0, y0, vs0, sy0 = self._panStart
		w, _ = self.ViewSize()
		c.par.Viewstart = max(0.0, vs0 - (x - x0) / (w - self.LEFT) * c.par.Viewlength.eval())
		self.SetScroll(sy0 - (y - y0))

	def _button(self, bid):
		c = self.ownerComp
		if bid == 'play':
			self.TogglePlay()
		elif bid == 'rewind':
			self.Rewind()
		elif bid == 'loop':
			c.par.Loop = not c.par.Loop.eval()
		elif bid == 'tb_beats':
			c.par.Timebase = 'beats'
		elif bid == 'tb_secs':
			c.par.Timebase = 'seconds'
		elif bid == 'fit':
			self.Fit()
		elif bid == 'snap':
			c.par.Snap = not c.par.Snap.eval()
		elif bid == 'addtrack':
			self.AddTrackFromView()
		elif bid == 'addlane':
			self.SetPicking(not self.Picking)
		elif bid == 'fullscreen':
			self.ToggleFullscreen()
		elif bid == 'grid_down':
			self.StepGrid(False)
		elif bid == 'grid_up':
			self.StepGrid(True)
		elif bid == 'grid':
			self.ToggleGridAuto()
		elif bid == 'pane':
			self.OpenPane()
		self.Refresh()

	# ================================================================== point editing (Phase 3)

	PAD = 6.0            # must match 'pad' in glsl_view_pixel.glsl
	HIT_R = 7.0          # click radius around a point (layout px)

	def _hit(self, x, y):
		"""What is under (x, y): ('point', row, index) / ('lane', row) / ('name', row) / ('track', row) / None."""
		w, _ = self.ViewSize()
		vs, vl = self.ownerComp.par.Viewstart.eval(), self.ownerComp.par.Viewlength.eval()
		ppb = (w - self.LEFT) / max(vl, 1e-6)
		for r in self.Rows():
			if not (r['y0'] <= y < r['y1']):
				continue
			if r['type'] == 1:
				return ('track', r)
			if x < self.LEFT:
				if x >= self.BADGE_X - 4 and self._badgeHit(r, y):
					return ('badge', r)
				if r.get('mode') == 'steps' and self.GATE_X - 4 <= x < self.BADGE_X - 4:
					return ('gate', r)
				return ('name', r)
			if r.get('mode') == 'steps':
				return ('steps', r)
			best, bestD = None, self.HIT_R
			for j, (b, val, _) in enumerate(r['points']):
				px = self.LEFT + (b - vs) * ppb
				py = self._valueToY(r, val)
				d = ((px - x) ** 2 + (py - y) ** 2) ** 0.5
				if d <= bestD:
					best, bestD = j, d
			return ('point', r, best) if best is not None else ('lane', r)
		return None

	def _valueToY(self, r, value):
		span = (r['max'] - r['min']) or 1.0
		n = min(max((value - r['min']) / span, 0.0), 1.0)
		return r['y0'] + self.PAD + (1.0 - n) * (r['y1'] - r['y0'] - 2 * self.PAD)

	def _yToValue(self, r, y):
		h = max(r['y1'] - r['y0'] - 2 * self.PAD, 1.0)
		n = min(max(1.0 - (y - r['y0'] - self.PAD) / h, 0.0), 1.0)
		v = r['min'] + n * (r['max'] - r['min'])
		lr = self._laneRow(r['lane'])
		o = op(self.lanes[lr, 'op'].val) if lr else None
		p = getattr(o.par, self.lanes[lr, 'par'].val, None) if o is not None else None
		if p is not None and (p.isToggle or p.isInt):
			v = float(round(v))
		return v

	def _snapBeat(self, b, ctrl=False):
		"""Snap to the minor grid when Snap is on (hold Ctrl to place freely)."""
		b = max(0.0, b)
		if self.ownerComp.par.Snap.eval() and not ctrl:
			step = self.SnapStep()
			b = round(b / step) * step
		return round(b, 6)

	def _rowFor(self, lane):
		return next((r for r in self.Rows() if r.get('lane') == lane), None)

	def _curveAt(self, lane, beat):
		"""New points inherit the curve of the point before them."""
		prev = [p for p in self.Points(lane) if p[0] < beat]
		return prev[-1][2] if prev else 'linear'

	def _pointRow(self, lane, beat):
		for r in range(1, self.points.numRows):
			if self.points[r, 'lane'].val == lane and abs(float(self.points[r, 'beat'].val) - beat) < 1e-5:
				return r
		return None

	def _setPointRaw(self, lane, beat, value, curve='linear'):
		"""Write a point without re-baking (callers call _changed)."""
		r = self._pointRow(lane, beat)
		if r is None:
			self.points.appendRow([lane, '{:.6g}'.format(beat), '{:.6g}'.format(value), curve])
		else:
			self.points[r, 'value'] = '{:.6g}'.format(value)

	def _startPointDrag(self, row, beat):
		others = [p[0] for p in self.Points(row['lane']) if abs(p[0] - beat) > 1e-5]
		prev = max([b for b in others if b < beat], default=None)
		nxt = min([b for b in others if b > beat], default=None)
		self._drag = 'point'
		self._dragInfo = {'row': dict(row), 'tableRow': self._pointRow(row['lane'], beat),
						  'lo': (prev + 1e-3) if prev is not None else 0.0,
						  'hi': (nxt - 1e-3) if nxt is not None else 1e9}
		self._select(row['lane'], beat)

	def _dragPointTo(self, x, y):
		d = getattr(self, '_dragInfo', None)
		if not d or d['tableRow'] is None or d['tableRow'] >= self.points.numRows:
			return
		shift, ctrl, alt = self._modifiers()
		b = min(max(self._snapBeat(self._xToBeat(x), ctrl), d['lo']), d['hi'])
		v = self._yToValue(d['row'], y)
		tr = d['tableRow']
		self.points[tr, 'beat'] = '{:.6g}'.format(b)
		self.points[tr, 'value'] = '{:.6g}'.format(v)
		self._sel = (d['row']['lane'], float('{:.6g}'.format(b)))
		self._changed()
		self._status('{}  {}  =  {:.4g}'.format(d['row']['name'], self.FormatTime(b), v))

	def _pencilAt(self, x, y):
		"""Shift + drag: draw points on every grid step, replacing what was there."""
		pen = self._pencil
		row = pen['row']
		shift, ctrl, alt = self._modifiers()
		step = self.SnapStep() / (4.0 if ctrl else 1.0)
		b = round(max(0.0, round(self._xToBeat(x) / step) * step), 6)
		v = self._yToValue(row, y)
		last = pen['last']
		if last is not None and abs(b - last[0]) > 1e-6:
			a0, a1 = min(last[0], b), max(last[0], b)
			for r in reversed(range(1, self.points.numRows)):
				if self.points[r, 'lane'].val == row['lane'] and a0 + 1e-6 < float(self.points[r, 'beat'].val) < a1 - 1e-6:
					self.points.deleteRow(r)
			# fill skipped grid steps when the mouse moves fast
			n = int(round((a1 - a0) / step))
			for k in range(1, n):
				bb = round(last[0] + (b - last[0]) * k / n, 6)
				self._setPointRaw(row['lane'], bb, last[1] + (v - last[1]) * k / n)
		self._setPointRaw(row['lane'], b, v)
		pen['last'] = (b, v)
		self._select(row['lane'], b, refresh=False)
		self._changed()

	def CycleCurve(self, lane, beat):
		r = self._pointRow(lane, beat)
		if r is None:
			return
		self._snapshot()
		cur = self.points[r, 'curve'].val or 'linear'
		self.points[r, 'curve'] = CURVES[(CURVES.index(cur) + 1) % len(CURVES)] if cur in CURVES else 'linear'
		self._changed()
		self._status('Curve after point: ' + self.points[r, 'curve'].val)

	def SetSelectedCurve(self, curve):
		sel = getattr(self, '_sel', None)
		if not sel or sel[1] is None or curve not in CURVES:
			return
		r = self._pointRow(*sel)
		if r is not None:
			self._snapshot()
			self.points[r, 'curve'] = curve
			self._changed()
			self._status('Curve after point: ' + curve)

	def DeleteSelected(self):
		"""Delete key: the selected point, or the selected lane when no point is selected."""
		sel = getattr(self, '_sel', None)
		if not sel:
			track = getattr(self, '_selTrack', None)
			if track and self._trackRow(track) is not None:
				self._snapshot()
				self.RemoveTrack(track)
				self._selTrack = None
				self._changed()
			return
		lane, beat = sel
		self._snapshot()
		if beat is not None:
			self.DeletePoint(lane, beat, beats=True)
			self._select(lane)
		else:
			self.RemoveLane(lane)
			self._select(None)

	# ---------------------------------------------------------------- selection

	def _select(self, lane, beat=None, refresh=True):
		self._sel = (lane, beat) if lane else None
		self._selTrack = None
		if refresh:
			self.Refresh()

	def _selUniform(self, rows):
		"""(layout row of selected point, point index, layout row of selected lane)."""
		sel = getattr(self, '_sel', None)
		if not sel:
			track = getattr(self, '_selTrack', None)
			i = next((k for k, r in enumerate(rows) if r['type'] == 1 and r['track'] == track), -1)
			return (-1, -1, i)
		for i, r in enumerate(rows):
			if r.get('lane') == sel[0]:
				j = -1
				if sel[1] is not None:
					j = next((k for k, p in enumerate(r['points']) if abs(p[0] - sel[1]) < 1e-5), -1)
				return (i if j >= 0 else -1, j, i)
		return (-1, -1, -1)

	# ---------------------------------------------------------------- adding tracks / lanes from the view

	def _targetTrack(self):
		"""Where a new lane goes: the selected lane's track, the selected track, else the last track."""
		sel = getattr(self, '_sel', None)
		if sel:
			r = self._laneRow(sel[0])
			if r is not None:
				return self.lanes[r, 'track'].val
		track = getattr(self, '_selTrack', None)
		if track and self._trackRow(track) is not None:
			return track
		tracks = self.Tracks()
		return tracks[-1] if tracks else 'Track 1'

	def AddTrackFromView(self):
		self._snapshot()
		names = set(self.Tracks())
		i = len(names) + 1
		while 'Track {}'.format(i) in names:
			i += 1
		name = self.AddTrack('Track {}'.format(i))
		self._sel = None
		self._selTrack = name
		self.Refresh()
		return name

	@property
	def Picking(self):
		return bool(getattr(self, '_picking', False))

	def SetPicking(self, on):
		"""+ LANE: the next parameter clicked in any parameter dialog becomes a lane."""
		self._picking = bool(on)
		self.ownerComp.op('chopexec_pick').par.active = self._picking
		msg = ('Click a parameter (its name or value) in any parameter dialog to automate it on "{}"'
			   .format(self._targetTrack()) if on else 'Pick cancelled')
		self._status(msg)
		ui.status = 'Arrangement: ' + msg
		self.Refresh()

	def OnGlobalClick(self):
		"""chopexec_pick: left click anywhere in TouchDesigner while picking."""
		if not self.Picking:
			return
		p = ui.rolloverPar
		if p is None:
			# Over a parameter's name TD reports a ParGroup. bool(ParGroup) raises, so test explicitly.
			grp = getattr(ui, 'rolloverParGroup', None)
			p = grp[0] if (grp is not None and len(grp) > 0) else None
		if p is None or not hasattr(p, 'owner'):
			return                                  # clicked something else: keep waiting
		if p.owner == self.ownerComp or self.ownerComp.path + '/' in p.owner.path + '/':
			return                                  # ignore the arrangement's own parameters
		if not (p.isNumber or p.isToggle):
			self._status('{} is not a number or toggle - pick another parameter'.format(p.name))
			ui.status = 'Arrangement: ' + self.ownerComp.par.Status.eval()
			return
		self._snapshot()
		track = self._targetTrack()
		lane = self.AddLane(track, p.owner, p.name)
		self._picking = False
		self.ownerComp.op('chopexec_pick').par.active = False
		if lane:
			self._select(lane)
			ui.status = 'Arrangement: {}:{} added to {}'.format(p.owner.name, p.name, track)
		self.Refresh()

	# ---------------------------------------------------------------- undo

	def _snapshot(self):
		undo = getattr(self, '_undo', [])
		undo.append((self.tracks.text, self.lanes.text, self.points.text))
		self._undo = undo[-50:]
		self._redo = []

	def _restore(self, state):
		self.ReleaseAll()
		self.tracks.text, self.lanes.text, self.points.text = state
		self._sel = None
		self._changed()

	def Undo(self):
		undo = getattr(self, '_undo', [])
		if not undo:
			self._status('Nothing to undo')
			return
		self._redo = getattr(self, '_redo', []) + [(self.tracks.text, self.lanes.text, self.points.text)]
		self._restore(undo.pop())
		self._status('Undo')

	def Redo(self):
		redo = getattr(self, '_redo', [])
		if not redo:
			self._status('Nothing to redo')
			return
		self._undo = getattr(self, '_undo', []) + [(self.tracks.text, self.lanes.text, self.points.text)]
		self._restore(redo.pop())
		self._status('Redo')

	# ---------------------------------------------------------------- windows

	def _window(self):
		return self.ownerComp.op('window_view')

	def _windowLabel(self):
		win = self._window()
		if not win.isOpen:
			return 'FULLSCREEN'
		return 'EXIT FULL' if win.par.size.eval() == 'fill' else 'CLOSE'

	def ToggleFullscreen(self):
		win = self._window()
		if win.isOpen:
			win.par.winclose.pulse()
		else:
			self.ClosePane()
			win.par.size = 'fill'
			win.par.borders = False
			win.par.winopen.pulse()
		run('args[0].Refresh()', self, delayFrames=2)

	def OpenWindow(self):
		win = self._window()
		if win.isOpen:
			win.par.winclose.pulse()
		self.ClosePane()
		win.par.size = 'custom'
		win.par.borders = True
		win.par.winopen.pulse()
		run('args[0].Refresh()', self, delayFrames=2)

	# ---------------------------------------------------------------- docked pane
	#
	# The view can also live in a Panel pane docked below the network editor. The pane (like the
	# window) drives the view's size, so only one of them is open at a time.

	PANE_NAME = 'arrangement'

	def _pane(self):
		"""The open docked pane showing the view, or None."""
		view = self._view()
		for p in ui.panes:
			if p.open and p.type == PaneType.PANEL and p.owner == view:
				return p
		return None

	def OpenPane(self):
		"""Toggle the view in a Panel pane split off the bottom of the network editor."""
		if self._pane():
			self.ClosePane()
			return
		win = self._window()
		if win.isOpen:
			win.par.winclose.pulse()
		cur = ui.panes.current
		host = cur if (cur is not None and cur.open and cur.type == PaneType.NETWORKEDITOR) else None
		if host is None:
			host = next((p for p in ui.panes if p.open and p.type == PaneType.NETWORKEDITOR), None)
		if host is None:
			self._status('No network editor pane to split')
			return
		pane = host.splitBottom().changeType(PaneType.PANEL)
		pane.owner = self._view()
		pane.name = self.PANE_NAME
		self._status('View opened in a pane below ' + host.name)
		run('args[0].Refresh()', self, delayFrames=2)

	def ClosePane(self):
		p = self._pane()
		if p is not None:
			p.close()
			run('args[0].Refresh()', self, delayFrames=2)


	# ---------------------------------------------------------------- step lanes
	#
	# A step lane shows a lane as on/off cells, one per grid step (Grid / snap step). On = 1, off = 0.
	# Blocks are stored as ordinary 'hold' points, so baking, playback and binding are unchanged.
	# Each step lane keeps an anchor point at beat 0 so the time before the first block reads off.

	STEP_H = 28          # step lane height (px)
	BADGE_X = 198        # x of the STEPS / CURVE badge in the name column
	GATE_X = 160         # x of the gate % label on step lanes
	GATES = (1.0, 0.9, 0.75, 0.5, 0.25)

	def _badgeHit(self, r, y):
		if r.get('mode') == 'steps':
			return True
		mid = (r['y0'] + r['y1']) / 2
		return y >= mid + 2          # curve lanes: the badge sits on the lower (range) line

	def LaneMode(self, lane):
		r = self._laneRow(lane)
		return 'steps' if r is not None and self.lanes[r, 'mode'].val == 'steps' else 'curve'

	def SetLaneMode(self, lane, mode):
		r = self._laneRow(lane)
		if r is None or mode not in ('steps', 'curve'):
			return
		self.lanes[r, 'mode'] = mode
		self._status('Lane {} shown as {}'.format(lane, mode))
		self.Refresh()

	def ToggleLaneMode(self, lane=None):
		"""Switch a lane between curve and step view (default: the selected lane). The data is unchanged."""
		if lane is None:
			sel = getattr(self, '_sel', None)
			lane = sel[0] if sel else None
		if lane is None:
			self._status('Select a lane first')
			return
		self.SetLaneMode(lane, 'curve' if self.LaneMode(lane) == 'steps' else 'steps')
		self._select(lane)

	def _cellAt(self, x):
		return int(math.floor(max(0.0, self._xToBeat(x)) / self.SnapStep()))

	def CellOn(self, lane, cell):
		"""Is the lane on (>= 0.5) at the start of grid cell <cell>? (start, so gated cells count)"""
		pts = self.Points(lane)
		if not pts:
			return False
		step = self.SnapStep()
		return self._evaluate(pts, (cell + 0.01) * step) >= 0.5

	def _gateOf(self, l):
		try:
			return min(max(float(l.get('gate') or 1), 0.05), 1.0)
		except ValueError:
			return 1.0

	def LaneGate(self, lane):
		r = self._laneRow(lane)
		return self._gateOf({'gate': self.lanes[r, 'gate'].val}) if r is not None else 1.0

	def CycleGate(self, lane, direction=1):
		"""Gate label click: 100 -> 90 -> 75 -> 50 -> 25 -> 100 % (right-click goes the other way)."""
		g = self.LaneGate(lane)
		i = min(range(len(self.GATES)), key=lambda k: abs(self.GATES[k] - g))
		self.SetLaneGate(lane, self.GATES[(i + direction) % len(self.GATES)])
		self._select(lane)

	def SetLaneGate(self, lane, gate, regate=True):
		"""Set a step lane's gate (0.05..1 of each grid step). regate: re-apply it to the lane's blocks."""
		r = self._laneRow(lane)
		if r is None:
			return
		gate = min(max(float(gate), 0.05), 1.0)
		self.lanes[r, 'gate'] = '{:g}'.format(gate)
		if regate:
			self.Regate(lane)
		self._status('Lane {} gate {:d}%'.format(lane, int(round(gate * 100))))
		self.Refresh()

	def Regate(self, lane):
		"""Rebuild a lane's on-blocks cell by cell (current grid) with the lane's gate.
		Every grid cell that is on anywhere becomes one pulse: on for gate x step, then off."""
		pts = self.Points(lane)
		if not pts:
			return
		step, gate, eps = self.SnapStep(), self.LaneGate(lane), 1e-6
		# on-spans from the current data (value >= 0.5 between consecutive points)
		ends = [p[0] for p in pts[1:]] + [max(pts[-1][0], 0.0) + step]
		cells = set()
		for (b0, v0, _), b1 in zip(pts, ends):
			if v0 >= 0.5 and b1 > b0:
				k0, k1 = int(math.floor(b0 / step + eps)), int(math.ceil(b1 / step - eps))
				cells.update(range(k0, max(k1, k0 + 1)))
		tailOn = pts[-1][1] >= 0.5          # lane ends on: keep it on past the last point
		new = [(0.0, 0.0, 'hold')]
		for k in sorted(cells):
			a = round(k * step, 6)
			new += [(a, 1.0, 'hold'), (round(a + gate * step, 6), 0.0, 'hold')]
		if tailOn and cells:
			new[-1] = (new[-1][0], 1.0 if gate >= 0.999 else 0.0, 'hold')
		self._writeLane(lane, new)
		self._changed()

	def _writeLane(self, lane, pts):
		"""Replace a lane's points with pts (sorted, later points win at equal beats), dropping repeats."""
		byBeat = {}
		for bt, v, c in pts:
			byBeat[round(bt, 6)] = (round(bt, 6), v, c)
		tidy = []
		for bt, v, c in sorted(byBeat.values()):
			if tidy and tidy[-1][2] == 'hold' and abs(tidy[-1][1] - v) < 1e-9:
				continue
			tidy.append((bt, v, c))
		fmt = [(lane, '{:.6g}'.format(bt), '{:.6g}'.format(v), c) for bt, v, c in tidy]
		if [(lane, '{:.6g}'.format(bt), '{:.6g}'.format(v), c) for bt, v, c in self.Points(lane)] == fmt:
			return                                                # nothing changed (e.g. painting an already-on cell)
		d = self.points._dat
		col = [cell.val for cell in d.col('lane')]
		for r in reversed(range(1, len(col))):
			if col[r] == lane:
				d.deleteRow(r)
		self._ver += 1
		self.points.appendRows([list(row) for row in fmt])
		# patch the parsed cache with what was just written instead of re-parsing the whole table
		cache, tk = getattr(self, '_ptsCache', None), getattr(self, '_tk', None)
		if cache is not None and tk is not None and cache[0] == tk[2]:
			parsed = dict(cache[1])
			parsed[lane] = sorted((float(b), float(v), c or 'linear') for _, b, v, c in fmt)
			if not parsed[lane]:
				del parsed[lane]
			key = tk[2] + 1
			self._tk = (absTime.frame, self._ver, key, (self.tracks.text, self.lanes.text, self.points.text))
			self._ptsCache = (key, parsed)

	def SetCells(self, lane, first, last, on):
		"""Set grid cells first..last (inclusive) on or off. With a gate below 100% every cell
		becomes its own pulse: on for gate x step, then off until the next cell."""
		step, gate = self.SnapStep(), self.LaneGate(lane)
		if not on or gate >= 0.999:
			self.SetStepRange(lane, first * step, (last + 1) * step, on)
			return
		pts = self.Points(lane)
		for k in range(first, last + 1):                      # edit in memory, write the table once
			a = k * step
			pts = self._stepRange(pts, a, a + gate * step, True)
			pts = self._stepRange(pts, a + gate * step, a + step, False)
		self._writeLane(lane, pts)
		self._changed()

	def SetStepRange(self, lane, a, b, on, commit=True):
		"""Make the lane 1 (on) or 0 (off) from beat a to beat b, as hold points, and tidy up."""
		a, b = round(max(0.0, a), 6), round(max(0.0, b), 6)
		if b <= a:
			return
		self._writeLane(lane, self._stepRange(self.Points(lane), a, b, on))
		if commit:
			self._changed()

	def _stepRange(self, pts, a, b, on):
		"""SetStepRange on a point list in memory: returns the new list."""
		a, b = round(max(0.0, a), 6), round(max(0.0, b), 6)
		if b <= a:
			return pts
		eps = 1e-6
		if not pts or pts[0][0] > eps:
			pts = [(0.0, self._evaluate(pts, 0.0) if pts and pts[0][0] <= eps else 0.0, 'hold')] + pts
		after = self._evaluate(pts, b)                          # what the lane does from b onwards
		keep = [p for p in pts if p[0] < a - eps or p[0] > b + eps]
		keep += [(a, 1.0 if on else 0.0, 'hold'), (b, after, 'hold')]
		keep.sort(key=lambda p: p[0])
		# hard edges: whatever leads into a block must hold, not ramp
		keep = [(bt, v, 'hold' if a - eps <= bt <= b + eps or (i + 1 < len(keep) and keep[i + 1][0] >= a - eps and bt < a) else c)
				for i, (bt, v, c) in enumerate(keep)]
		# drop points that repeat the previous held value
		tidy = []
		for bt, v, c in keep:
			if tidy and tidy[-1][2] == 'hold' and abs(tidy[-1][1] - v) < 1e-9:
				continue
			tidy.append((bt, v, c))
		return tidy

	# ---------------------------------------------------------------- waveform row
	#
	# View page "Waveform Audio": any Audio File In CHOP. Its file is read whole by filein_wave
	# (WAV / AIFF, any bit depth, channels or rate) and view/script_wave reduces it to one texel per
	# time slice: r = peak, g = RMS (both normalised to the file's loudest peak). The song is assumed
	# to start at beat 0 and to match TouchDesigner's tempo.

	WAVE_EXT = ('.wav', '.wave', '.aif', '.aiff')
	MAX_BINS = 16384     # texture width limit

	def WaveFile(self):
		"""Path of the Waveform Audio CHOP's file, or '' if none / not a WAV or AIFF."""
		par = getattr(self.ownerComp.par, 'Waveaudio', None)
		o = par.eval() if par is not None else None
		f = getattr(o.par, 'file', None) if o is not None else None
		path = f.eval() if f is not None else ''
		return path if path and path.lower().endswith(self.WAVE_EXT) else ''

	def FillWave(self, scriptOp):
		import numpy as np
		f = self.ownerComp.op('filein_wave')
		info = {'bins': 0, 'perBeat': 1.0}
		arr = None
		if self.WaveFile() and f is not None and f.numChans and f.numSamples > 1:
			a = np.abs(f.numpyArray()).max(axis=0)                 # loudest channel per sample
			perBeatSamples = f.rate * 60.0 / self.Bpm
			beats = len(a) / perBeatSamples
			perBeat = max(1, min(128, int(self.MAX_BINS / max(beats, 1e-6))))
			binLen = perBeatSamples / perBeat
			nb = max(1, min(self.MAX_BINS, int(np.ceil(len(a) / binLen))))
			starts = np.minimum((np.arange(nb) * binLen).astype(np.int64), len(a) - 1)
			peak = np.maximum.reduceat(a, starts)
			counts = np.diff(np.append(starts, len(a))).clip(min=1)
			rms = np.sqrt(np.add.reduceat(a * a, starts) / counts)
			norm = max(float(peak.max()), 1e-9)
			arr = np.zeros((1, nb, 4), dtype=np.float32)
			arr[0, :, 0] = peak / norm
			arr[0, :, 1] = rms / norm
			arr[0, :, 3] = 1.0
			info = {'bins': nb, 'perBeat': float(perBeat)}
		if arr is None:
			arr = np.zeros((1, 1, 4), dtype=np.float32)
		changed = scriptOp.fetch('wave', None) != info
		scriptOp.store('wave', info)
		scriptOp.copyNumpyArray(arr)
		if changed:
			run('args[0].Refresh()', self, delayFrames=1)     # row offsets / uniforms follow the new file

	WAVE_ROW = 48        # waveform row height (px) when shown

	def _waveInfo(self):
		s = self.ownerComp.op('view/script_wave')
		return s.fetch('wave', {'bins': 0, 'perBeat': 1.0}) if s is not None else {'bins': 0, 'perBeat': 1.0}

	@property
	def WaveH(self):
		"""Height of the waveform row: 0 when there is no waveform or it is hidden."""
		show = getattr(self.ownerComp.par, 'Showwave', None)
		if show is None or not show.eval() or not self.WaveFile():
			return 0
		return self.WAVE_ROW if self._waveInfo()['bins'] > 0 else 0

	@property
	def Top(self):
		"""y where the lane rows start (below the header, ruler and waveform row)."""
		return self.HEADER + self.RULER + self.WaveH

	def _waveUniform(self):
		info = self._waveInfo()
		return (float(self.WaveH), float(info['perBeat']), float(info['bins']),
				self.AudioOffsetMs() / 1000.0 * self.Bpm / 60.0)      # w: offset in beats


	# ---------------------------------------------------------------- transport (Ableton style)
	#
	# The start marker is where the playhead was last put (click / drag on the ruler or waveform,
	# |<, Locate). Play always starts from it, so stop + play returns to the same spot.
	# Shift+Space instead continues from where playback stopped.

	def StartMarker(self):
		return float(self.ownerComp.fetch('startMarker', 0.0))

	def TogglePlay(self, resume=False):
		"""Playing -> stop (the playhead stays put). Stopped -> play from the start marker,
		or from the current position when resume=True."""
		c = self.ownerComp
		if c.par.Play.eval():
			c.par.Play = False
		else:
			if not resume:
				self.Locate(self.StartMarker(), beats=True)
			c.par.Play = True
		self.Refresh()

	# ---------------------------------------------------------------- audio offset
	#
	# Audio Offset (ms, View page): where the audio file starts relative to beat 0.
	# Positive = the audio starts later (silence until then); negative = the audio starts that far
	# into the file. Used by the waveform row and by AudioSeconds() / AudioPlaying(), which an
	# Audio File In CHOP's Index / Play parameters can reference.

	def AudioOffsetMs(self):
		par = getattr(self.ownerComp.par, 'Audiooffset', None)
		return float(par.eval()) if par is not None else 0.0

	def AudioSeconds(self):
		"""Position in the audio file (seconds) for the current playhead, never below 0."""
		secs = float(self.ownerComp.op('null_playhead')['beats']) * 60.0 / self.Bpm
		return max(0.0, secs - self.AudioOffsetMs() / 1000.0)

	def AudioPlaying(self):
		"""True while the arrangement plays and the playhead is past the audio's start."""
		secs = float(self.ownerComp.op('null_playhead')['beats']) * 60.0 / self.Bpm
		return bool(self.ownerComp.par.Play.eval()) and secs >= self.AudioOffsetMs() / 1000.0

	def _dragOffsetTo(self, x):
		"""Ctrl + drag in the waveform row: the waveform follows the mouse (Shift: 1/4 speed, fine)."""
		x0, off0 = self._offsetStart
		w, _ = self.ViewSize()
		pxPerBeat = (w - self.LEFT) / max(self.ownerComp.par.Viewlength.eval(), 1e-6)
		shift = self._modifiers()[0]
		dBeats = (x - x0) / pxPerBeat * (0.25 if shift else 1.0)
		ms = round(off0 + dBeats * 60.0 / self.Bpm * 1000.0, 1)
		self.ownerComp.par.Audiooffset = ms
		self._status('Audio offset {:+.1f} ms'.format(ms))
		self.Refresh()

