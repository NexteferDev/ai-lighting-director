export const modes=["direct","linear","smooth","cinematic"];
export function validateShow(s){
 if(!s||typeof s.name!=="string"||!s.name.trim()||s.name.length>80||!Array.isArray(s.cues)||s.cues.length<1||s.cues.length>200)throw Error("Espectáculo inválido");
 const ids=new Set();
 for(const c of s.cues){
  if(!c||typeof c.id!=="string"||ids.has(c.id))throw Error("Paso inválido");ids.add(c.id);
  if(![c.hold,c.fade].every(v=>Number.isFinite(v)&&v>=0&&v<=300)||c.hold+c.fade<=0||!modes.includes(c.mode??"smooth"))throw Error("Tiempo o transición inválida");
  const f=c.scene?.fixtures;
  if(typeof c.scene?.name!=="string"||!f||typeof f!=="object"||Array.isArray(f)||Object.keys(f).length<1||Object.keys(f).length>8)throw Error("Escena inválida");
  for(const [id,ch] of Object.entries(f)){
   if(!/^hunter-0[12]$/.test(id)||!ch||typeof ch!=="object"||Array.isArray(ch)||Object.keys(ch).length!==14)throw Error("Luminaria no admitida");
   for(let n=1;n<=14;n++)if(!Number.isInteger(ch[n])||ch[n]<0||ch[n]>255)throw Error("Canal inválido");
  }
 }
 return JSON.parse(JSON.stringify(s));
}
export function sampleShow(s,time){
 const total=s.cues.reduce((a,c)=>a+c.hold+c.fade,0);
 const t=s.loop?time%total:Math.min(time,total);
 let offset=0,index=0;
 while(index<s.cues.length-1&&t>=offset+s.cues[index].hold+s.cues[index].fade){offset+=s.cues[index].hold+s.cues[index].fade;index++;}
 const c=s.cues[index],previous=s.cues[index-1]??(s.loop&&time>=total?s.cues.at(-1):null);
 let p=c.fade?Math.min(1,(t-offset)/c.fade):1;
 if(c.mode==="direct")p=1;else if(c.mode==="cinematic")p=p*p*p*(p*(6*p-15)+10);else if(c.mode!=="linear")p=p*p*(3-2*p);
 const fixtures={};
 for(const [id,target] of Object.entries(c.scene.fixtures)){
  const old=previous?.scene.fixtures[id]??{...target,2:0,3:0};
  const ch={...target};
  for(const n of [1,4,5,6,7,8,9,14])if(p<.5)ch[n]=old[n];
  ch[2]=p<1?0:target[2];ch[3]=Math.round(old[3]+(target[3]-old[3])*p);
  for(const n of [10,12]){const a=old[n]*256+old[n+1],b=target[n]*256+target[n+1],v=Math.round(a+(b-a)*p);ch[n]=v>>8;ch[n+1]=v&255;}
  fixtures[id]=ch;
 }
 return {index,total,time:t,fixtures,done:!s.loop&&time>=total};
}
