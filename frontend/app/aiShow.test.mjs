import test from "node:test";
import assert from "node:assert/strict";
import {parseIntent} from "./aiCore.mjs";
import {generateShow,adaptTempo} from "./aiShow.mjs";
test("Spanish intent and tempo",()=>{const p=parseIntent("Grupero con movimientos amplios en espejo y música azul");assert.equal(p.pan,18000);assert.equal(p.mirror,true);assert.equal(adaptTempo(p,120).period,8);});
test("generated cues only use verified Hunters and closed beams",()=>{let n=0;const s=generateShow(parseIntent("barrido amplio"),[{id:"hunter-01",supported_for_control:true},{id:"hunter-02",supported_for_control:false}],{},()=>String(++n));assert.equal(s.cues.length,8);for(const c of s.cues){assert.deepEqual(Object.keys(c.scene.fixtures),["hunter-01"]);assert.equal(c.scene.fixtures["hunter-01"][2],0);assert.equal(c.scene.fixtures["hunter-01"][3],0);}});
