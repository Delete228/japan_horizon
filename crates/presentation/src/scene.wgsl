struct Frame {
    vp: mat4x4<f32>,
    car: mat4x4<f32>,
    screen: vec4<f32>, // resolution, sRGB target, brake
    eye: vec4<f32>,    // xyz and fog density
    deck: mat4x4<f32>,
    // Same four contiguous transforms as Frame.wheels. Use constant offsets
    // because dynamically indexed wheel transforms disappeared on Thor.
    front_left: mat4x4<f32>,
    front_right: mat4x4<f32>,
    rear_left: mat4x4<f32>,
    rear_right: mat4x4<f32>,
}
@group(0) @binding(0) var<uniform> frame: Frame;
@group(0) @binding(1) var albedo: texture_2d_array<f32>;
@group(0) @binding(2) var tiled: sampler;
@group(0) @binding(3) var decal: sampler;

struct Out {
    @builtin(position) pos: vec4<f32>,
    @location(0) color: vec3<f32>,
    @location(1) uv: vec2<f32>,
    @location(2) @interpolate(flat) material: u32,
    @location(3) fog: f32,
}

fn linear_color(c: vec3<f32>) -> vec3<f32> {
    return select(pow((c+0.055)/1.055,vec3(2.4)), c/12.92, c<=vec3(0.04045));
}

fn display_color(c: vec3<f32>) -> vec3<f32> {
    return select(1.055*pow(c,vec3(1./2.4))-0.055, c*12.92, c<=vec3(0.0031308));
}

@vertex
fn vs(@location(0) point: vec3<f32>, @location(1) rgb: vec3<f32>,
      @location(2) layer: u32, @location(3) uv: vec2<f32>,
      @location(4) material: u32) -> Out {
    var o: Out;
    o.uv = uv;
    o.material = material;
    o.fog = 0.;
    var p=point;
    var color=rgb;
    // Reversed Z puts the sky at the far plane and the HUD at the near plane.
    if layer == 0u {
        o.pos=vec4(p.xy,0.0,1.0);
    } else if layer == 5u {
        o.pos=vec4(p.xy/frame.screen.xy*vec2(2.0,-2.0)+vec2(-1.0,1.0),1.0,1.0);
    } else {
        if layer == 2u || layer == 3u {
            p=(frame.car*vec4(p,1.0)).xyz;
            if layer == 3u { color=mix(rgb,vec3(1.0,0.92,0.58),frame.screen.w); }
        }
        // Tires and contact shadow follow the deck independently of chassis roll.
        switch layer {
            case 6u: { p = (frame.deck * vec4(p, 1.)).xyz; }
            case 7u: { p = (frame.front_left * vec4(p, 1.)).xyz; }
            case 8u: { p = (frame.front_right * vec4(p, 1.)).xyz; }
            case 9u: { p = (frame.rear_left * vec4(p, 1.)).xyz; }
            case 10u: { p = (frame.rear_right * vec4(p, 1.)).xyz; }
            default: {}
        }
        if layer == 1u {
            let d = distance(frame.eye.xyz,p);
            o.fog=(0.21*smoothstep(90.,870.,d)+0.46*smoothstep(780.,9000.,d))*frame.eye.w;
        }
        if layer == 4u {
            // Let the distant horizon dip with the climb.
            p.y -= max(0.,frame.eye.y)*length(p.xz)/9800.;
            p += frame.eye.xyz;
        }
        o.pos=frame.vp*vec4(p,1.0);
        // The panorama moves with the eye. Keep its internal depth order
        // behind the distant streets, even on the longest avenue.
        if layer == 4u { o.pos.z *= 0.00001; }
    }
    o.color = linear_color(color);
    return o;
}

@fragment fn fs(o:Out)->@location(0) vec4<f32> {
    // All fragments compute derivatives before diverging on their material.
    let dx = dpdx(o.uv);
    let dy = dpdy(o.uv);
    let index = i32(o.material & 0x7fffffffu);
    var c = o.color;
    if index != 0 {
        if (o.material & 0x80000000u) != 0u {
            c *= textureSampleGrad(albedo,decal,o.uv,index,dx,dy).rgb;
        } else {
            c *= textureSampleGrad(albedo,tiled,o.uv,index,dx,dy).rgb;
        }
    }
    // The array sampler decodes sRGB. Apply tint and atmospheric haze in linear light.
    c = mix(c,linear_color(vec3(0.82,0.84,0.9)),o.fog);
    if frame.screen.z < 0.5 {
        c = display_color(c);
    }
    return vec4(c,1.0);
}

// Opacity is carried along each contact in uv.y. Feather the shoulders
// across the tire and leave two shallow grooves in the rubber.
@fragment fn fs_skid(o: Out) -> @location(0) vec4<f32> {
    let x = abs(o.uv.x);
    let tread = 0.72 + 0.28 * smoothstep(0., 0.12, abs(x - 0.42));
    let coverage = (1. - smoothstep(0.64, 1., x)) * tread * o.uv.y;
    // Blending directly into a display-encoded target darkens the road more.
    if frame.screen.z < 0.5 {
        return vec4(display_color(o.color), 0.43 * coverage);
    }
    return vec4(o.color, 0.63 * coverage);
}
