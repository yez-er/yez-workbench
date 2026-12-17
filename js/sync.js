import{fresh,validate,KEY,save}from './store.js?v=3.0.1';
const BASE=KEY+'.syncbase', RECOVERY=KEY+'.migration-recovery';
const arrays=['tasks','books','readingLogs','finance','fitnessLogs','mediaSessions'];
const clone=x=>JSON.parse(JSON.stringify(x));
const equal=(a,b)=>JSON.stringify(a)===JSON.stringify(b);
const read=k=>{try{return JSON.parse(localStorage.getItem(k))}catch{return null}};
export function merge(base,local,remote,choose){
 const out=clone(remote), conflicts=[];
 const pick=(b,l,r,label)=>{if(equal(l,b))return r;if(equal(r,b)||equal(l,r))return l;conflicts.push(label);return choose?choose(label,l,r):r};
 for(const k of arrays){let b=new Map((base[k]||[]).map(x=>[x.id,x])),l=new Map((local[k]||[]).map(x=>[x.id,x])),r=new Map((remote[k]||[]).map(x=>[x.id,x]));out[k]=[...new Set([...r.keys(),...l.keys(),...b.keys()])].map(id=>pick(b.get(id),l.get(id),r.get(id),`${k}：${l.get(id)?.title||l.get(id)?.name||r.get(id)?.title||r.get(id)?.name||id}`)).filter(x=>x!==undefined)}
 for(const k of ['settings','notes','notified']){out[k]={};for(const key of new Set([...Object.keys(base[k]||{}),...Object.keys(local[k]||{}),...Object.keys(remote[k]||{})])){let v=pick(base[k]?.[key],local[k]?.[key],remote[k]?.[key],`${k}：${key}`);if(v!==undefined)out[k][key]=v}}
 return {state:out,conflicts};
}
export function createSync({get,set,status,canPull}){
 let base=read(BASE),busy=false,queued=false,ready=false,health=null;
 const localHost=['127.0.0.1','localhost'].includes(location.hostname);
 const useful=s=>arrays.some(k=>s[k]?.length)||Object.keys(s.notes||{}).length||!equal(s.settings,fresh().settings);
 function persist(b,s){localStorage.setItem(BASE,JSON.stringify(b));save(s);base=clone(b);set(clone(s))}
 async function request(path,opts){let r=await fetch(path,{cache:'no-store',credentials:'same-origin',signal:AbortSignal.timeout?AbortSignal.timeout(12000):undefined,...opts});if(!r.ok&&r.status!==409)throw Error('HTTP '+r.status);return {code:r.status,data:await r.json()}}
 async function run(force=false){
  if(busy){queued=true;return}if(!force&&!canPull())return;busy=true;
  try{
   let {data:remote}=await request('/api/state');
   if(!canPull()&&!force)return;
   let original=clone(get()),local=clone(original);
   if(remote.state===null){if(!localHost){status('等待公司电脑首次初始化',null);return}if(base&&useful(base.state)&&!confirm('服务器数据为空，可能是更换了安装目录。将本浏览器记录恢复到服务器？')){status('待确认恢复',null);return}base=null;}
   if(remote.state!==null&&!base){if(useful(local)&&!equal(local,remote.state)){localStorage.setItem(RECOVERY,JSON.stringify(local));if(confirm('此浏览器有未迁移的旧记录。点击确定：合并旧记录（冲突时再确认）；取消：采用公司电脑主数据，旧记录保留在本浏览器迁移备份。')){base={state:fresh(),revision:0}}else local=clone(remote.state)}else local=clone(remote.state)}
   let candidate=local;
   if(remote.state&&base){let result=merge(base.state,local,remote.state);if(result.conflicts.length){const keep=confirm('检测到同一记录在多设备同时修改：\n'+result.conflicts.slice(0,8).join('\n')+'\n确定：保留本机冲突版本；取消：保留公司电脑已保存版本。其他记录自动合并。');result=merge(base.state,local,remote.state,(_,l,r)=>keep?l:r)}candidate=result.state}
   let accepted=remote;
   if(!equal(candidate,remote.state)){
    const resp=await request('/api/state',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({revision:remote.revision,state:candidate})});if(resp.code===409){queued=true;return}accepted=resp.data;
   }
   // Preserve changes made during the HTTP request, and persist them for the next round.
   const latest=clone(get());let final=equal(latest,original)?accepted.state:merge(original,latest,accepted.state,(_,l)=>l).state;
   const changed=!equal(get(),final);persist({state:accepted.state,revision:accepted.revision},final);ready=true;
   if(!equal(final,accepted.state))queued=true;
   try{health=(await request('/api/health')).data}catch{}
   status(queued?'同步中':'已同步 · '+(accepted.updated?new Date(accepted.updated).toLocaleTimeString():'主数据已连接'),health,changed);
  }catch(e){status('未同步 · 本机缓存保留（'+e.message+'）',health)}finally{busy=false;if(queued){queued=false;setTimeout(()=>run(),150)}}
 }
 return {run,ready:()=>ready,recovery:()=>read(RECOVERY)};
}
