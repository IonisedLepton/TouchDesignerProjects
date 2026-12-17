// Liquid blob mask: a circle whose edge is pushed in and out by animated
// simplex noise, so it reads as an organic, wobbling blob. White = mosh.
// Radius and center are in units of image HEIGHT so the blob stays round on any aspect.

uniform float uRadius;      // current blob radius (driven by the growth speedCHOP)
uniform vec2  uCenter;      // offset from frame center, -0.5..0.5
uniform float uWobble;      // how far the edge is pushed in/out (fraction of radius)
uniform float uScale;       // size of the wobble features (bigger = broader lobes)
uniform float uDetail;      // mix of a finer second noise layer, 0..1
uniform float uTime;        // wobble animation time
uniform float uSoft;        // edge softness (red channel, used by Edge Mode = Blend)
uniform float uEdgeWidth;   // width of the edge gradient (green channel, used by Dissolve / Falloff)

// Output: R = blob mask with Edge Softness
//         G = wide edge field centred on the blob edge: 1 deep inside, 0 outside
out vec4 fragColor;

void main()
{
	vec2 res = uTDOutputInfo.res.zw;
	float aspect = res.x / res.y;

	vec2 p = vUV.st - 0.5 - uCenter;
	p.x *= aspect;
	float d = length(p);

	// Sample noise on a direction + time basis so the edge lobes swirl,
	// plus a positional term so the shape isn't perfectly radial.
	vec2 dir = d > 1e-5 ? p / d : vec2(0.0);
	float s = max(uScale, 0.01);
	float n1 = TDSimplexNoise(vec3(dir / s, uTime));
	float n2 = TDSimplexNoise(vec3(p * 3.0 / s, uTime * 1.7 + 11.0));
	float n3 = TDSimplexNoise(vec3(p * 9.0 / s, uTime * 2.3 + 23.0));
	float n = n1 * 0.6 + n2 * 0.4 + n3 * clamp(uDetail, 0.0, 1.0) * 0.35;

	float edge = max(uRadius, 0.0) * (1.0 + uWobble * n);
	float soft = max(uSoft, 0.0005);
	float mask = 1.0 - smoothstep(edge - soft, edge + soft, d);

	float halfW = max(uEdgeWidth, 0.0005) * 0.5;
	float field = 1.0 - smoothstep(edge - halfW, edge + halfW, d);

	fragColor = TDOutputSwizzle(vec4(mask, field, mask, 1.0));
}
