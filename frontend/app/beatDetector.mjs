export class BeatDetector {
 constructor(){this.reset();}
 reset(){this.average=null;this.previous=0;this.last=-Infinity;this.intervals=[];this.bpm=null;}
 update(level,now,sensitivity=50){
  if(!Number.isFinite(level)||!Number.isFinite(now))return {beat:false,bpm:null};
  if(this.average===null){this.average=level;this.previous=level;return {beat:false,bpm:null};}
  const threshold=Math.max(4,20-sensitivity*.16);
  const beat=level>this.average+threshold&&level-this.previous>2&&now-this.last>=250;
  this.average=.97*this.average+.03*level;this.previous=level;
  if(now-this.last>2500){this.intervals=[];this.bpm=null;}
  if(beat){
   const gap=now-this.last;
   if(gap>=250&&gap<=1500){this.intervals.push(gap);if(this.intervals.length>8)this.intervals.shift();
    if(this.intervals.length>=3){const sorted=[...this.intervals].sort((a,b)=>a-b);const median=sorted[Math.floor(sorted.length/2)];this.bpm=Math.round(60000/median);}
   }else{this.intervals=[];this.bpm=null;}
   this.last=now;
  }
  return {beat,bpm:this.bpm};
 }
}
