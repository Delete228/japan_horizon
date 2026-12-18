struct Frame {
    vp: mat4x4<f32>,
    car: mat4x4<f32>,
    screen: vec4<f32>, // resolution, sRGB target, brake
    eye: vec4<f32>,    // xyz and fog density
    rolling: vec4<f32>, // heading cos/sin, steering, wheel angle
    grade: vec4<f32>,   // dy/dx and dy/dz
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
        if layer == 6u || layer == 7u {
            if layer == 7u {
                let axis=vec3(sign(p.x)*0.89,0.31,sign(p.z)*1.26);
                let local=p-axis;
                let spin=frame.rolling.w;
                let y=cos(spin)*local.y+sin(spin)*local.z;
                let z=cos(spin)*local.z-sin(spin)*local.y;
                let a=select(0.,frame.rolling.z,p.z<0.);
                p=axis+vec3(local.x*cos(a)-z*sin(a),y,local.x*sin(a)+z*cos(a));
            }
            let c=frame.rolling.x;
            let s=frame.rolling.y;
            let xz=vec2(c*p.x-s*p.z,s*p.x+c*p.z);
            p=frame.car[3].xyz+vec3(xz.x,p.y+dot(frame.grade.xy,xz),xz.y);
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
