// Ортографическая проекция с буфером глубины. Работает и без WebGL.
export function showMesh(stage, mesh) {
  stage.innerHTML = `<canvas width="640" height="540" aria-label="Вращайте модель пальцем или мышью. Стрелки поворачивают, плюс и минус меняют масштаб." tabindex="0"></canvas>
    <div class="camera">
      <button class="btn btn-ghost" aria-label="Отдалить" data-cmd="-">−</button>
      <button class="btn btn-ghost" data-cmd="reset">Сброс</button>
      <button class="btn btn-ghost" aria-label="Приблизить" data-cmd="+">＋</button>
    </div>`;
  const canvas = stage.querySelector('canvas'), ctx = canvas.getContext('2d');
  let yaw = .64, pitch = .52, zoom = 1, frame = 0, timer;
  const pointers = new Map();
  function draw(fast) {
    if (!canvas.isConnected) return;
    const w = canvas.width, h = canvas.height;
    const img = ctx.createImageData(w,h);
    const depth = new Float32Array(w*h).fill(-Infinity);
    const scale = Math.min(w,h)*.70*zoom;
    const c = Math.cos(yaw), s = Math.sin(yaw), a = Math.cos(pitch), b = Math.sin(pitch);
    const v = new Float32Array(9);
    const step = fast ? 9 * Math.max(1,Math.ceil(mesh.length / 450000)) : 9;
    for (let i=0; i<mesh.length; i+=step) {
      for (let j=0; j<9; j+=3) {
        const x=mesh[i+j], y=mesh[i+j+1], z=mesh[i+j+2], side=s*x-c*y;
        v[j]=w/2 + scale*(c*x+s*y);
        v[j+1]=h*.45 + scale*(b*side-a*z);
        v[j+2]=scale*(a*side+b*z);
      }
      const dx=v[3]-v[0], dy=v[4]-v[1], dz=v[5]-v[2];
      const ex=v[6]-v[0], ey=v[7]-v[1], ez=v[8]-v[2];
      const nz=dx*ey-dy*ex;
      if (Math.abs(nz)<1e-7) continue;
      const nx=dy*ez-dz*ey, ny=dz*ex-dx*ez;
      const light=Math.abs(-.35*nx-.55*ny+.75*nz)/Math.sqrt(nx*nx+ny*ny+nz*nz);
      const left=Math.max(0,Math.ceil(Math.min(v[0],v[3],v[6])));
      const right=Math.min(w-1,Math.floor(Math.max(v[0],v[3],v[6])));
      const top=Math.max(0,Math.ceil(Math.min(v[1],v[4],v[7])));
      const bottom=Math.min(h-1,Math.floor(Math.max(v[1],v[4],v[7])));
      for (let y=top; y<=bottom; y++) {
        for (let x=left; x<=right; x++) {
          const u=((x-v[0])*ey-(y-v[1])*ex)/nz;
          const t=((y-v[1])*dx-(x-v[0])*dy)/nz;
          if (u<0 || t<0 || u+t>1) continue;
          const z=v[2]+u*dz+t*ez, idx=y*w+x;
          if (z <= depth[idx]) continue;
          depth[idx]=z;
          img.data[4*idx]=31+109*light;
          img.data[4*idx+1]=61+158*light;
          img.data[4*idx+2]=105+140*light;
          img.data[4*idx+3]=255;
        }
      }
    }
    ctx.putImageData(img,0,0);
  }
  function update() {
    zoom=Math.max(.35,Math.min(zoom,4));
    if (!frame) frame=requestAnimationFrame(() => {frame=0; draw(true);});
    clearTimeout(timer);
    timer=setTimeout(()=>draw(false),140);
  }
  function command(key) {
    if (key==='reset') { yaw=.64; pitch=.52; zoom=1; }
    else if (key==='+') zoom*=1.22;
    else if (key==='-') zoom/=1.22;
    else if (key==='ArrowLeft') yaw-=.2;
    else if (key==='ArrowRight') yaw+=.2;
    else if (key==='ArrowDown') pitch-=.2;
    else if (key==='ArrowUp') pitch+=.2;
    else return false;
    update();
    return true;
  }
  stage.querySelector('.camera').onclick=e=>command(e.target.dataset.cmd);
  canvas.onkeydown=e=>{ if (command(e.key)) e.preventDefault(); };
  canvas.onpointerdown=e=>{
    canvas.setPointerCapture(e.pointerId);
    pointers.set(e.pointerId,e);
  };
  canvas.onlostpointercapture=e=>pointers.delete(e.pointerId);
  canvas.onpointermove=e=>{
    const prev=pointers.get(e.pointerId);
    if (!prev) return;
    if (pointers.size===1) {
      yaw+=(e.clientX-prev.clientX)*.013;
      pitch-=(e.clientY-prev.clientY)*.013;
    } else {
      const other=[...pointers.values()].find(p=>p.pointerId!==e.pointerId);
      const distance=p=>Math.hypot(p.clientX-other.clientX,p.clientY-other.clientY);
      zoom*=distance(e)/Math.max(1,distance(prev));
    }
    pointers.set(e.pointerId,e);
    update();
  };
  canvas.onwheel=e=>{e.preventDefault(); command(e.deltaY<0?'+':'-');};
  draw(false);
}
