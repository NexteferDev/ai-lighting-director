"use client";
import {useEffect,useState} from "react";
import TimelineEditor from "./TimelineEditor";

const labels = ["Color","Shutter","Dimmer","Gobo","Prismas","Rotación lineal","Rotación circular","Frost","Focus","PAN alto","PAN bajo","TILT alto","TILT bajo","Velocidad PT"];
export default function SceneEditor({fixtures,fixtureId,group,request,view}) {
  const [scenes,setScenes]=useState([]);
  const [draft,setDraft]=useState(null);
  const [message,setMessage]=useState("");
  const [busy,setBusy]=useState(false);
  useEffect(()=>{try{const data=JSON.parse(localStorage.getItem("ald-scenes-v1")||"[]");if(Array.isArray(data))setScenes(data);}catch{setMessage("No se pudo leer la biblioteca");}},[]);
  const capture=async()=>{
    setBusy(true);
    try{
      const targets=fixtures.filter(f=>group||f.id===fixtureId);
      if(!targets.length)throw Error("No hay luminarias verificadas");
      const entries=await Promise.all(targets.map(async f=>{
        const data=await request("/api/fixtures/"+f.id+"/values");
        const channels={};
        for(let c=1;c<=14;c++){
          const v=data.channels[c];
          if(!Number.isInteger(v)||v<0||v>255)throw Error("Valor DMX inválido");
          channels[c]=v;
        }
        return [f.id,channels];
      }));
      setDraft({id:crypto.randomUUID(),name:"Escena "+(scenes.length+1),fixtures:Object.fromEntries(entries)});
      setMessage("Captura de valores comandados; no es telemetría física.");
    }catch(e){setMessage(e.message);}finally{setBusy(false);}
  };
  const persist=next=>{try{localStorage.setItem("ald-scenes-v1",JSON.stringify(next));setScenes(next);setMessage("Biblioteca actualizada");}catch{setMessage("No se pudo guardar");}};
  const change=(id,ch,value)=>setDraft(d=>({...d,fixtures:{...d.fixtures,[id]:{...d.fixtures[id],[ch]:value}}}));
  const position=(id,hi,value)=>setDraft(d=>({...d,fixtures:{...d.fixtures,[id]:{...d.fixtures[id],[hi]:value>>8,[hi+1]:value&255}}}));
  return <><section className="panel effects-panel" hidden={view!=="scenes"}>
    <div className="panel-heading"><div><p className="eyebrow">SHOW DESIGNER · OFFLINE EDITOR</p><h2>Editor de escenas</h2></div></div>
    <button className="button button-primary" disabled={busy} onClick={capture}>Capturar escena {group?"grupal":"individual"}</button>
    <p className="helper-text">Capturar, editar y guardar no transmite DMX. Los valores son físicos DMX comandados, sin aplicar nuevamente la calibración.</p>
    {draft&&<div>
      <label className="control">Nombre<input maxLength={80} value={draft.name} onChange={e=>setDraft({...draft,name:e.target.value})}/></label>
      {Object.entries(draft.fixtures).map(([id,ch])=><div key={id}>
        <h3>{fixtures.find(f=>f.id===id)?.name||id}</h3>
        <div className="attribute-grid">
          {labels.map((label,i)=>i>=9&&i<=12?null:<label className="control" key={i}>{label} · {ch[i+1]}<input type="range" min={0} max={255} value={ch[i+1]} onChange={e=>change(id,i+1,Number(e.target.value))}/></label>)}
          {[10,12].map(hi=><label className="control" key={hi}>{hi===10?"PAN":"TILT"} · {ch[hi]*256+ch[hi+1]}<input type="range" min={0} max={65535} value={ch[hi]*256+ch[hi+1]} onChange={e=>position(id,hi,Number(e.target.value))}/></label>)}
        </div>
      </div>)}
      <button className="button button-primary" disabled={!draft.name.trim()} onClick={()=>persist([...scenes.filter(s=>s.id!==draft.id),{...draft,name:draft.name.trim()}])}>Guardar escena</button>
    </div>}
    <h3>Escenas guardadas</h3>
    {scenes.map(s=><div className="effects-buttons" key={s.id}><span>{s.name}</span><button className="button button-muted" onClick={()=>setDraft(s)}>Editar</button><button className="button button-muted" onClick={()=>{if(window.confirm("¿Eliminar escena?")){persist(scenes.filter(x=>x.id!==s.id));if(draft?.id===s.id)setDraft(null);}}}>Eliminar</button></div>)}
    <p role="status">{message}</p>
  </section><div hidden={view!=="shows"}><TimelineEditor scenes={scenes}/></div></>;
}
