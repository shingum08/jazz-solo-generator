/* UI 연기 시험(jsdom, 실제 브라우저 아님): NODE_PATH에 jsdom 필요. 예시 6개 생성·다시 만들기·모든 신스 음색 호출에서 오류 0 */
const {JSDOM,VirtualConsole}=require('jsdom'),fs=require('fs');
const html=fs.readFileSync(require('path').resolve(__dirname,'../index.html'),'utf8');
const errors=[],v=new VirtualConsole();v.on('jsdomError',e=>errors.push(e.message+' '+(e.detail&&e.detail.stack||'').split('\n').slice(0,3).join(' | ')));v.on('error',e=>errors.push(String(e)));
let calls=0;
const fake=()=>new Proxy(function(){},{get:(t,k)=>{if(k==='currentTime')return 1;if(k==='sampleRate')return 44100;if(k==='state')return 'running';if(k===Symbol.toPrimitive)return ()=>0;if(k==='value')return 0.5;if(k==='getChannelData')return ()=>new Float32Array(10);if(k==='length')return 10;return fake()},set:()=>true,apply:()=>{calls++;return fake()},construct:()=>fake()});
const dom=new JSDOM(html,{url:'https://example.test/',runScripts:'dangerously',pretendToBeVisual:true,virtualConsole:v,beforeParse(w){
  w.matchMedia=()=>({matches:false,addEventListener(){},addListener(){}});
  w.ResizeObserver=class{observe(){}};
  w.HTMLCanvasElement.prototype.getContext=()=>new Proxy({},{get:(t,k)=>k==='measureText'?()=>({width:20}):(typeof k==='string'?(()=>{}):undefined),set:()=>true});
  w.AudioContext=function(){return fake()};
  w.requestAnimationFrame=()=>0;w.cancelAnimationFrame=()=>{};
}});
setTimeout(()=>{const w=dom.window,d=w.document,$=s=>d.querySelector(s);
  const out={title:$('#sTitle').textContent,meta:$('#sMeta').textContent,chartRows:d.querySelectorAll('#chart .sec').length,diag:[...d.querySelectorAll('#diag tr')].map(r=>r.textContent).slice(0,3)};
  const chips=[...d.querySelectorAll('#examples .chip')];const titles=[];
  for(const c of chips){c.click();titles.push($('#sTitle').textContent)}
  $('#reMel').click();$('#reHarm').click();
  for(const g of ['ballad','pop','citypop','dance','newage','ambient']){$('#oGenre').value=g;$('#makeBtn').click();
    w.eval("for(const i of ['piano','flute','pluck','keysPluck','square','saw','bell','epiano','strings','pad','sawpad','bass','drone'])Playback._synth(i,1,64);for(const n of ['kick','snare','rim','hat','ohat','clap','crash'])Playback._drum(n,1)");}
  out.titles=titles;
  out.refs=[];for(const r of ['jp','cn','mit','kr']){$('#oRef').value=r;$('#makeBtn').click();out.refs.push($('#refHead').textContent+' | '+$('#sMeta').textContent.split(' · ').slice(-2).join(' · '))}
  out.refOptions=[...d.querySelectorAll('#oRef option')].map(o=>o.textContent);out.diagRows=d.querySelectorAll('#diag tr').length;
  $('#playBtn').click();
  setTimeout(()=>{out.playStatus=$('#status').textContent;out.playLabel=$('#playBtn').getAttribute('aria-label');$('#playBtn').click();out.stopLabel=$('#playBtn').getAttribute('aria-label');
    out.audioCalls=calls;out.errors=errors;console.log(JSON.stringify(out,null,1));if(errors.length)process.exitCode=1;w.close()},400)},1500);
