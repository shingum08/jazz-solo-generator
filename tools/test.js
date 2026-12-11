/* 엔진 전수 검사: node tools/test.js — 6장르 × 2길이 × 40시드. 무결성(겹침·음역·코드 구간 연속·곡 길이)·시드 재현·내보내기 형식·실측 비교 */
const fs=require('fs');
const root=require('path').resolve(__dirname,'..');global.POP_STATS=JSON.parse(fs.readFileSync(root+'/tools/data/pop_stats.json','utf8'));
const SS=require(root+'/engine/songsketch.js');
let errs=0,n=0;const agg={};
for(const genre of Object.keys(SS.GENRES))for(const length of ['short','full'])for(let seed=1;seed<=40;seed++){
  let s;try{s=SS.generate({genre,length,seed})}catch(e){errs++;if(errs<5)console.log('ERR',genre,length,seed,e.stack.split('\n').slice(0,3).join(' | '));continue}
  n++;
  // 무결성: 멜로디 겹침·음역·길이, 코드 구간 연속
  const m=s.tracks.melody;
  for(let i=0;i<m.length;i++){if(m[i].d<=0)throw 'dur '+genre;if(i&&m[i].t<m[i-1].t+m[i-1].d)throw 'overlap '+genre+seed;if(m[i].p<40||m[i].p>96)throw 'range '+m[i].p}
  let t=0;for(const c of s.chords){if(c.t!==t)throw 'chord gap '+genre+seed+' '+c.t+' '+t;t+=c.d}
  if(t!==s.bars*16)throw 'chord len';
  const end=Math.max(...Object.values(s.tracks).flat().map(e=>e.t+e.d));if(end>s.bars*16)throw 'past end '+genre+' '+end+' '+s.bars*16;
  const k=genre+'/'+length;(agg[k]=agg[k]||[]).push(s.diag);
  // 재현
  if(seed===1){const s2=SS.generate({genre,length,seed});if(JSON.stringify(s2.tracks)!==JSON.stringify(s.tracks))throw 'not reproducible';}
}
console.log('songs',n,'errors',errs);
const med=a=>{a=a.filter(x=>x!==null&&!isNaN(x)).sort((x,y)=>x-y);return a.length?a[a.length>>1]:null};
for(const [k,v] of Object.entries(agg))console.log(k.padEnd(18),'notes/bar',med(v.map(d=>d.notesPerBar)).toFixed(2),'CTstrong',med(v.map(d=>d.chordtoneStrong)).toFixed(2),'chorus-verse',(med(v.map(d=>d.chorusMinusVerse))||0).toFixed(1),'repeat',(med(v.map(d=>d.repeatExact))||0).toFixed(2),'topPos',med(v.map(d=>d.topFirstPos)).toFixed(2),'topSecs',med(v.map(d=>d.topSections)));
const r=agg['ballad/full'][0].ref;console.log('POP909',JSON.stringify(r).slice(0,400));
const s=SS.generate({genre:'ballad',seed:7});console.log(s.title,s.template,s.secs.map(x=>x.label+x.n+(x.shift?'↑'+x.shift:'')).join(' '));
console.log(s.chords.slice(0,12).map(c=>SS.chordName(c.c,s.keyRef)).join(' '));
// 리듬 반복(4·2·1마디 뒤 시작점 같음)과 음정 분포
const lag={1:[],2:[],4:[]},iv={};
for(const genre of ['ballad','pop','newage'])for(let seed=1;seed<=30;seed++){const s=SS.generate({genre,seed});
  for(const sec of s.secs){if(!['verse','chorus','bridge','pre'].includes(sec.role)||sec.n<8)continue;
    const on=k=>s.tracks.melody.filter(m=>m.t>=(sec.b0+k)*16&&m.t<(sec.b0+k+1)*16).map(m=>m.t%16).join(',');
    for(let k=0;k<sec.n;k++){if(!on(k))continue;for(const L of [1,2,4])if(k>=L)lag[L].push(+(on(k)===on(k-L)))}}
  const m=s.tracks.melody;for(let i=1;i<m.length;i++){if(m[i].t-(m[i-1].t+m[i-1].d)<4){const d=Math.max(-12,Math.min(12,m[i].p-m[i-1].p));iv[d]=(iv[d]||0)+1}}}
const mean=a=>(a.reduce((x,y)=>x+y,0)/a.length).toFixed(3);
console.log('onset lag repeat  1:',mean(lag[1]),' 2:',mean(lag[2]),' 4:',mean(lag[4]),'  (POP909 0.041 / 0.135 / 0.209)');
const tot=Object.values(iv).reduce((a,b)=>a+b,0),st=POP_STATS.interval,tot2=Object.values(st).reduce((a,b)=>a+b,0);
console.log('interval share  gen vs POP909:',[0,1,2,3,4,5,7].map(d=>d+': '+(100*((iv[d]||0)+(iv[-d]||0)*(d?1:0))/tot).toFixed(1)+'/'+(100*((st[d]||0)+(d?(st[-d]||0):0))/tot2).toFixed(1)).join('  '));
// 내보내기 형식: MIDI 헤더, MusicXML 마디 합, zip 서명
{const s=SS.generate({genre:'citypop',seed:3});const mid=SS.toMidi(s);if(String.fromCharCode(...mid.slice(0,4))!=='MThd')throw 'midi header';
 const xml=SS.toMusicXml(s);const ms=xml.split('<measure ').slice(1);let bad=0;for(const m of ms){const d=[...m.matchAll(/<duration>(\d+)<\/duration>/g)].reduce((a,x)=>a+ +x[1],0);if(d!==16)bad++}
 if(ms.length!==s.bars||bad)throw 'musicxml measures '+ms.length+'/'+s.bars+' bad '+bad;
 const z=SS.zip([{name:'a.mid',data:mid},{name:'a.musicxml',data:xml}]);if(z[0]!==0x50||z[1]!==0x4b)throw 'zip';
 console.log('내보내기 검사: MIDI·MusicXML('+ms.length+'마디, 오류 0)·zip 통과')}
if(errs)process.exitCode=1;
