"use client";
import {useEffect,useState} from "react";
import ShowPlayer from "./ShowPlayer";

export default function TimelineEditor({scenes}) {
  const [cues,setCues]=useState([]);
  const [selected,setSelected]=useState("");
  const [name,setName]=useState("Mi espectáculo");
  const [loop,setLoop]=useState(false);
  const [message,setMessage]=useState("");
  useEffect(()=>{try{
    const saved=JSON.parse(localStorage.getItem("ald-timeline-v1")||"null");
    if(saved&&Array.isArray(saved.cues)){setCues(saved.cues);setName(saved.name);setLoop(!!saved.loop);}
  }catch{setMessage("No se pudo cargar la secuencia");}},[]);
  const total=cues.reduce((sum,c)=>sum+c.hold+c.fade,0);
  const add=()=>{
    const scene=scenes.find(s=>s.id===selected);
    if(scene&&cues.length<200)setCues(old=>[...old,{id:crypto.randomUUID(),scene:JSON.parse(JSON.stringify(scene)),hold:5,fade:1}]);
  };
  const update=(id,key,value)=>setCues(old=>old.map(c=>c.id===id?{...c,[key]:Math.max(0,Math.min(300,Number(value)||0))}:c));
  const move=(i,delta)=>setCues(old=>{const next=[...old],j=i+delta;if(j>=0&&j<next.length)[next[i],next[j]]=[next[j],next[i]];return next;});
  const valid=cues.length>0&&cues.every(c=>c.hold+c.fade>0);
  const save=()=>{try{localStorage.setItem("ald-timeline-v1",JSON.stringify({name:name.trim(),loop,cues}));setMessage("Secuencia guardada");}catch{setMessage("No se pudo guardar");}};
  return <><section className="panel effects-panel">
    <div className="panel-heading"><div><p className="eyebrow">SHOW DESIGNER · TIMELINE</p><h2>Línea de tiempo</h2></div><span className="channel-tag">{total.toFixed(1)} s</span></div>
    <label className="control">Nombre del espectáculo<input maxLength={80} value={name} onChange={e=>setName(e.target.value)}/></label>
    <div className="effects-buttons"><select value={selected} onChange={e=>setSelected(e.target.value)}><option value="">Seleccionar escena</option>{scenes.map(s=><option key={s.id} value={s.id}>{s.name}</option>)}</select><button className="button button-primary" disabled={!selected||cues.length>=200} onClick={add}>Agregar escena</button></div>
    <div style={{display:"flex",minHeight:44,overflowX:"auto",gap:2,margin:"12px 0"}}>
      {cues.map((c,i)=><div key={c.id} title={c.scene.name} style={{flexGrow:c.hold+c.fade,flexBasis:0,minWidth:65,background:i%2?"#51428a":"#24568a",color:"white",padding:8,borderRadius:4}}>{i+1}. {c.scene.name}</div>)}
    </div>
    {cues.map((c,i)=><div key={c.id} className="panel" style={{padding:12,marginBottom:8}}>
      <strong>{i+1}. {c.scene.name}</strong>
      <div className="effects-controls">
        <label className="control">Espera (s)<input type="number" min={0} max={300} step={0.1} value={c.hold} onChange={e=>update(c.id,"hold",e.target.value)}/></label>
        <label className="control">Transición (s)<input type="number" min={0} max={300} step={0.1} value={c.fade} onChange={e=>update(c.id,"fade",e.target.value)}/></label>
        <label className="control">Tipo de transición<select value={c.mode??"smooth"} onChange={e=>setCues(old=>old.map(x=>x.id===c.id?{...x,mode:e.target.value}:x))}><option value="direct">Directa</option><option value="linear">Lineal</option><option value="smooth">Suave</option><option value="cinematic">Cinematográfica</option></select></label><div className="effects-buttons"><button disabled={i===0} onClick={()=>move(i,-1)}>↑</button><button disabled={i===cues.length-1} onClick={()=>move(i,1)}>↓</button><button onClick={()=>setCues(old=>old.filter(x=>x.id!==c.id))}>Eliminar</button></div>
      </div>
    </div>)}
    <label><input type="checkbox" checked={loop} onChange={e=>setLoop(e.target.checked)}/> Repetición continua (configuración)</label>
    <div className="effects-buttons"><button className="button button-primary" disabled={!valid||!name.trim()} onClick={save}>Guardar secuencia</button></div>
    <p className="helper-text">Cada paso conserva una copia de la escena. Editor sin transmisión DMX.</p><p role="status">{message}</p>
  </section><ShowPlayer show={{name,loop,cues}} onLoad={s=>{setName(s.name);setLoop(!!s.loop);setCues(s.cues);}}/></>;
}
