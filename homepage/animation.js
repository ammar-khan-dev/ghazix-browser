const cv=document.querySelector('canvas'),c=cv.getContext('2d'),{sin,cos,PI}=Math,T=PI*2
function path(d,f,s,w=1){let p=new Path2D(d);if(f){c.fillStyle=f;c.fill(p)}if(s){c.strokeStyle=s;c.lineWidth=w;c.stroke(p)}}
function dot(x,y,r,f){c.beginPath();c.arc(x,y,r,0,T);c.fillStyle=f;c.fill()}
function glow(x,y,r,col){let g=c.createRadialGradient(x,y,0,x,y,r);g.addColorStop(0,col);g.addColorStop(1,'transparent');dot(x,y,r,g)}
function grad(a,b,d,e,...cols){let g=c.createLinearGradient(a,b,d,e);cols.forEach((v,i)=>g.addColorStop(i/(cols.length-1),v));return g}
function S(v){v=Math.min(1,Math.max(v,0));return v*v*(3-2*v)}
const K='#000000'
// Wings have separate shoulder and wrist rotations. The outer feathers lag each stroke.
function wing(side,spread,phase,amp){
 if(spread<.01)return
 const up=sin(phase)*amp,tip=sin(phase-.73)*amp
 c.save();c.translate(side*12,-56);c.scale(side,1)
 c.rotate((1-spread)**2*1.55-spread*(.43+.54*up))
 c.scale(.16+.84*spread,.3+.7*spread)
 const bend=.43-.24*tip+.25*(1-spread)
 const at=(x,y)=>[66+x*cos(bend)-y*sin(bend),-8+x*sin(bend)+y*cos(bend)]
 let end=at(102,-8)
 path(`M-10 -4 C12 -18 45 -22 67 -17 Q${at(56,-17)} ${end} Q${at(59,18)} ${at(12,29)} Q46 44 -9 20 Z`,K)
 for(let i=0;i<10;i++){
   let a=i/9, [x,y]=at(110+9*sin(a*PI)-82*a**1.7,-10+57*a+4*sin(phase-a)*amp)
   let sx=75-21*a,sy=-11+24*a
   path(`M${sx} ${sy} Q${(x+sx)/2} ${(y+sy)/2-9} ${x} ${y} Q${x-7} ${y+6} ${sx-12} ${sy+16}Z`,K)
 }
 for(let i=0;i<11;i++){
   let a=i/10,rx=70-57*a,ex=rx+10-19*a,ey=44-19*a+7*sin(PI*a)
   path(`M${rx-8} 5 Q${ex-11} ${ey} ${ex} ${ey} Q${ex+7} ${ey-3} ${rx+11} 5Z`,K)
 }
 c.restore()
}
function flock(t){
 c.save()
 for(let j=0;j<3;j++){
  let u=(t/41*(j===1?2:1)+[.18,.68,.42][j])%1
  let px=(j===1?1-u:u)*1.54-.27,py=[.69,.575,.755][j]+.046*sin(T*u+j)
  let scale=Math.min(innerWidth/1450,innerHeight/800)
  c.save();c.translate(px*innerWidth,py*innerHeight);c.scale((j===1?-1:1)*scale,scale)
  c.globalAlpha=.65;glow(0,0,158,'rgba(176,30,19,.44)')
  for(let i=0;i<6+j;i++){
   let f=t*T*(4+i%3)/2.5625+i*3+j,dy=sin(f)*5
   c.save();c.translate(-i*36+7*sin(i*7), (i%2?1:-1)*i*7+12*sin(i*9+j)+4*sin(T*t/4.1+i))
   c.rotate(.12*sin(i+t*T/4.1));let z=(.65+.22*cos(i*5))*(j===1?.82:1)
   c.scale(z,z);c.globalAlpha=.76
   path(`M-8 1L-3 -1 Q-10 ${-5-dy} -14 ${-8-dy*1.8} Q-6 ${-9-dy} 1 -2 Q6 ${-7-dy} 12 ${-5-dy*1.8} Q7 ${-4-dy} 4 -1L9 0L4 1 Q1 4 -4 2L-9 3Z`, '#070406','#c4483a',.8);c.restore()
  } c.restore()
 }c.restore()
}
function bird(t){
 const p=S(t/6),q=S((t-15)/6),land=S((t-5.02)/.98)*(1-S((t-15)/.45))
 const x=278+572*(p-q)-102*sin(T*p)*sin(PI*p)+182*sin(T*q)*sin(PI*q)
 const y=739-347*(p-q)-100*sin(PI*p)-200*sin(PI*q)
 let z=.028+.972*(.28*p+.72*p*p)*(1-q)**1.2
 let spread=1-S((t-5.67)/.99)+S((t-9.86)/1.38)
 let phase=t<8?T*1.72*(t-5.46):T*1.04*(t-10.95)+1.32+.24*sin(t*3)
 let amp=t<8?.95:.56+.44*S((t-14.35)/.75)
 c.save();c.translate(x,y);c.globalAlpha=S(t*2)*S((21-t)*2)
 c.globalCompositeOperation='lighter'
 glow(0,-63*z,238*z+27,'rgba(214,24,15,.49)')
 glow(0,-66*z,105*z+8,'rgba(250,46,18,.32)')
 c.globalCompositeOperation='source-over'
 c.scale(z,z);c.rotate(-.28*sin(T*p)+.29*sin(3*PI*q))
 for(let k of [-8,6]){
  c.save();c.translate(k,-26*(1-land))
  path('M-3 -26 L-1 -5 Q-10 -3 -7 3 Q-6 -1 -3 0 L-3 4 Q-1 0 1 0 Q6 0 6 4 Q9 0 3 -3 L3 -25Z',K);c.restore()
 }
 c.translate(0,(1-land)*21+land*(4*Math.exp(-((t-6.12)**2)/.035)+.7*sin(t*4)))
 c.save();c.translate(-4,-32);c.rotate(land*.78)
 for(let i=-3;i<=3;i++){
 c.save();c.rotate(i*(.045+.047*spread));path('M-6 -3L-5 49Q0 56 5 49L6 -3Z',K);c.restore()
 }c.restore()
 wing(-1,spread,phase,amp);wing(1,spread,phase+.045,amp)
 path('M-12 -9 Q-19 -18 -22 -34 C-27 -62 -16 -69 -11 -74 L12 -74 C24 -60 26 -35 12 -12 L8 -9 L3 -18 Q0 -14 -12 -9Z',K)
 if(spread<.96){
 c.save();c.translate(-9,-59);c.rotate(.44);c.scale(1-spread,1)
 path('M0 -4 C-20 2 -12 43 -9 74 Q7 38 14 15 Q15 -1 0 -4Z',K);c.restore()}
 const look=S((t-5.56)/1.13)*(1-S((t-14.16)/.74)),raise=S((t-6.93)/.73)*(1-S((t-9.24)/.62))
 const call=S((t-7.49)/.25)*(1-S((t-8.15)/.22))+.74*S((t-8.48)/.2)*(1-S((t-9.14)/.26))
 c.translate(look*6,-68-raise*4);c.rotate(-.47*raise+.045*sin(t*4))
 path('M-18 9 C-17 -6 -15 -17 -2 -18 Q14 -20 17 -5 L13 9 L6 16 L-13 15Z',K)
 if(look>.01){
 c.save();c.scale(look,1)
 path('M10 -10 Q29 -11 25 2 Q23 -3 13 -3 L9 -2Z',K)
 c.translate(12,-3);c.rotate(call*.46)
 path('M-3 -1 Q6 1 12 0 Q10 4 -3 5Z',K);c.restore()
 }
 for(let d of [-1,1]){
 c.save();c.translate(9*d+look,-8);c.scale(d*(d<0?1-look:1),1)
 if(d>0||look<.96)path('M-3 -1 Q0 0 3 -2 Q2 3 -2 1Z','#ff1926')
 c.restore()}
 c.restore()
}
// Reference paths use a 1672 x 941 coordinate system with the feet at (850,392).
const animationsEnabled = !matchMedia('(prefers-reduced-motion: reduce)').matches
const wordmark = document.querySelector('#word')
let elapsed=0, previous=null, frameId=0, anchor
function measure(){
  const ratio=Math.min(devicePixelRatio,2)
  cv.width=innerWidth*ratio
  cv.height=innerHeight*ratio
  c.setTransform(ratio,0,0,ratio,0,0)
  const rect=wordmark.getBoundingClientRect()
  const scale=rect.width/304
  anchor={x:rect.right-16*scale,y:rect.top+scale,scale}
}
function draw(t){
  c.clearRect(0,0,innerWidth,innerHeight)
  c.save()
  c.scale(innerWidth/1210,innerHeight/833)
  c.globalCompositeOperation='lighter'
  for(let i=0;i<6;i++)glow(600+500*sin(T*t/41+i),634+30*sin(t*T/20.5+i),174,'rgba(200,5,0,.21)')
  for(let i=0;i<110;i++){
    let u=(i*.618+t*(1+i%3)/41)%1,x=22+(i*379)%1150+21*sin(7*u+i),y=697-u*(176+(i*79)%430)
    c.globalAlpha=sin(PI*u)**2*.77
    glow(x,y,5,'#9f0800')
    dot(x,y,.65+i%3*.37,'#ff7040')
  }
  c.restore()
  if(!document.body.classList.contains("plain"))flock(t)
  if(t<21){
    c.save()
    c.translate(anchor.x,anchor.y)
    c.scale(anchor.scale,anchor.scale)
    c.translate(-850,-392)
    bird(t)
    c.restore()
  }
}
function loop(now){
  frameId=requestAnimationFrame(loop)
  if(previous!==null && now-previous<30)return
  if(previous!==null)elapsed=(elapsed+(now-previous)/1000)%41
  previous=now
  draw(elapsed)
}
function visibility(){
  cancelAnimationFrame(frameId)
  previous=null
  if(animationsEnabled && !document.hidden)frameId=requestAnimationFrame(loop)
}
addEventListener('resize',measure)
addEventListener('scroll',measure)
addEventListener('load',measure)
document.addEventListener('visibilitychange',visibility)
measure()
visibility()
