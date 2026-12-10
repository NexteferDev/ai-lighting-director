import {validateShow} from "./showModel.mjs";
const clamp=(v)=>Math.max(0,Math.min(65535,Math.round(v)));
export function adaptTempo(plan,bpm){
 if(!Number.isFinite(bpm)||bpm<40||bpm>240)return plan;
 return {...plan,period:Math.max(2,Math.min(30,60/bpm*16))};
}
export function generateShow(plan,fixtures,calibration={},uid=()=>crypto.randomUUID()){
 const targets=fixtures.filter(f=>f.supported_for_control&&/^hunter-0[12]$/.test(f.id));
 if(!targets.length)throw Error("No hay Hunter verificadas");
 const cues=Array.from({length:8},(_,step)=>{
  const theta=step*Math.PI/4;
  const x=plan.kind==="vertical"?0:Math.sin(theta);
  const y=plan.kind==="sweep"?0:plan.kind==="figure8"?Math.sin(2*theta):Math.cos(theta);
  const entries=targets.map((f,i)=>{
   const c=calibration[f.id]||{};
   const pan=clamp((c.panCenter??32768)+x*plan.pan*(Boolean(c.panInvert)!==Boolean(plan.mirror&&i%2)?-1:1));
   const tilt=clamp((c.tiltCenter??32768)+y*plan.tilt*(c.tiltInvert?-1:1));
   const ch=Object.fromEntries(Array.from({length:14},(_,n)=>[n+1,0]));
   Object.assign(ch,{10:pan>>8,11:pan&255,12:tilt>>8,13:tilt&255});
   return [f.id,ch];
  });
  return {id:uid(),scene:{id:uid(),name:"IA · Paso "+(step+1),fixtures:Object.fromEntries(entries)},hold:0,fade:plan.period/8,mode:"smooth"};
 });
 return validateShow({name:"IA · "+plan.genre,loop:true,cues});
}
