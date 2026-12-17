/* V3.1: pure training history and arithmetic helpers. No network or automatic writes. */
import {esc,addDays,dateKey,weekStart,today,parseDate} from './store.js?v=3.0.1';
export const BODY_PARTS=['胸','背','肩','腿','臀','手臂','核心','全身','有氧','拉伸','其他'];
export const PROTEIN_DEFAULTS={trainTarget:85,restTarget:85,trainKcal:2000,restKcal:1850,proteinPer100:83.3,kcalPer100:412,scoop:30,verified:false};
export const PROTEIN_PREFIX='fitness-protein:';
export const validDate=v=>typeof v==='string'&&/^(19|20|21)\d{2}-\d{2}-\d{2}$/.test(v)&&Number.isFinite(+parseDate(v))&&dateKey(parseDate(v))===v;
export const fmt=(n,d=1)=>Number(n.toFixed(d)).toLocaleString('zh-CN',{maximumFractionDigits:d});
export function parseParts(value){return [...new Set((Array.isArray(value)?value:String(value||'').split(/[,，、;；\s/]+/)).map(x=>String(x).trim()).filter(Boolean))].slice(0,12).map(x=>x.slice(0,12));}
export function partsFor(log){
 if(Array.isArray(log.bodyParts))return {parts:parseParts(log.bodyParts),inferred:false};
 const text=String(log.title||'')+'\n'+String(log.note||'');
 const rules=[['胸',/(练胸|胸肌|胸部|胸训练|训练胸)/],['背',/(练背|背肌|背部|背训练|训练背)/],['肩',/(练肩|肩部|肩训练|三角肌)/],['腿',/(练腿|腿部|腿训练|股四头|腘绳肌)/],['臀',/(练臀|臀部|臀肌|臀训练)/],['手臂',/(练臂|手臂|肱二头|肱三头)/],['核心',/(核心训练|腹肌|练腹)/],['全身',/(全身训练|全身力量)/],['有氧',/(有氧|跑步|骑行|游泳|椭圆机)/],['拉伸',/(拉伸|柔韧)/]];
 const parts=rules.filter(([,re])=>re.test(text)).map(([name])=>name);
 return {parts,inferred:parts.length>0};
}
export function periodBounds(mode,anchor){
 if(!validDate(anchor))throw Error('日期无效');
 if(mode==='week'){const start=weekStart(anchor);return {start,end:addDays(start,6),label:start+' — '+addDays(start,6)};}
 if(mode==='month'){const first=anchor.slice(0,7)+'-01',d=parseDate(first);return {start:first,end:dateKey(new Date(d.getFullYear(),d.getMonth()+1,0,12)),label:d.getFullYear()+' 年 '+(d.getMonth()+1)+' 月'};}
 if(mode==='year')return {start:anchor.slice(0,4)+'-01-01',end:anchor.slice(0,4)+'-12-31',label:anchor.slice(0,4)+' 年'};
 return {start:'1900-01-01',end:'2199-12-31',label:'全部历史'};
}
export function shiftAnchor(mode,anchor,offset){
 const d=parseDate(anchor);
 if(mode==='week')return addDays(anchor,offset*7);
 if(mode==='month')return dateKey(new Date(d.getFullYear(),d.getMonth()+offset,1,12));
 return dateKey(new Date(d.getFullYear()+offset,0,1,12));
}
export function historyModel(logs,mode,anchor,part='all'){
 const range=periodBounds(mode,anchor);
 const valid=logs.filter(x=>validDate(x.date));
 const filtered=valid.filter(x=>x.date>=range.start&&x.date<=range.end&&(part==='all'||(partsFor(x).parts.length?partsFor(x).parts:['未标注']).includes(part))).sort((a,b)=>b.date.localeCompare(a.date)||String(a.id).localeCompare(String(b.id)));
 const byDay=new Map();
 for(const log of filtered){
  if(!byDay.has(log.date))byDay.set(log.date,[]);
  byDay.get(log.date).push(log);
 }
 const parts=new Map();
 for(const [date,entries] of byDay){
  const dayParts=new Set(entries.flatMap(x=>partsFor(x).parts.length?partsFor(x).parts:['未标注']));
  for(const name of dayParts)parts.set(name,(parts.get(name)||0)+1);
 }
 return {...range,logs:filtered,byDay,days:byDay.size,sessions:filtered.length,minutes:filtered.reduce((n,x)=>n+(Number.isFinite(+x.duration)&&+x.duration>0?+x.duration:0),0),parts:[...parts].sort((a,b)=>b[1]-a[1]),invalid:logs.length-valid.length,years:[...new Set(valid.map(x=>x.date.slice(0,4)))].sort().reverse()};
}
const btn=(action,label,id='',cls='',extra='')=>'<button type="button" data-action="'+action+'" data-id="'+esc(id)+'" class="'+cls+'" '+extra+'>'+label+'</button>';
const tag=(text,cls='')=>'<span class="tag '+cls+'">'+esc(text)+'</span>';
export function partsMarkup(log){
 const p=partsFor(log);
 return p.parts.length?p.parts.map(x=>tag((p.inferred?'识别：':'')+x,'fitness-part')).join(' '):tag('部位未标注');
}
function summaryCards(m){
 return '<div class="metrics fit-stats">'+[['训练天数',m.days+' 天','同一天多条日志只计 1 天'],['训练日志',m.sessions+' 条','按实际日志，不把预约当实训'],['累计时长',fmt(m.minutes/60)+' 小时',m.minutes+' 分钟 · 仅已填写时长'],['覆盖部位',m.parts.filter(([name])=>name!=='未标注').length+' 类','可点日历查看每次练了什么']].map(([label,value,hint])=>'<div class="metric"><div class="metriclabel">'+label+'</div><div class="number">'+value+'</div><small>'+hint+'</small></div>').join('')+'</div>';
}
function dayButton(d,m,anchor,selected){
 const entries=m.byDay.get(d)||[],parts=[...new Set(entries.flatMap(x=>partsFor(x).parts.length?partsFor(x).parts:['未标注']))];
 const inferred=entries.some(x=>partsFor(x).inferred);
 const label=d+' · '+(entries.length?entries.length+' 条训练日志 · '+parts.join('、')+(inferred?'（含待确认识别）':''):'无训练日志');
 return btn('fit-day','<span class="fit-day-num">'+Number(d.slice(-2))+'</span>'+(entries.length?'<span class="fit-day-parts">'+parts.map(esc).join(' / ')+'</span><small>'+entries.length+' 条'+(inferred?' · 识别':'')+'</small>':'<span class="fit-day-empty">—</span>'),d,'fit-calendar-day '+(entries.length?'has-training ':'')+(d===today()?'is-today ':'')+(d===selected?'is-selected ':'')+(d.slice(0,7)!==anchor.slice(0,7)?'outside':''),'aria-label="'+esc(label)+'" aria-pressed="'+(d===selected)+'"');
}
function monthGrid(m,anchor,selected,mini=false){
 const first=anchor.slice(0,7)+'-01',start=weekStart(first),bounds=periodBounds('month',anchor);
 const last=addDays(weekStart(bounds.end),6);
 const cells=[];
 for(let d=start;d<=last;d=addDays(d,1)){
  if(mini){
   if(d.slice(0,7)!==anchor.slice(0,7)){cells.push('<span></span>');continue;}
   const es=m.byDay.get(d)||[],parts=[...new Set(es.flatMap(x=>partsFor(x).parts.length?partsFor(x).parts:['未标注']))];
   cells.push(btn('fit-day',String(Number(d.slice(-2))),d,'fit-mini-day '+(es.length?'trained':'')+(d===selected?' is-selected':''),'aria-label="'+esc(d+' · '+(es.length?parts.join('、'):'无训练日志'))+'"'));
  }else if(d.slice(0,7)!==anchor.slice(0,7))cells.push('<span class="fit-calendar-gap" aria-hidden="true"></span>');
  else cells.push(dayButton(d,m,anchor,selected));
 }
 return '<div class="'+(mini?'fit-mini-calendar':'fit-calendar')+'">'+['一','二','三','四','五','六','日'].map(x=>'<span class="fit-weekday">'+x+'</span>').join('')+cells.join('')+'</div>';
}
function yearView(m,anchor,selected){
 const y=anchor.slice(0,4);
 return '<div class="fit-year-grid">'+Array.from({length:12},(_,i)=>{
  const ym=y+'-'+String(i+1).padStart(2,'0');
  const ds=[...m.byDay].filter(([date])=>date.startsWith(ym));
  const pts=[...new Set(ds.flatMap(([,es])=>es.flatMap(l=>partsFor(l).parts)))];
  return '<section class="fit-month-card"><div class="cardhead">'+btn('fit-month',(i+1)+' 月',ym+'-01','fit-month-link')+'<span class="muted">'+ds.length+' 天</span></div>'+monthGrid(m,ym+'-01',selected,true)+'<p class="hint">'+(pts.length?pts.map(esc).join(' / '):'—')+'</p></section>';
 }).join('')+'</div>';
}
export function renderHistory(logs,ui){
 const m=historyModel(logs,ui.mode,ui.anchor,ui.part);
 const allParts=[...new Set([...BODY_PARTS,...logs.flatMap(x=>partsFor(x).parts),'未标注'])];
 const nav='<div class="fit-toolbar"><div class="filters fit-mode" aria-label="训练历史视图">'+[['week','周'],['month','月'],['year','年'],['all','全部']].map(([v,n])=>btn('fit-mode',n,v,ui.mode===v?'active':'','aria-pressed="'+(ui.mode===v)+'"')).join('')+'</div><label class="field fit-filter">部位<select id="fit-part">'+[['all','全部部位'],...allParts.map(x=>[x,x])].map(([v,n])=>'<option value="'+esc(v)+'" '+(ui.part===v?'selected':'')+'>'+esc(n)+'</option>').join('')+'</select></label><label class="field fit-filter">定位日期<input type="date" id="fit-anchor" value="'+esc(ui.anchor)+'"></label></div>';
 const range='<div class="fit-period"><div class="actions">'+(ui.mode!=='all'?btn('fit-prev','‹ 上一'+({week:'周',month:'月',year:'年'})[ui.mode])+btn('fit-next','下一'+({week:'周',month:'月',year:'年'})[ui.mode]+' ›'):'')+'</div><h3>'+esc(m.label)+'</h3>'+btn('fit-now','回到本期','','small')+'</div>';
 let calendar='';
 if(ui.mode==='week'){const start=m.start;calendar='<div class="fit-calendar fit-week-view">'+['一','二','三','四','五','六','日'].map(x=>'<span class="fit-weekday">周'+x+'</span>').join('')+Array.from({length:7},(_,i)=>dayButton(addDays(start,i),m,ui.anchor,ui.day)).join('')+'</div>';}
 else if(ui.mode==='month')calendar=monthGrid(m,ui.anchor,ui.day);
 else if(ui.mode==='year')calendar=yearView(m,ui.anchor,ui.day);
 else calendar='<div class="fit-all-years">'+m.years.map(y=>{const rows=m.logs.filter(x=>x.date.startsWith(y));return '<section class="fit-year-summary"><div><h3>'+y+' 年</h3><p>'+new Set(rows.map(x=>x.date)).size+' 个训练日 · '+rows.length+' 条日志</p></div>'+btn('fit-year','查看全年',y,'small')+'</section>';}).join('')+'</div>';
 const parts=m.parts.length?'<div class="fit-part-summary"><span class="muted">部位训练天数</span>'+m.parts.map(([name,n])=>tag(name+' '+n+' 天','fitness-part')).join(' ')+'</div>':'';
 const details=renderDay(logs,ui.day,ui.part);
 const issues=m.invalid?'<details><summary>'+m.invalid+' 条旧日志日期需修正（不计入统计）</summary>'+logs.filter(x=>!validDate(x.date)).map(x=>'<div class="fit-day-entry"><span>'+esc(x.title||'未命名')+' · '+esc(x.date||'无日期')+'</span>'+btn('edit-fitness-log','修正日期',x.id,'small')+'</div>').join('')+'</details>':'';
 return '<section class="card fit-history" id="fit-history"><div class="cardhead"><div><div class="eyebrow">TRAINING HISTORY</div><h2>训练历史总览</h2></div>'+tag('累计 '+historyModel(logs,'all',ui.anchor).days+' 个训练日','green')+'</div><p class="hint">按训练日期统计全部历史，不受页面顶部“年度视图”限制。未记录不等于没训练；点选日期查看部位与日志。</p>'+nav+range+summaryCards(m)+calendar+parts+details+issues+'<p class="hint">多部位可同时计入，部位天数不能相加当作总训练天数。旧文稿中识别出的部位带“识别”字样，请编辑日志确认。</p></section>';
}
export function renderDay(logs,date,part='all'){
 if(!validDate(date))return '';
 const entries=logs.filter(x=>x.date===date&&(part==='all'||(partsFor(x).parts.length?partsFor(x).parts:['未标注']).includes(part)));
 return '<section class="fit-day-detail" aria-label="选中日期训练"><div class="cardhead"><h3>'+esc(date)+' · '+entries.length+' 条训练日志</h3>'+btn('fit-log-new','＋ 补录当天训练',date,'small')+'</div>'+entries.map(l=>'<article class="fit-day-entry"><div><strong>'+esc(l.title||'训练记录')+'</strong><div class="taskmeta">'+partsMarkup(l)+(l.duration?tag(l.duration+' 分钟'):'')+'</div></div>'+btn('edit-fitness-log','查看 / 编辑',l.id,'small')+'</article>').join('')+(!entries.length?'<p class="hint">该日没有符合当前部位筛选的训练日志，可补录已有训练。</p>':'')+'</section>';
}
function finite(value,name,min=0,max=1000,empty=false){
 if(empty&&(value===''||value==null))return null;
 const n=Number(value);
 if(value===''||value==null||!Number.isFinite(n)||n<min||n>max)throw Error(name+'须在 '+min+'–'+max+' 之间');
 return n;
}
export function validateProteinConfig(raw={}){
 const c={...PROTEIN_DEFAULTS,...raw};
 for(const k of ['trainTarget','restTarget'])c[k]=finite(c[k],'蛋白质目标',1,500);
 for(const k of ['trainKcal','restKcal']){
  c[k]=finite(c[k],'热量目标',1200,6000,true);
 }
 c.proteinPer100=finite(c.proteinPer100,'每 100g 粉的蛋白质',.1,100);
 c.kcalPer100=finite(c.kcalPer100,'每 100g 粉的热量',1,1000);
 c.scoop=finite(c.scoop,'每勺粉重',1,200);
 c.verified=c.verified===true;
 return c;
}
export function proteinConfig(settings){try{return validateProteinConfig(settings.fitnessProtein||PROTEIN_DEFAULTS)}catch{return {...PROTEIN_DEFAULTS}}}
export function calculateProtein(draft){
 const cfg=validateProteinConfig(draft.config);
 const food=finite(draft.food,'食物蛋白质',0,1000);
 const actual=finite(draft.actual,'实际蛋白粉重量',0,1000);
 const dayType=draft.dayType==='rest'?'rest':'train',target=cfg[dayType==='train'?'trainTarget':'restTarget'];
 const gap=Math.max(0,target-food),powder=gap*100/cfg.proteinPer100, scoops=powder/cfg.scoop,kcal=powder*cfg.kcalPer100/100,actualProtein=actual*cfg.proteinPer100/100,total=food+actualProtein,remaining=Math.max(0,target-total);
 return {target,food,gap,powder,scoops,kcal,actual,actualProtein,total,remaining,calorieTarget:cfg[dayType==='train'?'trainKcal':'restKcal'],cfg};
}
export function readProteinDay(notes,date,settings){
 const raw=notes[PROTEIN_PREFIX+date];
 if(raw!=null){
  try{
   const v=JSON.parse(raw);
   if(v.version!==1||v.date!==date)throw Error('记录格式异常');
   const draft={...v,config:validateProteinConfig(v.config)};
   calculateProtein(draft);return {...draft,loaded:true,sourceRaw:raw};
  }catch{throw Error('该日营养记录无法读取，请先导出 JSON 备份；不会覆盖原记录。');}
 }
 return {version:1,date,dayType:'train',food:0,actual:0,note:'',config:proteinConfig(settings),loaded:false};
}
export function proteinDays(notes){
 return Object.entries(notes).filter(([k])=>k.startsWith(PROTEIN_PREFIX)).flatMap(([k,raw])=>{try{const d=JSON.parse(raw);if(!validDate(d.date)||k!==PROTEIN_PREFIX+d.date||d.version!==1)return [];return [{...d,math:calculateProtein(d)}];}catch{return [];}}).sort((a,b)=>b.date.localeCompare(a.date));
}
export function renderProteinResult(draft){
 let m;
 try{m=calculateProtein(draft)}catch(e){return '<p class="notice">'+esc(e.message)+'</p>'}
 const foodPct=Math.min(100,m.food/m.target*100),actualPct=Math.min(100-foodPct,m.actualProtein/m.target*100);
 return '<div class="protein-meter" role="img" aria-label="食物 '+fmt(m.food)+'g，实际补充 '+fmt(m.actualProtein)+'g，目标 '+fmt(m.target)+'g"><i style="width:'+foodPct+'%"></i><b style="width:'+actualPct+'%"></b></div><div class="protein-legend"><span>食物 '+fmt(m.food)+'g</span><span>实际粉补充 '+fmt(m.actualProtein)+'g</span><span>未达目标 '+fmt(m.remaining)+'g</span></div><div class="protein-results">'+[['食物以外的目标差额',fmt(m.gap)+' g'],['若用蛋白粉补足',fmt(m.powder)+' g'],[fmt(m.cfg.scoop)+'g / 勺换算',fmt(m.scoops,2)+' 勺'],['对应蛋白粉热量',fmt(m.kcal,0)+' kcal']].map(([label,value])=>'<div><small>'+label+'</small><strong>'+value+'</strong></div>').join('')+'</div><div class="protein-actual-total"><span>当日已摄入蛋白质合计</span><strong>'+fmt(m.total)+' / '+fmt(m.target)+' g</strong></div><p class="hint">“若用蛋白粉补足”为换算结果，不会自动当作已经喝下。实际合计 = 食物蛋白质 + 你填写的实际粉量 × 蛋白质含量。</p>';
}
export function renderProtein(draft,notes){
 const config=validateProteinConfig(draft.config),m={target:config[draft.dayType==='rest'?'restTarget':'trainTarget'],calorieTarget:config[draft.dayType==='rest'?'restKcal':'trainKcal'],food:Math.max(0,Number(draft.food)||0)},recent=proteinDays(notes).slice(0,7);
 return '<section class="card protein-card" id="protein-card"><div class="cardhead"><div><div class="eyebrow">DAILY PROTEIN</div><h2>每日蛋白质与蛋白粉计算器</h2></div>'+btn('protein-config','目标 / 营养标签','','small')+'</div><div class="protein-top"><label class="field">记录日期<input type="date" id="protein-date" value="'+esc(draft.date)+'" max="'+today()+'"></label><div class="filters protein-modes">'+[['train','训练日'],['rest','非训练日']].map(([v,n])=>btn('protein-mode',n,v,draft.dayType===v?'active':'','aria-pressed="'+(draft.dayType===v)+'"')).join('')+'</div><div class="protein-targets"><div><small>蛋白质目标</small><strong>'+fmt(m.target)+' g</strong></div><div><small>热量目标（仅展示）</small><strong>'+(m.calorieTarget==null?'未设置':fmt(m.calorieTarget,0)+' kcal')+'</strong></div></div></div><div class="protein-status '+(draft.config.verified?'verified':'unverified')+'">'+(draft.config.verified?'使用你已确认的营养标签参数':'参考参数待核对：每 100g 粉约 83.3g 蛋白质、412kcal，每勺 30g；由截图结果推算，不是已核实标签。')+'</div><div class="fields"><label class="field">今天三餐 / 其他食物中的蛋白质（g）<input id="protein-food" type="number" value="'+esc(draft.food)+'" min="0" max="1000" step="0.1" inputmode="decimal"></label><label class="field">今天实际喝下的蛋白粉重量（g）<input id="protein-actual" type="number" value="'+esc(draft.actual)+'" min="0" max="1000" step="0.1" inputmode="decimal"></label></div><label class="field protein-slider-label" for="protein-slider">快速调整食物蛋白质 · 0–200g<input id="protein-slider" type="range" min="0" max="200" step="1" value="'+Math.min(200,m.food)+'"></label><div id="protein-result" aria-live="polite">'+renderProteinResult(draft)+'</div><label class="field">饮食备注（可选）<input type="text" id="protein-note" value="'+esc(draft.note||'')+'" maxlength="500" placeholder="例如：鸡蛋、牛奶、午餐"></label><div class="actions protein-save">'+btn('protein-save',draft.loaded?'保存该日更新':'保存当日记录','','primary')+btn('protein-reload','撤回未保存修改','','small')+btn('protein-use-current','采用当前默认参数','','small')+(draft.loaded?btn('protein-delete','删除该日记录','','small danger'):'')+'<span id="protein-draft-status" class="hint">'+(draft.loaded?'已载入保存记录（保留当时的目标与标签参数）':'尚未保存 · 输入即时计算')+'</span></div><details class="protein-history"><summary>每日蛋白质记录（共 '+proteinDays(notes).length+' 天）</summary>'+recent.map(d=>'<div class="protein-history-row"><div><strong>'+esc(d.date)+'</strong><small>'+ (d.dayType==='rest'?'非训练日':'训练日')+' · 已摄入 '+fmt(d.math.total)+'g / 目标 '+fmt(d.math.target)+'g · 实际粉量 '+fmt(d.actual)+'g</small></div>'+btn('protein-load','查看 / 编辑',d.date,'small')+'</div>').join('')+(proteinDays(notes).length>7?'<p class="hint">这里显示最近 7 条；可用上方日期框读取任意历史日期，所有已保存记录均保留并参与同步、备份和导出。</p>':'')+'</details><p class="hint">目标沿用截图，可自行修改。这里只按你设置的目标和产品参数做计算，不根据体重或健康状况推荐摄入量。</p></section>';
}
