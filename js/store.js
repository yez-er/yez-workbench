export const KEY='yez.workbench.v1';
export const cats={work:'正职工作',life:'生活',reading:'阅读',fitness:'健身',media:'副业',finance:'财务'};
export const annual=['work','reading','fitness','media'];
export const uid=()=>globalThis.crypto?.randomUUID?.()||Date.now().toString(36)+Math.random().toString(36).slice(2);
export const dateKey=(d=new Date())=>`${d.getFullYear()}-${String(d.getMonth()+1).padStart(2,'0')}-${String(d.getDate()).padStart(2,'0')}`;
export const today=()=>dateKey();
export const parseDate=s=>new Date(`${s}T12:00:00`);
export const addDays=(s,n)=>{let d=parseDate(s);d.setDate(d.getDate()+n);return dateKey(d)};
export const days=(a,b)=>Math.round((parseDate(b)-parseDate(a))/86400000);
export const weekStart=(s=today())=>{let d=parseDate(s);return addDays(s,-((d.getDay()+6)%7))};
export const money=n=>Number(n||0).toLocaleString('zh-CN',{style:'currency',currency:'CNY',minimumFractionDigits:2});
export const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
export const fresh=()=>({version:1,tasks:[],books:[],readingLogs:[],finance:[],fitnessLogs:[],mediaSessions:[],notes:{},settings:{remind:1,readingDays:3,mediaGoal:3,feedUrls:'https://www.chinanews.com.cn/rss/china.xml',feedProxy:'/api/rss'},notified:{}});
export function validate(o){if(!o||o.version!==1)throw Error('不支持的数据版本');const base=fresh();for(const k of ['tasks','books','readingLogs','finance','fitnessLogs','mediaSessions']){if(!Array.isArray(o[k])||o[k].some(r=>!r||typeof r!=='object'||typeof r.id!=='string'))throw Error('数据格式不正确：'+k)}return {...base,...o,settings:{...base.settings,...o.settings},notes:o.notes||{},notified:o.notified||{}}}
export function load(){try{const raw=localStorage.getItem(KEY);return raw?validate(JSON.parse(raw)):fresh()}catch(e){console.error(e);return fresh()}}
export function save(s){localStorage.setItem(KEY,JSON.stringify(s))}
export function occurrence(t,now=today()){if(!t.repeat||!t.date)return t.date||'';let y=Number(now.slice(0,4)),m=Number(t.date.slice(5,7)),d=Number(t.date.slice(8,10));const at=y=>dateKey(new Date(y,m-1,Math.min(d,new Date(y,m,0).getDate()),12));y=Math.max(y,Number(t.date.slice(0,4)));let key=at(y);if(key<now||t.lastDone===key)key=at(y+1);return key}
export const actionKey=t=>t.actionId||t.id+'-legacy';
export const timeLabel=t=>t.time?`${t.time}${t.endTime?'–'+(t.endDate&&t.endDate!==(t.due||t.date)?t.endDate+' ':'')+t.endTime:''}`:'';
export const pendingSteps=t=>[...(t.next?.trim()?[{id:actionKey(t),text:t.next,due:t.date||'',time:t.time||'',endTime:t.endTime||'',endDate:t.endDate||'',remind:t.remind??1}]:[]),...(Array.isArray(t.queuedActions)?t.queuedActions:[])];
export const historySteps=t=>Array.isArray(t.actionHistory)?t.actionHistory:[];
export function unified(s,includeInactive=false){let a=[];for(const t of s.tasks){if(t.category==='media'){const active=!t.done&&(!t.mediaState||t.mediaState==='active');const project=(h,done)=>({...t,kind:'task',title:t.title+' · '+h.text,actionLabel:true,actionId:h.id,due:h.due,date:h.due,time:h.time||'',endTime:h.endTime||'',endDate:h.endDate||'',remind:h.remind,done,completedAt:h.completedAt||''});if(active||includeInactive)a.push(...pendingSteps(t).map(h=>project(h,false)));a.push(...historySteps(t).map(h=>project(h,true)));continue}let due=occurrence(t);a.push({...t,kind:'task',due,endDate:t.repeat&&t.endDate&&t.date?addDays(due,days(t.date,t.endDate)):t.endDate,done:t.repeat?false:!!t.done});}for(const b of s.books){a.push({id:b.id,kind:'book',category:'reading',title:'读完《'+b.title+'》',date:b.deadline,due:b.deadline,time:b.time||'',endTime:b.endTime||'',endDate:b.endDate||'',done:b.status==='已读完',completedAt:b.completedAt||'',year:b.year,remind:b.remind,priority:'普通',notes:b.note||''})}return a}
export function status(t){if(t.done)return ['已完成','green'];if(!t.due)return ['无期限',''];const d=days(today(),t.due);return d<0?['逾期 '+(-d)+' 天','red']:d===0?['今天','amber']:d<=Number(t.remind??1)?['剩 '+d+' 天','amber']:['剩 '+d+' 天','']}
// Open items first; chronological deadlines. Completed history newest first.
const dueKey=t=>t.due||t.deadline||t.date||'';
const cmpDeadline=(a,b)=>(dueKey(a)||'9999').localeCompare(dueKey(b)||'9999')||(a.time||'').localeCompare(b.time||'');
const historyTime=t=>{let v=Date.parse(t.completedAt||dueKey(t)||'');return Number.isFinite(v)?v:-Infinity};
export const sortTasks=(a)=>[...a].sort((a,b)=>Number(!!a.done)-Number(!!b.done)||(a.done&&b.done?(historyTime(b)-historyTime(a)||-cmpDeadline(a,b)):cmpDeadline(a,b))||(a.priority==='重要'?-1:1)-(b.priority==='重要'?-1:1));
export function readPlan(b,logs){const pages=logs.filter(l=>l.bookId===b.id).reduce((a,l)=>a+Number(l.pages||0),Number(b.initial||0));const left=Math.max(0,Number(b.pages||0)-pages);const weeks=Math.max(1,Math.ceil((days(today(),b.deadline||addDays(today(),42))+1)/7));const per=Math.max(1,Number(b.perWeek||3));return {pages,left,weeks,per,perSession:Math.ceil(left/(weeks*per)),progress:b.pages?Math.min(100,Math.round(pages/b.pages*100)):0}}
export function financeTotals(s){const r={cash:0,stock:0,bank:0,debt:0};for(const x of s.finance)if(x.type in r)r[x.type]+=Number(x.amount)||0;return {...r,assets:r.cash+r.stock+r.bank,net:r.cash+r.stock+r.bank-r.debt}}
export function download(name,data,type='text/plain;charset=utf-8'){const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([data],{type}));a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(a.href),3000)}
export function safeUrl(s){try{let u=new URL(s);return ['http:','https:'].includes(u.protocol)?u.href:''}catch{return ''}}
