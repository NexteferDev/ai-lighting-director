"use client";
import {useEffect,useRef,useState} from "react";
export default function MusicStudio(){
 const session=useRef(null),generation=useRef(0);
 const [active,setActive]=useState(false),[busy,setBusy]=useState(false),[error,setError]=useState(""),[levels,setLevels]=useState([0,0,0]);
 const release=s=>{if(!s)return;cancelAnimationFrame(s.frame);s.stream.getTracks().forEach(t=>t.stop());s.context?.close().catch(()=>{});};
 const stop=()=>{generation.current++;release(session.current);session.current=null;setActive(false);setBusy(false);setLevels([0,0,0]);};
 useEffect(()=>()=>{generation.current++;release(session.current);session.current=null;},[]);
 const start=async()=>{
  const token=++generation.current;setBusy(true);setError("");
  let s;
  try{
   if(!navigator.mediaDevices?.getUserMedia)throw Error("Captura disponible en localhost o HTTPS");
   const stream=await navigator.mediaDevices.getUserMedia({audio:{echoCancellation:false,noiseSuppression:false,autoGainControl:false}});
   s={stream,context:null,frame:0};
   if(token!==generation.current){release(s);return;}
   s.context=new AudioContext();await s.context.resume();
   if(token!==generation.current){release(s);return;}
   const analyser=s.context.createAnalyser();analyser.fftSize=2048;analyser.smoothingTimeConstant=.65;
   s.context.createMediaStreamSource(stream).connect(analyser);
   session.current=s;setActive(true);
   const bins=new Uint8Array(analyser.frequencyBinCount);
   const band=(lo,hi)=>{const step=s.context.sampleRate/analyser.fftSize;let sum=0,count=0;for(let i=Math.max(1,Math.ceil(lo/step));i<Math.min(bins.length,Math.ceil(hi/step));i++){sum+=bins[i];count++;}return count?Math.round(sum/count/255*100):0;};
   const tick=()=>{if(session.current!==s)return;analyser.getByteFrequencyData(bins);setLevels([band(40,250),band(250,2000),band(2000,10000)]);s.frame=requestAnimationFrame(tick);};tick();
   stream.getAudioTracks().forEach(t=>t.addEventListener("ended",()=>{if(session.current===s)stop();}));
  }catch(e){release(s);if(token===generation.current){session.current=null;setActive(false);setError(e.message);}}finally{if(token===generation.current)setBusy(false);}
 };
 return <section className="panel effects-panel"><h2>Music Studio PRO</h2><p>Analizador de audio local · sin salida DMX</p><div className="effects-buttons"><button className="button button-primary" disabled={active||busy} onClick={start}>Activar entrada de audio</button><button className="button button-muted" disabled={!active&&!busy} onClick={stop}>Detener captura</button></div><p>{active?"Capturando audio":busy?"Esperando permiso":"Entrada desactivada"}</p>{["Graves","Medios","Agudos"].map((label,i)=><div key={label}><label>{label} · {levels[i]}%</label><progress style={{width:"100%"}} max={100} value={levels[i]}/></div>)}<p className="helper-text">Usa la entrada de audio predeterminada de Windows. No se graba ni se envía audio a servidores. Los medidores son niveles relativos, no decibelios calibrados.</p><p role="status">{error}</p></section>;
}
