"use client";
import {useEffect,useState,useRef} from "react";
import {validateShow,sampleShow} from "./showModel.mjs";
export default function ShowPlayer({show,onLoad}){
 const [library,setLibrary]=useState([]),[playing,setPlaying]=useState(false),[snapshot,setSnapshot]=useState(null),[time,setTime]=useState(0),[msg,setMsg]=useState("");
 const clock=useRef(0);
 useEffect(()=>{try{const x=JSON.parse(localStorage.getItem("ald-shows-v1")||"[]");setLibrary(x.map(validateShow));}catch{setMsg("Biblioteca no válida");}},[]);
 useEffect(()=>{if(!playing||!snapshot)return;let frame;const tick=now=>{const t=(now-clock.current)/1000;setTime(t);if(sampleShow(snapshot,t).done){setPlaying(false);return;}frame=requestAnimationFrame(tick);};frame=requestAnimationFrame(tick);return()=>cancelAnimationFrame(frame);},[playing,snapshot]);
 const persist=next=>{try{localStorage.setItem("ald-shows-v1",JSON.stringify(next));setLibrary(next);setMsg("Biblioteca actualizada");}catch(e){setMsg(e.message);}};
 const start=()=>{try{const s=validateShow(show);setSnapshot(s);setTime(0);clock.current=performance.now();setPlaying(true);}catch(e){setMsg(e.message);}};
 const stop=()=>{setPlaying(false);setSnapshot(null);setTime(0);};
 const load=s=>{stop();onLoad(validateShow(s));};
 const result=snapshot?sampleShow(snapshot,time):null;
 const exportShow=()=>{try{const s=validateShow(show);const url=URL.createObjectURL(new Blob([JSON.stringify({version:1,show:s},null,2)],{type:"application/json"}));const a=document.createElement("a");a.href=url;a.download="lighting-show.json";a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);}catch(e){setMsg(e.message);}};
 const importShow=async e=>{const file=e.target.files?.[0];e.target.value="";if(!file)return;try{if(file.size>2000000)throw Error("Archivo demasiado grande");const data=JSON.parse(await file.text());if(data.version!==1)throw Error("Formato no compatible");load(data.show);setMsg("Espectáculo importado");}catch(e){setMsg(e.message);}};
 return <section className="panel effects-panel"><h2>Reproductor de ensayo</h2><p>Simulación local. No transmite DMX ni controla luces físicas.</p>
 <div className="effects-buttons"><button className="button button-primary" onClick={start}>Iniciar ensayo</button><button disabled={!snapshot||result?.done} onClick={()=>{if(playing)setPlaying(false);else{clock.current=performance.now()-time*1000;setPlaying(true);}}}>{playing?"Pausar":"Continuar"}</button><button onClick={stop}>Detener</button></div>
 {result&&<><progress max={result.total} value={result.time}/><p>{result.time.toFixed(1)} / {result.total.toFixed(1)} s · {snapshot.cues[result.index].scene.name}</p>{Object.entries(result.fixtures).map(([id,ch])=><p key={id}>{id} · Intensidad {Math.round(ch[3]/255*100)}% · Haz {ch[2]?"activo (simulado)":"cerrado"}</p>)}</>}
 <h2>Biblioteca de espectáculos</h2><div className="effects-buttons"><button onClick={()=>{try{const s=validateShow(show);persist([...library.filter(x=>x.name!==s.name),s]);}catch(e){setMsg(e.message);}}}>Guardar en biblioteca</button><button onClick={exportShow}>Exportar JSON</button><label>Importar JSON<input type="file" accept=".json,application/json" onChange={importShow}/></label></div>
 {library.map(s=><div key={s.name} className="effects-buttons"><strong>{s.name}</strong><button onClick={()=>load(s)}>Cargar</button><button onClick={()=>{if(confirm("¿Eliminar espectáculo?"))persist(library.filter(x=>x.name!==s.name));}}>Eliminar</button></div>)}<p role="status">{msg}</p></section>;
}
