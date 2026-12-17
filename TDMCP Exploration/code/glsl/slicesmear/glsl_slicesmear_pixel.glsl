// Slice Smear - breaks the image into horizontal bands and drags / stretches some of them
// sideways into long streaks, like a broken scanline buffer.
// All uniforms are driven from the custom parameters on the parent "slicesmear" COMP.

#define TEX_INPUT 0

uniform float uAmount;    // fraction of bands that glitch, 0..1
uniform float uBandMin;   // smallest band height in pixels
uniform float uBandMax;   // largest band height in pixels
uniform float uShift;     // max sideways offset in pixels
uniform float uStretch;   // max horizontal stretch (1 = none, 40 = long streaks)
uniform float uFlatten;   // 0 = keep detail in a band, 1 = every row of the band identical (pure streaks)
uniform float uBlock;     // horizontal pixelation of glitched bands, in pixels (<=1 = off)
uniform float uTime;      // ticks at Rate per second - pattern re-rolls each tick
uniform float uSeed;
uniform float uMix;

out vec4 fragColor;

float Hash(vec2 p)
{
	return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453);
}

void main()
{
	vec2 uv = vUV.st;
	vec2 res = uTD2DInfos[TEX_INPUT].res.zw;
	vec2 pix = uv * res;
	float tick = floor(uTime) + uSeed * 13.17;

	// coarse rows of BandMax pixels, each cut into sub-bands of a random height >= BandMin
	float rowH = max(uBandMax, 1.0);
	float row = floor(pix.y / rowH);
	float subFrac = mix(clamp(uBandMin / rowH, 0.02, 1.0), 1.0, Hash(vec2(row, tick)));
	float subH = subFrac * rowH;
	float inRow = pix.y - row * rowH;
	float sub = floor(inRow / subH);
	vec2 band = vec2(row, sub);

	float isOn = step(Hash(band + tick * 1.7), uAmount);

	// sideways shift + stretch around a random anchor in the band
	float shift = (Hash(band + tick * 3.1) - 0.5) * 2.0 * uShift;
	float stretch = mix(1.0, max(uStretch, 1.0), Hash(band + tick * 5.3));
	float anchor = Hash(band + tick * 7.9) * res.x;
	float x = anchor + (pix.x - anchor) / stretch + shift;
	if (uBlock > 1.0)
		x = (floor(x / uBlock) + 0.5) * uBlock;

	// flatten: pull every row of the band toward the band's center row
	float bandCenter = row * rowH + min((sub + 0.5) * subH, rowH - 0.5);
	float y = mix(pix.y, bandCenter, uFlatten);

	vec2 suv = vec2(fract(x / res.x), y / res.y);
	vec4 src = texture(sTD2DInputs[TEX_INPUT], uv);
	vec4 smear = texture(sTD2DInputs[TEX_INPUT], suv);

	fragColor = TDOutputSwizzle(mix(src, smear, isOn * uMix));
}
