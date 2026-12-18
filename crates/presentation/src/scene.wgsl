struct Frame {
    vp: mat4x4<f32>,
    car: vec4<f32>, // x, wheel input, travel, brake
    screen: vec4<f32>, // width, height, needs manual transfer, reserved
}
@group(0) @binding(0) var<uniform> frame: Frame;

struct Out {
    @builtin(position) pos: vec4<f32>,
    @location(0) color: vec3<f32>,
    @location(1) fog: f32,
}

@vertex
fn vs(@location(0) point: vec3<f32>, @location(1) rgb: vec3<f32>,
      @location(2) layer: u32, @builtin(instance_index) instance: u32) -> Out {
    var o: Out;
    var p=point;
    o.color=rgb;
    o.fog=0.0;
    if layer == 0u {
        o.pos=vec4(p.xy,0.999999,1.0);
    } else if layer == 5u {
        o.pos=vec4(p.xy/frame.screen.xy*vec2(2.0,-2.0)+vec2(-1.0,1.0),0.0,1.0);
    } else {
        if layer == 1u {
            p.z+=frame.car.z-f32(instance)*frame.screen.w;
            o.fog=smoothstep(12.0,108.0,-p.z)*0.92;
        }
        if layer == 2u || layer == 3u {
            let a=-frame.car.y*0.13;
            p=vec3(p.x*cos(a)+p.z*sin(a)+frame.car.x,p.y,p.z*cos(a)-p.x*sin(a));
            if layer == 3u { o.color=mix(rgb,vec3(1.0,0.92,0.58),frame.car.w); }
        }
        o.pos=frame.vp*vec4(p,1.0);
    }
    return o;
}

@fragment fn fs(o:Out)->@location(0) vec4<f32> {
    let color=mix(o.color,vec3(1.0,0.766,0.617),o.fog);
    return vec4(select(pow(color,vec3(2.2)),color,frame.screen.z>0.5),1.0);
}
