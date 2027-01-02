import{a as e,t}from"./render-clock-hr2r-VOX.js";import{Bn as n,Lr as r,Mr as i,Ut as a,Xt as o,dr as s,in as c,ot as l,tn as u,ur as d}from"./index-BiHqpV8T.js";var f=1;function p(e,t,n){let r=t-e;if(r>Math.min(f,n/2))return null;let i=Math.abs(r)<n*.01?e:t;return Math.max(i+n,e)}var m=.25;function h(e){return Number.isFinite(e)?Math.min(Math.max(e,m),2):1}function g(e,t){return Math.min(e,2)*h(t)}var _=`
void main() {
  gl_Position = vec4(position.xy, 0.0, 1.0);
}
`,v=`
uniform sampler2D _SourceTex;
uniform vec2 _Size;

const vec3 lumaWeights = vec3(0.2126, 0.7152, 0.0722);

vec3 pixel(int x, int y) {
  return texelFetch(_SourceTex, ivec2(x, int(_Size.y) - 1 - y), 0).rgb;
}

float luma(int x, int y) {
  return (16.0 + 219.0 * dot(pixel(x, y), lumaWeights)) / 255.0;
}

float chroma(int offset, int planeSize) {
  int width = int(_Size.x) / 2;
  bool red = offset >= planeSize;
  int index = red ? offset - planeSize : offset;
  int x = (index % width) * 2;
  int y = (index / width) * 2;
  vec3 color = (pixel(x, y) + pixel(x + 1, y) + pixel(x, y + 1) + pixel(x + 1, y + 1)) * 0.25;
  float brightness = dot(color, lumaWeights);
  float difference = red ? (color.r - brightness) / 1.5748 : (color.b - brightness) / 1.8556;
  return (128.0 + 224.0 * difference) / 255.0;
}

void main() {
  int width = int(_Size.x);
  int height = int(_Size.y);
  int x = int(gl_FragCoord.x) * 4;
  int y = int(gl_FragCoord.y);
  if (y < height) {
    gl_FragColor = vec4(luma(x, y), luma(x + 1, y), luma(x + 2, y), luma(x + 3, y));
    return;
  }
  int offset = (y - height) * width + x;
  int planeSize = width * height / 4;
  gl_FragColor = vec4(
    chroma(offset, planeSize),
    chroma(offset + 1, planeSize),
    chroma(offset + 2, planeSize),
    chroma(offset + 3, planeSize)
  );
}
`,y=class{renderer;source;target;material;mesh;scene=new d;camera=new u(-1,1,1,-1,0,1);buffers=[];data;constructor(e,t,u){this.renderer=e,this.data=new Uint8Array(t*u*1.5),this.source=new l(t,u),this.source.format=n,this.source.internalFormat=`RGB8`,this.target=new r(t/4,u*1.5,{depthBuffer:!1,minFilter:o,magFilter:o}),this.material=new s({vertexShader:_,fragmentShader:v,uniforms:{_SourceTex:{value:this.source},_Size:{value:new i(t,u)}},depthTest:!1,depthWrite:!1}),this.mesh=new a(new c(2,2),this.material),this.mesh.frustumCulled=!1,this.scene.add(this.mesh)}read(e){let{renderer:t,target:n}=this,r=t.getContext();if(!(r instanceof WebGL2RenderingContext))throw Error(`WebGL 2 is unavailable`);t.copyFramebufferToTexture(this.source),t.setRenderTarget(n),t.render(this.scene,this.camera);let i=this.buffers.pop()??this.createBuffer(r);r.bindBuffer(r.PIXEL_PACK_BUFFER,i),r.readPixels(0,0,n.width,n.height,r.RGBA,r.UNSIGNED_BYTE,0),r.bindBuffer(r.PIXEL_PACK_BUFFER,null),t.setRenderTarget(null);let a=r.fenceSync(r.SYNC_GPU_COMMANDS_COMPLETE,0);return r.flush(),async()=>{if(a===null)throw Error(`frame readback failed`);for(;r.clientWaitSync(a,0,0)===r.TIMEOUT_EXPIRED;)await e();return r.deleteSync(a),r.bindBuffer(r.PIXEL_PACK_BUFFER,i),r.getBufferSubData(r.PIXEL_PACK_BUFFER,0,this.data),r.bindBuffer(r.PIXEL_PACK_BUFFER,null),this.buffers.push(i),this.data}}createBuffer(e){let t=e.createBuffer();return e.bindBuffer(e.PIXEL_PACK_BUFFER,t),e.bufferData(e.PIXEL_PACK_BUFFER,this.data.byteLength,e.STREAM_READ),t}dispose(){let e=this.renderer.getContext();for(let t of this.buffers)e.deleteBuffer(t);this.source.dispose(),this.target.dispose(),this.material.dispose(),this.mesh.geometry.dispose()}},b=class{renderer=null;canvas=null;view=null;resizeObserver=null;frameHandle=null;width=-1;height=-1;contextLost=!1;capturing=!1;renderScale=1;frameInterval=0;nextFrameAt=0;lastFrameAt=0;measuredAt=0;measuredFrames=0;attach(t){this.canvas=t,t.addEventListener(`webglcontextlost`,this.handleContextLost),t.addEventListener(`webglcontextrestored`,this.handleContextRestored),document.addEventListener(`visibilitychange`,this.handleVisibilityChange),this.renderer=new e({canvas:t,alpha:!1,antialias:!1,depth:!1,premultipliedAlpha:!1,powerPreference:`high-performance`}),this.applyPixelRatio(),this.resizeObserver=new ResizeObserver(()=>{this.resize()}),this.resizeObserver.observe(t.parentElement??t),this.resize(),this.scheduleFrame()}setView(e){this.view=e,this.width>=0&&e.setSize(this.width,this.height)}setRenderScale(e){this.renderScale=e,this.applyPixelRatio(),this.resize()}setFpsCap(e){this.frameInterval=e===0?0:1e3/e,this.nextFrameAt=0}takeFps(){let e=this.lastFrameAt-this.measuredAt,t=e>0?this.measuredFrames*1e3/e:0;return this.measuredAt=this.lastFrameAt,this.measuredFrames=0,t}renderNow(e){return this.renderer===null||this.view===null||this.contextLost?!1:(this.view.render(this.renderer,e),!0)}beginCapture(e,t){return this.renderer===null||this.view===null||this.contextLost?!1:(this.capturing=!0,this.stopLoop(),this.renderer.setPixelRatio(1),this.renderer.setSize(e,t,!1),this.view.setSize(e,t),!0)}captureAt(e){t(e);let n=this.renderNow();return t(null),n}openReadback(e,t){if(this.renderer===null)throw Error(`renderer is unavailable`);return new y(this.renderer,e,t)}endCapture(){this.capturing=!1,this.width=-1,this.height=-1,this.applyPixelRatio(),this.resize(),this.scheduleFrame()}applyPixelRatio(){let e=this.renderer;if(e===null||this.capturing)return;let t=g(devicePixelRatio,this.renderScale);e.getPixelRatio()!==t&&e.setPixelRatio(t)}resize(){if(!this.renderer||!this.canvas||this.capturing)return;let e=this.canvas.parentElement,t=e?.clientWidth??innerWidth,n=e?.clientHeight??innerHeight;(t!==this.width||n!==this.height)&&(this.width=t,this.height=n,this.renderer.setSize(t,n,!1),this.view?.setSize(t,n))}handleContextLost=e=>{e.preventDefault(),this.contextLost=!0,this.stopLoop()};handleContextRestored=()=>{this.contextLost=!1,this.view?.contextRestored(),this.scheduleFrame()};handleVisibilityChange=()=>{document.hidden?this.stopLoop():(this.applyPixelRatio(),this.resize(),this.scheduleFrame())};get paused(){return this.contextLost||this.capturing||document.hidden}scheduleFrame(){this.frameHandle!==null||this.paused||(this.frameHandle=requestAnimationFrame(this.frame))}frame=e=>{if(this.frameHandle=null,!this.paused&&(this.scheduleFrame(),this.renderer!==null&&this.view!==null)){if(this.frameInterval>0){let t=p(e,this.nextFrameAt,this.frameInterval);if(t===null)return;this.nextFrameAt=t}this.lastFrameAt=e,this.measuredFrames++,this.view.render(this.renderer)}};stopLoop(){this.frameHandle!==null&&cancelAnimationFrame(this.frameHandle),this.frameHandle=null}dispose(){this.stopLoop(),this.resizeObserver?.disconnect(),this.canvas?.removeEventListener(`webglcontextlost`,this.handleContextLost),this.canvas?.removeEventListener(`webglcontextrestored`,this.handleContextRestored),document.removeEventListener(`visibilitychange`,this.handleVisibilityChange),this.renderer?.dispose(),this.renderer=null,this.canvas=null,this.view=null,this.width=-1,this.height=-1}};export{b as RendererLifecycle};