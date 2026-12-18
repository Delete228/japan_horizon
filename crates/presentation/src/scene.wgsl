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

struct Out {
    @builtin(position) pos: vec4<f32>,
    @location(0) color: vec3<f32>,
}

@vertex
fn vs(@location(0) point: vec3<f32>, @location(1) rgb: vec3<f32>,
      @location(2) layer: u32) -> Out {
    var o: Out;
    var p=point;
    var color=rgb;
    if layer == 0u {
        o.pos=vec4(p.xy,0.999999,1.0);
    } else if layer == 5u {
        o.pos=vec4(p.xy/frame.screen.xy*vec2(2.0,-2.0)+vec2(-1.0,1.0),0.0,1.0);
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
            let fog=smoothstep(18.,335.,distance(frame.eye.xyz,p))*frame.eye.w;
            color=mix(rgb,vec3(1.,0.78,0.67),fog);
        }
        if layer == 4u { p += frame.eye.xyz; }
        o.pos=frame.vp*vec4(p,1.0);
    }
    o.color = select(color,pow(color,vec3(2.2)),frame.screen.z>0.5);
    return o;
}

@fragment fn fs(o:Out)->@location(0) vec4<f32> {
    return vec4(o.color,1.0);
}
