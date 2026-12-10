"use client";
import {useState} from "react";
import {parseIntent} from "./aiCore.mjs";
export default function AIStudio(){
 const [prompt,setPrompt]=useState(""),[plan,setPlan]=useState(null),[error,setError]=useState("");
 const generate=()=>{try{setPlan(parseIntent(prompt));setError("");}catch(e){setPlan(null);setError(e.message);}};
 return <section className="panel effects-panel"><h2>AI Studio</h2><p>Asistente local basado en reglas · sin conexión DMX</p><label className="control">Describe tu espectáculo<textarea rows={4} maxLength={1000} value={prompt} onChange={e=>{setPrompt(e.target.value);setPlan(null);}}/></label><div className="effects-buttons">{["Baile grupero","Boda elegante","Rock","Música electrónica"].map(x=><button key={x} onClick={()=>{setPrompt(x+" con movimientos amplios en espejo");setPlan(null);}}>{x}</button>)}</div><button className="button button-primary" onClick={generate}>Generar propuesta</button>{plan&&<div className="panel"><h3>Propuesta de iluminación</h3><p>Estilo: {plan.genre} · Movimiento: {plan.kind}</p><p>PAN: {plan.pan} · TILT: {plan.tilt} · Ciclo: {plan.period} s</p><p>Espejo: {plan.mirror?"Sí":"No"} · Música: {plan.music?"Sí":"No"}</p><p>Colores solicitados: {plan.colors.join(", ")||"Sin especificar"}</p>{plan.warnings.map(w=><p key={w}>{w}</p>)}</div>}<p role="status">{error}</p></section>;
}
