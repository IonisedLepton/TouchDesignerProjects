// RGB Split - shifts red and blue apart (and optionally green), straight or lens style.
// All uniforms are driven from the custom parameters on the parent "rgbsplit" COMP.

#define TEX_INPUT 0

uniform float uAmount;   // split distance in pixels
uniform float uAngle;    // direction in degrees
uniform float uRadial;   // 0 = uniform split, 1 = radial (lens) split
uniform float uGreen;    // green offset as a fraction of Amount
uniform float uJitter;   // random flicker 0..1
uniform float uTime;     // jitter clock (ticks at Jitter Rate per second)
uniform float uMix;      // 0 = clean, 1 = split

out vec4 fragColor;

float Hash(float n)
{
	return fract(sin(n * 127.1) * 43758.5453);
}

void main()
{
	vec2 uv = vUV.st;
	vec2 texel = uTD2DInfos[TEX_INPUT].res.xy;
	vec2 res = uTD2DInfos[TEX_INPUT].res.zw;

	// jitter: a new random amount/angle each tick
	float tick = floor(uTime);
	float amount = uAmount * (1.0 + uJitter * (Hash(tick) * 2.0 - 1.0));
	float angle = radians(uAngle) + uJitter * (Hash(tick + 17.3) * 2.0 - 1.0) * 3.14159;

	// linear direction vs radial direction (pointing out from the center, 0 at the center)
	vec2 linDir = vec2(cos(angle), sin(angle));
	vec2 fromCtr = (uv - 0.5) * vec2(res.x / res.y, 1.0);
	vec2 radDir = fromCtr * 2.0;
	vec2 dir = mix(linDir, radDir, uRadial);

	vec2 offset = dir * amount * texel;

	vec4 src = texture(sTD2DInputs[TEX_INPUT], uv);
	float r = texture(sTD2DInputs[TEX_INPUT], uv + offset).r;
	float g = texture(sTD2DInputs[TEX_INPUT], uv + offset * uGreen).g;
	float b = texture(sTD2DInputs[TEX_INPUT], uv - offset).b;

	vec4 split = vec4(r, g, b, src.a);
	fragColor = TDOutputSwizzle(mix(src, split, uMix));
}
