// Arrangement view - draws the header, ruler, track/lane rows, grid, curves, points and playhead.
// Text is drawn separately (text TOPs) and laid over this.
//
// Input 0  tex_layout : one row per track/lane row
//          col 0 = (y0, y1, type 1=track 2=lane, curveRow or -1)   y in pixels from the top
//          col 1 = (r, g, b, numPoints)
//          col 2 = (min, max, enabled, 0)
//          col 3+ = points (beat, value, 0, 0)
// Input 1  tex_curves : baked lane curves, one row per lane channel, uCurveRate samples per beat

#define TEX_LAYOUT 0
#define TEX_CURVES 1
#define TEX_WAVE 2

uniform vec3  uBands;      // header height, ruler height, left column width (px)
uniform float uRows;       // number of layout rows
uniform vec2  uView;       // view start (beats), view length (beats)
uniform float uPlayhead;   // beats
uniform vec3  uLoop;       // loop start, loop end (beats), loop on
uniform vec2  uGrid;       // minor grid step, major grid step (beats)
uniform vec2  uCurve;      // curve samples per beat, number of samples
uniform vec3  uHover;      // hover x, hover y (px from top-left), inside
uniform vec3  uBtnPlay;    // play button x0, x1, active
uniform vec3  uBtnLoop;    // loop button x0, x1, active
uniform vec3  uBtnSnap;    // snap button x0, x1, active
uniform vec3  uBtnLane;    // + lane button x0, x1, picking
uniform vec3  uBtnBeats;   // timebase switch, BEATS segment x0, x1, active
uniform vec3  uBtnSecs;    // timebase switch, SECONDS segment x0, x1, active
uniform vec3  uSel;        // selected point: layout row, point index; selected lane layout row
uniform float uScale;      // render pixels per layout pixel (monitor DPI scale)
uniform float uStep;       // step lane cell size (beats) = snap grid step
uniform vec4  uWave;       // waveform row: height (px, 0 = hidden), slices per beat, number of slices, audio offset (beats)

out vec4 fragColor;

const vec3 BG       = vec3(0.075, 0.08, 0.09);
const vec3 HEADER   = vec3(0.11, 0.115, 0.13);
const vec3 RULER    = vec3(0.145, 0.15, 0.17);
const vec3 LEFTCOL  = vec3(0.12, 0.125, 0.14);
const vec3 LINE     = vec3(0.2, 0.21, 0.24);

float BeatToX(float b, float W)
{
	return uBands.z + (b - uView.x) / uView.y * (W - uBands.z);
}

float CurveValue(float row, float beat)
{
	float s = clamp(beat * uCurve.x, 0.0, uCurve.y - 1.0);
	float s0 = floor(s);
	float a = texelFetch(sTD2DInputs[TEX_CURVES], ivec2(int(s0), int(row)), 0).r;
	float b = texelFetch(sTD2DInputs[TEX_CURVES], ivec2(int(min(s0 + 1.0, uCurve.y - 1.0)), int(row)), 0).r;
	return mix(a, b, s - s0);
}

// baked value without interpolation (step lanes: hard on/off edges)
float CurveValueStep(float row, float beat)
{
	float s = clamp(floor(beat * uCurve.x + 0.001), 0.0, uCurve.y - 1.0);
	return texelFetch(sTD2DInputs[TEX_CURVES], ivec2(int(s), int(row)), 0).r;
}

// grid line strength at x for the plot area / ruler
float Grid(float beat, float pxPerBeat)
{
	float minorD = abs(fract(beat / uGrid.x + 0.5) - 0.5) * uGrid.x * pxPerBeat;
	float majorD = abs(fract(beat / uGrid.y + 0.5) - 0.5) * uGrid.y * pxPerBeat;
	if (majorD < 0.6) return 1.0;
	if (minorD < 0.6) return 0.45;
	return 0.0;
}

void main()
{
	vec2 res = uTDOutputInfo.res.zw / max(uScale, 1.0);   // layout pixels
	float W = res.x;
	vec2 px = vUV.st * res;
	float x = px.x;
	float y = res.y - px.y;                    // from the top
	float H = uBands.x, R = uBands.y, L = uBands.z;
	float pxPerBeat = (W - L) / uView.y;
	float beat = uView.x + (x - L) / pxPerBeat;
	bool plot = x >= L;

	vec3 col = BG;

	if (y < H)
	{
		col = HEADER;
		// header buttons: subtle box, orange when active
		vec3 btns[6] = vec3[6](uBtnPlay, uBtnLoop, uBtnSnap, uBtnLane, uBtnBeats, uBtnSecs);
		for (int i = 0; i < 6; i++)
		{
			vec3 b = btns[i];
			if (x >= b.x && x <= b.y && y > 8.0 && y < H - 8.0)
				col = b.z > 0.5 ? vec3(0.85, 0.45, 0.12) : vec3(0.17, 0.18, 0.2);
		}
		// divider between the two timebase segments
		if (abs(x - uBtnSecs.x) < 0.75 && y > 8.0 && y < H - 8.0) col = HEADER;
		if (y > H - 1.0) col = LINE;
	}
	else if (y < H + R)
	{
		col = plot ? RULER : LEFTCOL;
		if (plot)
		{
			// loop region
			if (beat >= uLoop.x && beat <= uLoop.y)
				col = mix(col, uLoop.z > 0.5 ? vec3(0.85, 0.55, 0.2) : vec3(0.4), 0.35);
			// ticks: majors full height, minors from the bottom third
			float g = Grid(beat, pxPerBeat);
			float tickTop = g > 0.9 ? H : H + R * 0.6;
			if (g > 0.0 && y > tickTop) col = mix(col, vec3(0.6), 0.6);
		}
		if (y > H + R - 1.0) col = LINE;
	}
	else if (y < H + R + uWave.x)
	{
		// waveform row: peak outline + brighter RMS core, max over the slices under this pixel
		col = plot ? vec3(0.085, 0.09, 0.1) : LEFTCOL;
		float wbeat = beat - uWave.w;              // position in the audio file (beats)
		if (plot)
		{
			float g = Grid(beat, pxPerBeat);
			col = mix(col, LINE * 1.2, g * 0.6);
		}
		if (plot && wbeat >= 0.0)
		{
			float sA = max(wbeat - 0.5 / pxPerBeat, 0.0) * uWave.y;
			float sB = (wbeat + 0.5 / pxPerBeat) * uWave.y;
			float pk = 0.0, rm = 0.0;
			int n = int(clamp(ceil(sB - sA), 1.0, 64.0));
			float stepS = max((sB - sA) / float(n), 1e-4);
			for (int i = 0; i < n; i++)
			{
				float si = sA + (float(i) + 0.5) * stepS;
				if (si >= uWave.z) break;
				vec4 w = texelFetch(sTD2DInputs[TEX_WAVE], ivec2(int(si), 0), 0);
				pk = max(pk, w.r);
				rm = max(rm, w.g);
			}
			float mid = H + R + uWave.x * 0.5;
			float halfH = uWave.x * 0.5 - 3.0;
			float d = abs(y - mid);
			if (d <= max(pk * halfH, 0.5)) col = vec3(0.42, 0.45, 0.5);
			if (d <= rm * halfH) col = vec3(0.72, 0.76, 0.82);
		}
		if (y > H + R + uWave.x - 1.0) col = LINE;
	}
	else
	{
		// find the row under this pixel
		int found = -1;
		vec4 c0 = vec4(0.0);
		for (int i = 0; i < int(uRows); i++)
		{
			c0 = texelFetch(sTD2DInputs[TEX_LAYOUT], ivec2(0, i), 0);
			if (y >= c0.x && y < c0.y) { found = i; break; }
		}
		if (found >= 0)
		{
			vec4 c1 = texelFetch(sTD2DInputs[TEX_LAYOUT], ivec2(1, found), 0);
			vec4 c2 = texelFetch(sTD2DInputs[TEX_LAYOUT], ivec2(2, found), 0);
			vec3 tcol = c1.rgb;
			bool enabled = c2.z > 0.5;
			if (!enabled) tcol = vec3(dot(tcol, vec3(0.33)) * 0.6);
			float y0 = c0.x, y1 = c0.y;

			if (c0.z < 1.5)
			{
				// track header row
				col = plot ? mix(BG, tcol, 0.12) : mix(LEFTCOL, tcol, 0.55);
				if (!plot && found == int(uSel.z)) col = mix(col, vec3(1.0), 0.18);   // selected track
			}
			else
			{
				// lane row
				col = plot ? vec3(0.09, 0.095, 0.105) : LEFTCOL;
				if (!plot && found == int(uSel.z)) col = mix(LEFTCOL, tcol, 0.22);   // selected lane
				if (!plot && x < 5.0) col = tcol;
				if (plot)
				{
					float g = Grid(beat, pxPerBeat);
					col = mix(col, LINE * 1.2, g * 0.8);
					if (beat >= uLoop.x && beat <= uLoop.y && uLoop.z > 0.5)
						col = mix(col, vec3(0.85, 0.55, 0.2), 0.03);

					float pad = 6.0;
					float h = (y1 - y0) - 2.0 * pad;
					float lo = c2.x, hi = c2.y;
					float span = abs(hi - lo) < 1e-6 ? 1.0 : (hi - lo);
					if (c2.w > 0.5)
					{
						// step lane: one cell per grid step, lit where the lane is on (>= 0.5)
						float cellPx = uStep * pxPerBeat;
						float inCell = (beat / uStep - floor(beat / uStep)) * cellPx;   // px from the cell's left edge
						bool gap = cellPx >= 4.0 && inCell < 1.0;
						bool inside = y > y0 + 4.0 && y < y1 - 5.0 && beat >= 0.0;
						bool on = c0.w >= 0.0 && CurveValueStep(c0.w, beat) >= 0.5;
						if (inside && !gap)
							col = on ? mix(tcol, vec3(1.0), 0.12) : mix(col, vec3(0.2, 0.21, 0.23), cellPx >= 4.0 ? 0.55 : 0.0);
					}
					else if (c0.w >= 0.0)
					{
						// curve: y range covered between x-0.5 and x+0.5 px, so steep parts stay connected
						float bA = beat - 0.5 / pxPerBeat, bB = beat + 0.5 / pxPerBeat;
						float nA = clamp((CurveValue(c0.w, bA) - lo) / span, 0.0, 1.0);
						float nB = clamp((CurveValue(c0.w, bB) - lo) / span, 0.0, 1.0);
						float yA = y0 + pad + (1.0 - nA) * h;
						float yB = y0 + pad + (1.0 - nB) * h;
						float yMin = min(yA, yB) - 0.9, yMax = max(yA, yB) + 0.9;
						float yMid = 0.5 * (yA + yB);
						if (y > yMid) col = mix(col, tcol, 0.16);                       // fill under the curve
						if (y >= yMin && y <= yMax) col = mix(tcol, vec3(1.0), 0.15);    // the line
					}
					// points
					int np = int(c1.a);
					for (int j = 0; j < np; j++)
					{
						vec4 p = texelFetch(sTD2DInputs[TEX_LAYOUT], ivec2(3 + j, found), 0);
						float pxp = BeatToX(p.x, W);
						float n = clamp((p.y - lo) / span, 0.0, 1.0);
						float pyp = y0 + pad + (1.0 - n) * h;
						float d = length(vec2(x - pxp, y - pyp));
						bool sel = (found == int(uSel.x) && j == int(uSel.y));
						if (sel)
						{
							if (d < 7.0) col = vec3(1.0);
							if (d < 5.0) col = vec3(1.0, 0.62, 0.2);   // selected point
						}
						else if (d < 4.5) col = d < 3.0 ? mix(tcol, vec3(1.0), 0.5) : vec3(0.95);
					}
				}
			}
			if (y > y1 - 1.0) col = LINE;          // row separator
		}
	}

	// left column border
	if (y >= H && abs(x - L) < 0.5) col = LINE * 1.5;

	// playhead
	if (y >= H)
	{
		float phx = BeatToX(uPlayhead, W);
		if (phx >= L && abs(x - phx) < 0.75) col = vec3(0.95);
		if (y < H + R && phx >= L && abs(x - phx) < (H + R - y) * 0.45) col = vec3(0.95);
	}

	// hover cross-hair in the ruler
	if (uHover.z > 0.5 && y >= H && y < H + R && x >= L && abs(x - uHover.x) < 0.5)
		col = mix(col, vec3(1.0), 0.35);

	fragColor = TDOutputSwizzle(vec4(col, 1.0));
}
