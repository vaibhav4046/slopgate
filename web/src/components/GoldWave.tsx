"use client";

import { useEffect, useRef, useState } from "react";

/**
 * The site's background: slow bands of molten gold flowing over black, drawn by one small WebGL shader.
 * The cursor (or a finger) warms and bends the light near it, a click sends out a soft ring, and the
 * light dims as you scroll so long pages stay readable. With reduced motion it draws one still frame and swaps
 * the canvas for that frame as an image: a WebGL canvas that is drawn once can composite blank (white) in some
 * browsers, which put light text on white for exactly the visitors who asked for less motion.
 * If WebGL is missing the canvas stays empty and the body's CSS gradient shows instead.
 */

const VERT = `attribute vec2 a;void main(){gl_Position=vec4(a,0.,1.);}`;

const FRAG = `precision mediump float;
uniform vec2 res;uniform float time;uniform vec2 mouse;uniform float heat;uniform vec3 ripple;uniform float glow;
float hash(vec2 p){return fract(sin(dot(p,vec2(127.1,311.7)))*43758.5453);}
float noise(vec2 p){vec2 i=floor(p),f=fract(p);vec2 u=f*f*(3.-2.*f);
 return mix(mix(hash(i),hash(i+vec2(1,0)),u.x),mix(hash(i+vec2(0,1)),hash(i+vec2(1,1)),u.x),u.y);}
float fbm(vec2 p){float v=0.,a=.5;for(int i=0;i<4;i++){v+=a*noise(p);p=p*2.03+vec2(1.7,9.2);a*=.5;}return v;}
float band(float w,float at,float k){float d=(w-at)*k;return exp(-d*d);}
void main(){
 float asp=res.x/res.y;
 vec2 uv=gl_FragCoord.xy/res;
 vec2 p=(uv-.5)*vec2(asp,1.);
 float t=time*.06;
 vec2 m=(mouse-.5)*vec2(asp,1.);
 float md=length(p-m);
 float pull=exp(-md*md*7.)*heat;
 float warp=fbm(p*1.3+vec2(t,-t*.7));
 float w=p.y+.18*sin(p.x*1.7+t*3.+warp*3.2)+.22*(warp-.5)-.10*pull;
 float g=band(w,-.47,4.2)*.95+band(w,.58,4.6)*.6;
 g*=.55+.8*fbm(p*2.2+vec2(-t*1.3,t));
 g+=.05*fbm(p*3.+t*2.);
 g+=.38*pull;
 float age=time-ripple.z;
 if(age>0.&&age<3.){float rd=length(p-(ripple.xy-.5)*vec2(asp,1.));
  g+=.55*exp(-pow((rd-age*.55)*11.,2.))*exp(-age*1.4);}
 vec2 c=vec2(p.x/.62,(p.y-.04)/.40);
 g*=1.-.78*exp(-dot(c,c)*1.6);
 g*=glow;
 vec3 col=vec3(.027);
 col=mix(col,vec3(.20,.11,.0),smoothstep(.04,.5,g));
 col=mix(col,vec3(.66,.45,.06),smoothstep(.42,.95,g));
 col=mix(col,vec3(1.,.80,.05),smoothstep(.9,1.3,g));
 col=mix(col,vec3(1.,.94,.70),smoothstep(1.3,1.8,g));
 col+=(hash(gl_FragCoord.xy+fract(time))-.5)/255.*2.;
 gl_FragColor=vec4(col,1.);
}`;

const RENDER_SCALE = 0.5; // the picture is soft light, so half resolution looks the same and costs a quarter
const EASE = 0.06; // how quickly the light follows the cursor, per frame

function compile(gl: WebGLRenderingContext, type: number, src: string): WebGLShader | null {
  const s = gl.createShader(type);
  if (!s) return null;
  gl.shaderSource(s, src);
  gl.compileShader(s);
  return gl.getShaderParameter(s, gl.COMPILE_STATUS) ? s : null;
}

export default function GoldWave() {
  const ref = useRef<HTMLCanvasElement>(null);
  const [stillUrl, setStillUrl] = useState<string | null>(null);

  useEffect(() => {
    const canvas = ref.current;
    const still = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    // A still frame is drawn once, so the buffer must survive compositing or the canvas shows blank (white) over the page.
    const gl = canvas?.getContext("webgl", { antialias: false, alpha: false, powerPreference: "low-power", preserveDrawingBuffer: still });
    if (!canvas || !gl) return;
    const vs = compile(gl, gl.VERTEX_SHADER, VERT);
    const fs = compile(gl, gl.FRAGMENT_SHADER, FRAG);
    const prog = gl.createProgram();
    if (!vs || !fs || !prog) return;
    gl.attachShader(prog, vs);
    gl.attachShader(prog, fs);
    gl.linkProgram(prog);
    if (!gl.getProgramParameter(prog, gl.LINK_STATUS)) return;
    gl.useProgram(prog);
    gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
    const loc = gl.getAttribLocation(prog, "a");
    gl.enableVertexAttribArray(loc);
    gl.vertexAttribPointer(loc, 2, gl.FLOAT, false, 0, 0);
    const u = (name: string) => gl.getUniformLocation(prog, name);
    const uRes = u("res"), uTime = u("time"), uMouse = u("mouse"), uHeat = u("heat"), uRipple = u("ripple"), uGlow = u("glow");

    const target = { x: 0.72, y: 0.62, heat: 0 };
    const now = { x: 0.72, y: 0.62, heat: 0, glow: 1 };
    let ripple = [0.5, 0.5, -10];
    const start = performance.now();
    let frame = 0;

    const size = () => {
      const scale = Math.min(window.devicePixelRatio || 1, 2) * RENDER_SCALE;
      canvas.width = Math.max(1, Math.round(window.innerWidth * scale));
      canvas.height = Math.max(1, Math.round(window.innerHeight * scale));
      gl.viewport(0, 0, canvas.width, canvas.height);
    };
    const glowFor = () => 1 - 0.62 * Math.min(1, window.scrollY / Math.max(1, window.innerHeight));
    const draw = (seconds: number) => {
      gl.uniform2f(uRes, canvas.width, canvas.height);
      gl.uniform1f(uTime, seconds);
      gl.uniform2f(uMouse, now.x, now.y);
      gl.uniform1f(uHeat, now.heat);
      gl.uniform3f(uRipple, ripple[0], ripple[1], ripple[2]);
      gl.uniform1f(uGlow, now.glow);
      gl.drawArrays(gl.TRIANGLES, 0, 3);
    };
    const tick = () => {
      now.x += (target.x - now.x) * EASE;
      now.y += (target.y - now.y) * EASE;
      now.heat += (target.heat - now.heat) * EASE;
      now.glow += (glowFor() - now.glow) * 0.1;
      draw((performance.now() - start) / 1000);
      frame = requestAnimationFrame(tick);
    };
    const point = (e: PointerEvent) => {
      target.x = e.clientX / window.innerWidth;
      target.y = 1 - e.clientY / window.innerHeight;
      target.heat = 1;
    };
    const leave = () => { target.heat = 0; };
    const press = (e: PointerEvent) => {
      ripple = [e.clientX / window.innerWidth, 1 - e.clientY / window.innerHeight, (performance.now() - start) / 1000];
    };

    const STILL_AT = 12; // seconds into the flow: the still frame used for reduced motion
    const resize = () => {
      size();
      if (still) draw(STILL_AT);
    };
    now.glow = glowFor();
    resize();
    window.addEventListener("resize", resize);
    if (still) {
      frame = requestAnimationFrame(() => {
        resize(); // draw once layout has settled, then keep the frame as an image
        setStillUrl(canvas.toDataURL("image/jpeg", 0.9));
      });
      return () => {
        cancelAnimationFrame(frame);
        window.removeEventListener("resize", resize);
      };
    }
    window.addEventListener("pointermove", point, { passive: true });
    window.addEventListener("pointerdown", press, { passive: true });
    document.documentElement.addEventListener("pointerleave", leave);
    frame = requestAnimationFrame(tick);
    return () => {
      cancelAnimationFrame(frame);
      window.removeEventListener("resize", resize);
      window.removeEventListener("pointermove", point);
      window.removeEventListener("pointerdown", press);
      document.documentElement.removeEventListener("pointerleave", leave);
    };
  }, []);

  if (stillUrl) {
    return (
      <div
        aria-hidden
        className="pointer-events-none fixed inset-0 -z-10 bg-cover bg-center"
        style={{ backgroundImage: `url(${stillUrl})` }}
      />
    );
  }
  return <canvas ref={ref} aria-hidden className="pointer-events-none fixed inset-0 -z-10 h-full w-full" />;
}
