import test from "node:test";
import assert from "node:assert/strict";
import {validateShow,sampleShow} from "./showModel.mjs";
const channels=Object.fromEntries(Array.from({length:14},(_,i)=>[i+1,0]));
const show={name:"Ensayo",loop:false,cues:[{id:"1",hold:2,fade:2,mode:"linear",scene:{name:"A",fixtures:{"hunter-01":{...channels,2:105,3:200}}}}]};
test("fade and completion",()=>{const s=validateShow(show);assert.equal(sampleShow(s,1).fixtures["hunter-01"][3],100);assert.equal(sampleShow(s,1).fixtures["hunter-01"][2],0);assert.equal(sampleShow(s,4).done,true);});
test("blocked channels",()=>{const s=structuredClone(show);s.cues[0].scene.fixtures["hunter-01"][15]=255;assert.throws(()=>validateShow(s));});
test("loop",()=>{const s=validateShow({...show,loop:true});assert.equal(sampleShow(s,5).time,1);assert.equal(sampleShow(s,5).done,false);});
