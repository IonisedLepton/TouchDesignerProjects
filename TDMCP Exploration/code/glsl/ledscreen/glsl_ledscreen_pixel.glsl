// LED Screen - turns the image into a grid of glowing LED dots with a crushed, punchy palette.
// Glow is added afterwards inside the COMP (blur + add).
// All uniforms are driven from the custom parameters on the parent "ledscreen" COMP.

#define TEX_INPUT 0

uniform float uCell;        // LED pitch in output pixels
uniform float uDot;         // dot radius as a fraction of the cell (0.5 = dots touch)
uniform float uSoft;        // dot edge softness
uniform float uSubpixel;    // 0 = white round dots, 1 = R/G/B subpixel stripes
uniform float uGap;         // light between the dots (0 = black gaps)
uniform float uLevels;      // colour levels per channel (<2 = off)
uniform float uContrast;
uniform float uGain;        // brightness / highlight blow-out
uniform float uSaturation;

out vec4 fragColor;

void main()
{
	vec2 res = uTD2DInfos[TEX_INPUT].res.zw;
	vec2 pix = vUV.st * res;
	float cell = max(uCell, 1.0);

	// one colour per LED: sample the cell center
	vec2 cellId = floor(pix / cell);
	vec2 center = (cellId + 0.5) * cell;
	vec3 c = texture(sTD2DInputs[TEX_INPUT], center / res).rgb;

	// crush the palette
	float l = dot(c, vec3(0.299, 0.587, 0.114));
	c = mix(vec3(l), c, uSaturation);
	c = (c - 0.5) * uContrast + 0.5;
	c = clamp(c * uGain, 0.0, 1.0);
	if (uLevels >= 2.0)
		c = floor(c * (uLevels - 1.0) + 0.5) / (uLevels - 1.0);

	// LED shape
	vec2 local = fract(pix / cell) - 0.5;                       // -0.5..0.5 inside the cell
	float round_ = 1.0 - smoothstep(uDot - uSoft, uDot + uSoft, length(local));

	float sx = fract(pix.x / cell) * 3.0;                        // three vertical subpixels
	vec3 stripe = vec3(
		1.0 - smoothstep(0.8, 1.0, sx),
		smoothstep(1.0, 1.2, sx) * (1.0 - smoothstep(1.8, 2.0, sx)),
		smoothstep(2.0, 2.2, sx) * (1.0 - smoothstep(2.8, 3.0, sx)));
	stripe *= 1.0 - smoothstep(uDot - uSoft, uDot + uSoft, abs(local.y));
	stripe *= 2.2;                                               // stripes cover less area: compensate

	vec3 mask = mix(vec3(round_), stripe, uSubpixel);
	vec3 col = c * (mask + uGap);

	fragColor = TDOutputSwizzle(vec4(col, 1.0));
}
