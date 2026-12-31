#version 150

// Native-resolution dialogue panel: metallic silver bevel frame, GBA-tinted
// scanline glass, reconstructed 'Z' watermark, crisp text/portrait, and drop shadow.
in vec2 vLocal;

uniform vec2 uSize;             // panel size in GBA px (e.g. 160x64 or 64x64)
uniform int uMode;              // 0 = scanline text box, 1 = portrait panel
uniform sampler2D uContentTex;  // GL_NEAREST: crisp text RGBA (mode 0) or portrait RGBA (mode 1)
uniform sampler2D uWatermarkTex;// GL_LINEAR: smooth reconstructed 'Z' emblem mask (mode 0)
uniform float uOpacity;         // glass backdrop opacity (~0.90)
uniform float uAlpha;           // sprite alpha multiplier (1.0 normally)
uniform float uShout;           // > 0 while ALL-CAPS shout is active
uniform vec3 uPalScale;         // GBA palette fade scale
uniform vec3 uPalBias;          // GBA palette fade bias
uniform vec3 uFill;             // the box's GBA odd-row fill colour (0..1)
uniform vec3 uWatermark;        // the box's GBA 'Z' watermark shade (0..1)

out vec4 fragColor;

float sd_round_box(vec2 p, vec2 b, float r) {
    vec2 q = abs(p) - b + vec2(r);
    return length(max(q, 0.0)) + min(max(q.x, q.y), 0.0) - r;
}

void main() {
    vec2 half_sz = uSize * 0.5;
    vec2 p = vLocal - half_sz;

    // Inset outer edge by 0.5 GBA px so adjacent portrait (8..72) and text box
    // (72..232) form a crisp 1.0 px machined gap while keeping the inner glass
    // opening aligned with the GBA's exact 3.0 px border (no art clipping).
    const float kOuterInset = 0.5;
    const float kInnerEdge = 3.0;
    const float kOuterRadius = 2.0;
    const float kInnerRadius = 0.9;

    float d_out = sd_round_box(p, half_sz - vec2(kOuterInset), kOuterRadius);
    float d_in = sd_round_box(p, half_sz - vec2(kInnerEdge), kInnerRadius);
    float aa = max(fwidth(d_out), 0.04);

    // ---- 1. Light, tight outer drop shadow ---------------------------------
    vec2 p_sh = p - vec2(0.0, 0.8);
    float d_sh = sd_round_box(p_sh, half_sz - vec2(kOuterInset), kOuterRadius + 0.3);
    float shadow_a = exp(-max(d_sh, 0.0) * 1.15) * (0.24 + 0.04 * uShout);
    vec3 shadow_rgb = vec3(0.01, 0.025, 0.035);

    // ---- 2. Brushed metallic silver bevel frame ----------------------------
    float frame_mask = 1.0 - smoothstep(-aa, aa, d_out);
    float inner_mask = 1.0 - smoothstep(-aa, aa, d_in);

    // Directional bevel shading matching the original GBA frame's top-left
    // bright white highlight, satin silver core, and bottom-right dark bevel.
    vec2 edge_norm = p / max(half_sz - vec2(kOuterInset), vec2(1.0));
    float diag_bias = clamp((edge_norm.x + edge_norm.y) * 0.5, -1.0, 1.0);
    // Distinguish outer slope (near d_out == 0) vs inner lip (near d_in == 0).
    float bezel_t = clamp((-d_out) / max(kInnerEdge - kOuterInset, 0.5), 0.0, 1.0);
    float top_left = smoothstep(0.35, -0.55, diag_bias);

    // Satin brushed-aluminum vertical sheen + delicate micro-grain.
    float vert_sheen = clamp(1.0 - vLocal.y / max(uSize.y, 1.0), 0.0, 1.0);
    float micro = sin(vLocal.y * 12.0) * 0.012;
    vec3 silver_hi = vec3(0.95, 0.97, 0.99);
    vec3 silver_mid = mix(vec3(0.62, 0.67, 0.71), vec3(0.84, 0.88, 0.91), vert_sheen) + micro;
    vec3 silver_lo = vec3(0.35, 0.40, 0.45);

    // Outer bevel catches top-left light; inner bevel catches opposite edge.
    float outer_slope = 1.0 - smoothstep(0.18, 0.42, bezel_t);
    float inner_slope = smoothstep(0.60, 0.84, bezel_t);
    vec3 frame_rgb = silver_mid;
    frame_rgb = mix(frame_rgb, mix(silver_lo, silver_hi, top_left), outer_slope * 0.85);
    frame_rgb = mix(frame_rgb, mix(silver_hi, silver_lo, top_left), inner_slope * 0.55);

    // Crisp outer dark gunmetal hairline so the frame pops over bright skies,
    // plus crisp recessed inner bezel rim around the screen glass.
    float outer_rim = 1.0 - smoothstep(0.22, 0.48, -d_out);
    float inner_rim = 1.0 - smoothstep(0.18, 0.44, d_in);
    vec3 rim_col = (uMode == 0) ? uFill * 0.26 : vec3(0.09, 0.12, 0.16);
    frame_rgb = mix(frame_rgb, vec3(0.11, 0.14, 0.17), outer_rim * 0.88);
    frame_rgb = mix(frame_rgb, rim_col, inner_rim * 0.90);

    // Subtle crisp metallic highlight lift when shouting in ALL CAPS.
    frame_rgb += vec3(0.04, 0.05, 0.04) * uShout * outer_slope;

    // ---- 3. Interior content -----------------------------------------------
    vec2 uv = clamp(vLocal / uSize, vec2(0.0), vec2(1.0));
    vec3 inner_rgb = vec3(0.0);
    float inner_a = 1.0;

    if (uMode == 0) {
        // Rich, cohesive glass in the box's own GBA fill hue, modernized from
        // harsh 50% pure-black stripes (emerald [32,139,90] lands on the
        // original dark-emerald look; a blue box stays blue).
        float vy = clamp((vLocal.y - kInnerEdge) / max(uSize.y - 2.0 * kInnerEdge, 1.0), 0.0, 1.0);
        vec3 col_top = uFill * 0.67;
        vec3 col_mid = uFill * 0.52;
        vec3 col_bot = uFill * 0.37;
        vec3 glass = (vy < 0.45)
            ? mix(col_top, col_mid, vy / 0.45)
            : mix(col_mid, col_bot, (vy - 0.45) / 0.55);

        // Delicate modern scanlines at the original GBA row cadence (~13% contrast
        // instead of 100% pure black, preserving the exact retro-tech identity).
        float scan = 0.5 + 0.5 * cos((vLocal.y - 0.5) * 3.14159265);
        glass *= mix(0.87, 1.05, scan);

        // Smooth native-resolution DBZ 'Z' watermark reconstructed from the GBA
        // art, shaded by the GBA's own watermark-to-fill ratio.
        float z_raw = texture(uWatermarkTex, uv).r;
        float z_fill = smoothstep(0.32, 0.68, z_raw);
        vec3 z_ratio = clamp(uWatermark / max(uFill, vec3(0.02)), 0.0, 1.0);
        glass = mix(glass, glass * z_ratio * 0.85, z_fill);

        // Soft top glass sheen + recessed inner bezel shadow for CRT depth.
        float sheen = pow(clamp(1.0 - vy * 2.4, 0.0, 1.0), 2.0) * 0.065;
        vec3 fill_hue = uFill / max(max(uFill.r, max(uFill.g, uFill.b)), 0.02);
        glass += mix(fill_hue * 0.95, vec3(1.0), 0.25) * sheen;
        float inset_vig = smoothstep(0.0, 4.2, -d_in);
        glass *= mix(0.76, 1.0, inset_vig);

        // Mostly opaque translucent glass (~90% center, ~95% edges).
        float bg_a = clamp(uOpacity + (1.0 - inset_vig) * 0.05, 0.0, 0.98);

        // Soft high-resolution drop shadow behind crisp pixel text.
        vec2 sh_uv = uv - vec2(0.45, 0.55) / uSize;
        vec2 tap = vec2(0.28, 0.28) / uSize;
        float txt_sh = 0.0;
        txt_sh += texture(uContentTex, sh_uv).a * 0.40;
        txt_sh += texture(uContentTex, sh_uv + vec2(tap.x, 0.0)).a * 0.15;
        txt_sh += texture(uContentTex, sh_uv - vec2(tap.x, 0.0)).a * 0.15;
        txt_sh += texture(uContentTex, sh_uv + vec2(0.0, tap.y)).a * 0.15;
        txt_sh += texture(uContentTex, sh_uv - vec2(0.0, tap.y)).a * 0.15;

        vec4 txt = texture(uContentTex, uv);
        vec3 sh_col = uFill * 0.09;
        float sh_blend = txt_sh * 0.78;
        inner_rgb = mix(glass, sh_col, sh_blend);
        inner_a = clamp(bg_a + sh_blend * (1.0 - bg_a), 0.0, 1.0);

        // Composite crisp dialogue text on top at full opacity.
        inner_rgb = mix(inner_rgb, txt.rgb, txt.a);
        inner_a = mix(inner_a, 1.0, txt.a);
    } else {
        // Portrait panel: keep the exact crisp 58x58 character pixel art intact,
        // framed with a subtle recessed inner shadow and faint glass sheen.
        vec4 port = texture(uContentTex, uv);
        float inset_vig = smoothstep(0.0, 2.4, -d_in);
        float vy = clamp((vLocal.y - kInnerEdge) / max(uSize.y - 2.0 * kInnerEdge, 1.0), 0.0, 1.0);
        float sheen = pow(clamp(1.0 - vy * 3.0, 0.0, 1.0), 2.2) * 0.04;
        inner_rgb = port.rgb * mix(0.80, 1.0, inset_vig) + vec3(0.70, 0.92, 1.0) * sheen;
        inner_a = port.a;
    }

    // ---- 4. Composite interior -> metallic frame -> light drop shadow ------
    vec3 panel_rgb = mix(frame_rgb, inner_rgb, inner_mask);
    float panel_a = mix(1.0, inner_a, inner_mask);

    // Blend outer drop shadow smoothly behind the anti-aliased frame edge.
    float out_a = frame_mask * panel_a + (1.0 - frame_mask) * shadow_a;
    if (out_a < 0.003) discard;
    vec3 out_rgb = (frame_mask * panel_a * panel_rgb + (1.0 - frame_mask) * shadow_a * shadow_rgb) / out_a;

    out_rgb = clamp(out_rgb * uPalScale + uPalBias, 0.0, 1.0);
    fragColor = vec4(out_rgb, out_a * uAlpha);
}
