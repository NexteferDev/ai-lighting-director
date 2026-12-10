// Local rule-based planner. Never sends DMX.
export function parseIntent(input){
 if(typeof input!=="string"||!input.trim()||input.length>1000)throw Error("Escribe una instrucción de 1 a 1000 caracteres");
 const t=input.toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g,"");
 const has=re=>re.test(t);
 const genre=has(/gruper|banda|norteno|cumbia/)? "grupero":has(/electron|techno|disco/)? "electronica":has(/boda|elegante|romantic/)? "elegante":has(/rock/)? "rock":"general";
 const calm=has(/suave|lento|tranquil/)||genre==="elegante";
 const wide=has(/ampli|grande/);
 const colors=["rojo","azul","verde","blanco","amarillo","naranja","morado","rosa"].filter(c=>new RegExp("\\b"+c+"s?\\b").test(t));
 const kind=has(/ocho/)? "figure8":has(/vertical/)? "vertical":has(/barrido/)? "sweep":has(/circul/)? "circle":calm?"ellipse":"wave";
 return {engine:"local-rules",genre,kind,pan:wide?18000:calm?4000:8000,tilt:wide?12000:calm?2500:6000,period:calm?20:8,mirror:has(/espejo/)&&!has(/sin espejo|no .*espejo/),music:has(/musica|ritmo|bpm/),colors,previewOnly:true,warnings:["Los colores son preferencias, no valores DMX verificados.","Revisar recorrido y calibración antes de ejecutar."]};
}
