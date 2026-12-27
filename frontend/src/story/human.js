// The woman: a jointed figure. Pose is worked out from where her hands and eyes should be.
import * as THREE from "three";
const V=(x,y,z)=>new THREE.Vector3(x,y,z),Q=()=>new THREE.Quaternion();
export async function load(D){const b=Uint8Array.from(atob(D.b),c=>c.charCodeAt(0));const r=new Response(new Blob([b]).stream().pipeThrough(new DecompressionStream("gzip")));return r.arrayBuffer()}
export function build(D,buf,{std,tex,add}){
  const root=new THREE.Group(),B={},bones=[];for(const n of D.N){const b=new THREE.Bone();b.name=n;B[n]=b;bones.push(b);const p=D.P[n],a=D.J[n],o=p?D.J[p]:[0,0,0];b.position.set(a[0]-o[0],a[1]-o[1],a[2]-o[2]);(p?B[p]:root).add(b)}
  root.updateMatrixWorld(true);const sk=new THREE.Skeleton(bones);
  const spk=(g,w,h,n,c,a,b)=>{for(let i=0;i<n;i++){g.globalAlpha=Math.random()*.3;g.fillStyle=c[i%c.length];g.fillRect(Math.random()*w,Math.random()*h,a+Math.random()*b,a+Math.random()*b)}g.globalAlpha=1};
  // sari cloth: gold border at the edge, small gold dots inside
  const cloth=(dia)=>{const t=tex(1024,512,(g,w,h)=>{g.fillStyle="#0c5c5a";g.fillRect(0,0,w,h);for(let y=0;y<h;y+=2){g.fillStyle=y%4?"rgba(255,255,255,.035)":"rgba(0,20,20,.10)";g.fillRect(0,y,w,1)}
    const G="#d9a441",m=w/.3/100;g.fillStyle="#8d1746";g.fillRect(0,0,6.2*m,h);g.fillStyle=G;g.fillRect(0,0,.7*m,h);g.fillRect(5.6*m,0,.6*m,h);g.fillRect(6.9*m,0,.28*m,h);if(dia)for(let y=0;y<h;y+=32){g.beginPath();g.moveTo(1.3*m,y+16);g.lineTo(3.1*m,y+2);g.lineTo(4.9*m,y+16);g.lineTo(3.1*m,y+30);g.fill()}
    for(let i=0;i<5;i++)for(let j=0;j<5;j++){g.beginPath();g.ellipse((10+i*5.2)*m,(j+(i%2?.5:0))*h/5+20,9,6,0,0,7);g.fill()}},[1,1]);t.wrapS=THREE.ClampToEdgeWrapping;return t},sari=cloth(1);
  const weave=tex(256,256,(g,w,h)=>{g.fillStyle="#888";g.fillRect(0,0,w,h);for(let i=0;i<256;i+=4){g.fillStyle="#9c9c9c";g.fillRect(i,0,2,h);g.fillStyle="rgba(90,90,90,.5)";g.fillRect(0,i,w,2)}},[8,8]);
  // face: brows, eyes, lips, bindi, drawn flat and laid on from the front. 1 unit = 0.26 m wide
  const face=tex(1024,1024,(g,w,h)=>{const X=x=>(x+.13)/.26*w,Y=y=>(1.63-y)/.3*h,s=w/.26,sy=h/.3;g.fillStyle="#bd8560";g.fillRect(0,0,w,h);spk(g,w,h,5000,["#a87250","#cb9570"],2,6);
    const soft=(x,y,rx,ry,c)=>{g.save();g.translate(X(x),Y(y));g.scale(rx*s,ry*sy);const q=g.createRadialGradient(0,0,0,0,0,1);q.addColorStop(0,c);q.addColorStop(1,c.slice(0,7)+"00");g.fillStyle=q;g.beginPath();g.arc(0,0,1,0,7);g.fill();g.restore()};
    for(const k of[1,-1]){soft(k*.04,1.476,.03,.024,"#c0644a55");soft(k*.031,1.508,.026,.016,"#7d4d3677");
      g.fillStyle="#1d110d";g.globalAlpha=.88;g.beginPath();g.moveTo(X(k*.0135),Y(1.5285));g.quadraticCurveTo(X(k*.031),Y(1.5405),X(k*.0495),Y(1.5285));g.quadraticCurveTo(X(k*.031),Y(1.5355),X(k*.0140),Y(1.5325));g.fill();g.globalAlpha=1;g.lineCap="round";
      // eye opening
      g.fillStyle="#efe6dc";g.beginPath();g.moveTo(X(k*.0175),Y(1.5052));g.quadraticCurveTo(X(k*.03),Y(1.5155),X(k*.0445),Y(1.5075));g.quadraticCurveTo(X(k*.031),Y(1.4995),X(k*.0175),Y(1.5052));g.fill();g.save();g.clip();g.fillStyle="#2a150d";g.beginPath();g.ellipse(X(k*.0305),Y(1.5072),.0058*s,.0058*sy,0,0,7);g.fill();g.fillStyle="#050303";g.beginPath();g.ellipse(X(k*.0305),Y(1.5072),.0027*s,.0027*sy,0,0,7);g.fill();g.fillStyle="#fff";g.beginPath();g.ellipse(X(k*.0305+.002),Y(1.5092),.0011*s,.0011*sy,0,0,7);g.fill();g.restore();
      g.strokeStyle="#120a08";g.lineWidth=7;g.beginPath();g.moveTo(X(k*.0165),Y(1.505));g.quadraticCurveTo(X(k*.03),Y(1.516),X(k*.047),Y(1.5082));g.stroke();g.lineWidth=3.5;g.beginPath();g.moveTo(X(k*.0175),Y(1.505));g.quadraticCurveTo(X(k*.031),Y(1.4993),X(k*.0455),Y(1.5075));g.stroke();soft(k*.006,1.4765,.0035,.0025,"#4a2318cc")}
    g.fillStyle="#9c4238";g.beginPath();g.moveTo(X(-.0235),Y(1.4522));g.quadraticCurveTo(X(-.009),Y(1.4602),X(0),Y(1.4572));g.quadraticCurveTo(X(.009),Y(1.4602),X(.0235),Y(1.4522));g.quadraticCurveTo(X(0),Y(1.4355),X(-.0235),Y(1.4522));g.fill();g.strokeStyle="#4b1814";g.lineWidth=3;g.beginPath();g.moveTo(X(-.0225),Y(1.4505));g.quadraticCurveTo(X(0),Y(1.4492),X(.0225),Y(1.4505));g.stroke();
    g.fillStyle="#a3142a";g.beginPath();g.ellipse(X(0),Y(1.5405),.0042*s,.0042*sy,0,0,7);g.fill()});
  const S=0xbd8560,MT={face:std({map:face,roughness:.52}),skin:std({color:S,roughness:.56}),blouse:std({color:0x8d1746,roughness:.62,bumpMap:weave,bumpScale:.4}),hair:std({color:0x17100e,roughness:.38}),veil:std({map:cloth(0),roughness:.5,metalness:.06,side:2}),cloth:std({map:sari,roughness:.5,metalness:.06,side:2})};
  const mat={face:"face",arms:"skin",arms2:"skin",feet:"skin",blouse:"blouse",hair:"hair",pallu:"veil",skirt:"cloth"};
  for(const m of D.meta){const g=new THREE.BufferGeometry(),[p,n,a,ji,jw,t,u]=m.o,v=m.v,und=(a,k)=>{for(let i=k;i<a.length;i++)a[i]+=a[i-k];return a},P=und(new Int16Array(buf,p,v*3),3),f=new Float32Array(v*3);for(let i=0;i<v*3;i++)f[i]=P[i]/1e4;const nn=und(new Int8Array(buf,n,v*3),3);for(let i=0;i<nn.length;i++)nn[i]*=2;g.setAttribute("position",new THREE.BufferAttribute(f,3));g.setAttribute("normal",new THREE.BufferAttribute(nn,3,true));
    const o=new Uint8Array(buf,a,v),c=new Float32Array(v*3),skin=/face|arms|feet/.test(m.n);for(let i=0;i<v;i++){const k=o[i]/63;c[i*3]=skin?.38+.62*k:.16+.84*k;c[i*3+1]=skin?.22+.78*k:.16+.84*k;c[i*3+2]=skin?.16+.84*k:.18+.82*k}g.setAttribute("color",new THREE.BufferAttribute(c,3));
    g.setAttribute("skinIndex",new THREE.BufferAttribute(new Uint8Array(buf,ji,v*4),4));g.setAttribute("skinWeight",new THREE.BufferAttribute(new Uint8Array(buf,jw,v*4),4,true));g.setIndex(new THREE.BufferAttribute(und(new Uint16Array(buf,t,m.t*3),3),1));
    const uv=new Float32Array(v*2);if(m.uv){const q=und(new Int16Array(buf,u,v*2),2);for(let i=0;i<v*2;i++)uv[i]=q[i]/1000}else for(let i=0;i<v;i++){uv[i*2]=(f[i*3]+.13)/.26;uv[i*2+1]=(f[i*3+1]-1.33)/.3}g.setAttribute("uv",new THREE.BufferAttribute(uv,2));
    const M=MT[mat[m.n]];M.vertexColors=true;const s=new THREE.SkinnedMesh(g,M);s.frustumCulled=false;s.castShadow=s.receiveShadow=true;root.add(s);s.bind(sk,new THREE.Matrix4())}
  // ornaments
  const gold=std({color:0xe0a93e,metalness:.95,roughness:.25}),glass=std({color:0x1f8a4c,roughness:.12,metalness:.1});
  for(const k of["L","R"]){const [w,a]=D.H[k],b=B["wr"+k],q=new THREE.Quaternion().setFromUnitVectors(V(0,0,1),V(...a));for(let i=0;i<7;i++){const o=new THREE.Mesh(new THREE.TorusGeometry(.0262-.0002*i,i===0||i===6?.0026:.0019,8,36),i===0||i===6?gold:glass);o.quaternion.copy(q);o.position.set(...a).multiplyScalar(-.012-.0062*i);o.castShadow=true;b.add(o)}}
  {const h=D.J.head,at=(o,x,y,z)=>{o.position.set(x-h[0],y-h[1],z-h[2]);B.head.add(o)};for(const k of[1,-1]){at(new THREE.Mesh(new THREE.SphereGeometry(.0052,14,10),gold),k*.0805,1.474,-.004);const j=new THREE.Mesh(new THREE.ConeGeometry(.0075,.016,14),gold);at(j,k*.0805,1.459,-.004)}at(new THREE.Mesh(new THREE.SphereGeometry(.0021,10,8),gold),.0165,1.4815,.0935);
   const c=D.J.chest,ch=new THREE.Mesh(new THREE.TubeGeometry(new THREE.CatmullRomCurve3([V(-.055,1.355,-.03),V(-.05,1.325,.022),V(-.025,1.292,.052),V(0,1.272,.066),V(.025,1.292,.052),V(.05,1.325,.022),V(.055,1.355,-.03)]),40,.0019,6),gold);ch.position.set(-c[0],-c[1],-c[2]);B.chest.add(ch)}
  // ---- pose helpers. All targets are in her own space: +z ahead, +x her left
  const L1=V(...D.J.elL).distanceTo(V(...D.J.shL)),L2=V(...D.J.wrL).distanceTo(V(...D.J.elL));
  const rest={};for(const k of["L","R"]){const s=V(...D.J["sh"+k]),e=V(...D.J["el"+k]),w=V(...D.J["wr"+k]),[,a,n,b]=D.H[k].map(z=>V(...z));rest[k]={u:e.clone().sub(s).normalize(),f:w.clone().sub(e).normalize(),a,n,b,hand:new THREE.Matrix4().makeBasis(a,b,a.clone().cross(b))}}
  const W=n=>B[n].getWorldPosition(V()),inv=root.matrixWorld.clone(),rq=Q(),pq=Q(),tq=Q();
  const local=(n)=>{const p=V();B[n].getWorldPosition(p);return root.worldToLocal(p)};
  const setWorld=(n,q)=>{B[n].parent.getWorldQuaternion(pq);root.getWorldQuaternion(rq);B[n].quaternion.copy(pq.invert().multiply(rq).multiply(q));B[n].updateMatrixWorld(true)};
  // grip point, finger direction a (along the hand), thumb direction b (along the thing held)
  const GA=.093,GN=.027;
  function reach(k,g,a,b,pole){const r=rest[k];a=a.clone().normalize();b=b.clone().addScaledVector(a,-a.dot(b)).normalize();const m=new THREE.Matrix4().makeBasis(a,b,a.clone().cross(b)),hq=Q().setFromRotationMatrix(m.clone().multiply(r.hand.clone().transpose())),n=r.n.clone().applyQuaternion(hq);
    const w=g.clone().addScaledVector(a,-GA).addScaledVector(n,-GN),s=local("sh"+k),d=w.clone().sub(s);let l=d.length();const mx=(L1+L2)*.995;if(l>mx){d.multiplyScalar(mx/l);l=mx}d.normalize();
    const c=(L1*L1+l*l-L2*L2)/(2*L1*l),h=L1*Math.sqrt(Math.max(0,1-c*c)),p=pole.clone().addScaledVector(d,-d.dot(pole)).normalize(),e=s.clone().addScaledVector(d,L1*c).addScaledVector(p,h),w2=s.clone().addScaledVector(d,l);
    const plane=(x,y)=>{const z=x.clone().cross(y).normalize();return new THREE.Matrix4().makeBasis(x,z.clone().cross(x),z)};
    // keep the elbow hinge steady: match upper arm and bend plane
    const uD=e.clone().sub(s).normalize(),fD=w2.clone().sub(e).normalize(),R0=plane(r.u,r.f),up=plane(uD,fD).multiply(R0.clone().transpose());setWorld("sh"+k,Q().setFromRotationMatrix(up));
    const F0=plane(r.f,r.u.clone().negate()),fq=Q().setFromRotationMatrix(plane(fD,uD.clone().negate()).multiply(F0.transpose()));
    // share the wrist turn with the lower arm
    const df=fq.clone().invert().multiply(hq),ax=r.f,tw=new THREE.Quaternion();const pr=df.x*ax.x+df.y*ax.y+df.z*ax.z;tw.set(ax.x*pr,ax.y*pr,ax.z*pr,df.w).normalize();if(tw.w<0)tw.set(-tw.x,-tw.y,-tw.z,-tw.w);fq.multiply(Q().slerp(tw,.5));
    setWorld("el"+k,fq);setWorld("wr"+k,hq)}
  const E=(n,x,y,z)=>B[n].quaternion.setFromEuler(new THREE.Euler(x,y,z));
  return{root,B,reach,E,V,local,upd:()=>root.updateMatrixWorld(true),mats:MT};
}
