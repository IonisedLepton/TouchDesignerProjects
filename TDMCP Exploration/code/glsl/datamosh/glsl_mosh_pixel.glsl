// Datamosh pixel shader
// Emulates P-frame datamoshing: instead of showing the new frame, the previous
// OUTPUT is pushed around by the motion vectors of the new footage, and only the
// frame difference (residual) is added on top. Fresh pixels leak back in via
// Refresh / Block Refresh, or all at once with the I-Frame toggle.
//
// Inputs:  0 = current frame, 1 = previous input frame, 2 = previous output (feedback)
// All uniforms are driven from the custom parameters on the parent "datamosh" COMP.

#define TEX_CUR  0
#define TEX_PREV 1
#define TEX_MOSH 2

uniform float uTime;          // running time from speedCHOP
uniform float uRate;          // how often the block-refresh pattern changes (per second)
uniform float uSeed;          // random pattern seed
uniform float uBlockSize;     // macroblock size in pixels
uniform float uFlowSpread;    // sample spread of the motion estimator (bigger = catches faster motion)
uniform float uDisplace;      // motion vector gain
uniform float uThreshold;     // ignore motion below this many pixels
uniform vec2  uDrift;         // constant extra push in pixels per frame (smear)
uniform float uResidual;      // how much of the frame difference bleeds in
uniform float uRefresh;       // global leak of the clean frame per frame, 0..1
uniform float uBlockRefresh;  // probability a block snaps back to the clean frame
uniform float uDecay;         // fade of the moshed image toward black per frame

out vec4 fragColor;

float Hash(vec2 p)
{
	p = fract(p * vec2(123.34, 456.21));
	p += dot(p, p + 45.32);
	return fract(p.x * p.y);
}

float Luma(vec3 c)
{
	return dot(c, vec3(0.299, 0.587, 0.114));
}

// Lucas-Kanade style motion estimate around ctr, in UV units.
// Returns motion from the previous input frame to the current one.
vec2 Flow(vec2 ctr, vec2 texel, float spread)
{
	vec2 d = texel * max(spread, 1.0);
	float a11 = 0.0, a12 = 0.0, a22 = 0.0, b1 = 0.0, b2 = 0.0;

	for (int j = -2; j < 2; j++)
	{
		for (int i = -2; i < 2; i++)
		{
			vec2 p = ctr + (vec2(i, j) + 0.5) * d;
			float ix = (Luma(texture(sTD2DInputs[TEX_CUR], p + vec2(d.x, 0.0)).rgb)
			          - Luma(texture(sTD2DInputs[TEX_CUR], p - vec2(d.x, 0.0)).rgb)) * 0.5;
			float iy = (Luma(texture(sTD2DInputs[TEX_CUR], p + vec2(0.0, d.y)).rgb)
			          - Luma(texture(sTD2DInputs[TEX_CUR], p - vec2(0.0, d.y)).rgb)) * 0.5;
			float it = Luma(texture(sTD2DInputs[TEX_CUR], p).rgb)
			         - Luma(texture(sTD2DInputs[TEX_PREV], p).rgb);
			a11 += ix * ix;
			a12 += ix * iy;
			a22 += iy * iy;
			b1  += ix * it;
			b2  += iy * it;
		}
	}

	float det = a11 * a22 - a12 * a12;
	if (abs(det) < 1e-7)
		return vec2(0.0);

	// Solve A v = -b ; v is in units of d
	vec2 v = vec2(-a22 * b1 + a12 * b2, a12 * b1 - a11 * b2) / det;
	return clamp(v, vec2(-4.0), vec2(4.0)) * d;
}

void main()
{
	vec2 uv = vUV.st;
	vec2 res = uTDOutputInfo.res.zw;
	vec2 texel = 1.0 / res;

	// --- Macroblocks: one motion vector per block, like a codec ---
	float bs = max(uBlockSize, 1.0);
	vec2 blk = floor(uv * res / bs);
	vec2 ctr = (blk + 0.5) * bs * texel;

	vec2 mv = Flow(ctr, texel, uFlowSpread);
	if (length(mv * res) < uThreshold)
		mv = vec2(0.0);

	// --- P-frame: move the previous output along the motion vectors ---
	vec2 muv = uv - mv * uDisplace - uDrift * texel;
	vec4 mosh = texture(sTD2DInputs[TEX_MOSH], muv);

	vec4 cur  = texture(sTD2DInputs[TEX_CUR], uv);
	vec4 prev = texture(sTD2DInputs[TEX_PREV], uv);

	// Residual: the part of the new frame the codec would send as a difference
	mosh.rgb += (cur.rgb - prev.rgb) * uResidual;
	mosh.rgb *= 1.0 - clamp(uDecay, 0.0, 1.0);

	// --- I-frame leaks: global refresh and random per-block refresh ---
	float t = floor(uTime * max(uRate, 0.0)) + uSeed * 17.13;
	float refresh = clamp(uRefresh, 0.0, 1.0);
	if (Hash(blk + t) < uBlockRefresh)
		refresh = 1.0;

	vec4 col = mix(mosh, cur, refresh);
	col = clamp(col, 0.0, 1.0);
	col.a = 1.0;

	fragColor = TDOutputSwizzle(col);
}
