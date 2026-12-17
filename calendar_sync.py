"""Calendar projection and opt-in native sync. No external dependencies."""
import json, hashlib, datetime as dt, os, subprocess, sys, threading, time, re, tempfile, shutil, fcntl
from pathlib import Path
from zoneinfo import ZoneInfo
ROOT=Path(__file__).resolve().parent
DATA=ROOT/'data'; CFG=DATA/'calendar-config.json'; LOG=DATA/'calendar-sync.json'
APP=ROOT/'calendar-agent-v2.app'
HELPER=APP/'Contents/MacOS/CalendarHelper'
REQUESTS=DATA/'calendar-requests'
LOCK=threading.RLock(); UTC=dt.timezone.utc

def read(p,default):
    return json.loads(p.read_text(encoding='utf-8')) if p.exists() else default

def write(p,obj):
    p.parent.mkdir(mode=0o700,exist_ok=True); tmp=p.with_suffix('.tmp')
    fd=os.open(str(tmp),os.O_WRONLY|os.O_CREAT|os.O_TRUNC,0o600)
    with os.fdopen(fd,'w',encoding='utf-8') as f:
        json.dump(obj,f,ensure_ascii=False,indent=2);f.flush();os.fsync(f.fileno())
    os.replace(tmp,p)

def action_id(t):return t.get('actionId') or t['id']+'-legacy'
def pending(t):
    a=[]
    if str(t.get('next') or '').strip():a.append(dict(id=action_id(t),text=t['next'],due=t.get('date'),time=t.get('time'),endTime=t.get('endTime'),endDate=t.get('endDate'),remind=t.get('remind',1)))
    return a+list(t.get('queuedActions') or [])

def zone_for(s):
    name=s.get('settings',{}).get('calendarZone') or 'Asia/Shanghai'
    try:return ZoneInfo(name)
    except Exception:raise ValueError('无效或不可用的 IANA 时区：'+str(name))

def localize(day,clock,zone):
    if not re.fullmatch(r'\d{2}:\d{2}',clock):raise ValueError('时间格式错误：'+str(clock))
    naive=dt.datetime.combine(day,dt.time.fromisoformat(clock));value=naive.replace(tzinfo=zone)
    if value.astimezone(UTC).astimezone(zone).replace(tzinfo=None)!=naive:raise ValueError('此时间因夏令时不存在：'+str(naive))
    if naive.replace(tzinfo=zone,fold=1).utcoffset()!=value.utcoffset():raise ValueError('此时间因夏令时重复，无法唯一定位：'+str(naive))
    return value

def date_value(s):
    if not isinstance(s,str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}',s):raise ValueError('日期格式错误：'+str(s))
    return dt.date.fromisoformat(s)

def events(s,now=None,repeat_from=None):
    zone=zone_for(s);now=now or dt.datetime.now(zone).date(); repeat_from=repeat_from or now.year
    out=[]; ids=set()
    def add(key,title,cat,r,day,done=False):
        if not day:return
        day=date_value(day);start_time=r.get('time') or '';end_time=r.get('endTime') or '';end_day=r.get('endDate') or ''
        if (end_time or end_day) and not start_time:raise ValueError('缺少开始时间：'+title)
        if end_day and not end_time:raise ValueError('缺少结束时间：'+title)
        if start_time:
            start=localize(day,start_time,zone);end=localize(date_value(end_day) if end_day else day,end_time,zone) if end_time else start.astimezone(UTC)+dt.timedelta(minutes=30)
            if end.astimezone(UTC)<=start.astimezone(UTC):raise ValueError('结束必须晚于开始：'+title)
            start_iso=start.astimezone(UTC).isoformat();end_iso=end.astimezone(UTC).isoformat()
        else:start_iso=day.isoformat();end_iso=(day+dt.timedelta(days=1)).isoformat()
        identity=hashlib.sha256(key.encode()).hexdigest()
        if identity in ids:raise ValueError('重复事项身份编号：'+title)
        ids.add(identity)
        remind=int(r.get('remind',s.get('settings',{}).get('remind',1)) or 0)
        if not 0<=remind<=365:raise ValueError('提醒天数超出范围：'+title)
        label=title
        out.append(dict(id=identity,category=cat or 'other',title=('✓ '+label) if done else label,start=start_iso,end=end_iso,allDay=not bool(start_time),zone=str(zone),remind=None if done else remind,done=bool(done),description='来源：yez的工作台'))
    for t in s['tasks']:
        cat=t.get('category','');title=str(t.get('title','待办'));key='task:'+t['id']
        if cat=='media':
            def action_title(h):
                name=str(h.get('text') or '行动').strip()
                project=str(t.get('title') or '').strip()
                return project+' · '+name if project else name
            for h in t.get('actionHistory') or []:add('action:'+t['id']+':'+h['id'],action_title(h),cat,h,h.get('due'),True)
            if not t.get('done') and t.get('mediaState') not in ('idea','paused','done'):
                for h in pending(t):add('action:'+t['id']+':'+h['id'],action_title(h),cat,h,h.get('due'),bool(t.get('done')))
        elif t.get('repeat') and t.get('date'):
            day=date_value(t['date']);done=set(t.get('completedDates') or [])|({t['lastDone']} if t.get('lastDone') else set())
            occurrences={d[:4]:d for d in sorted(done)}
            for y in range(max(day.year,repeat_from),max(day.year,now.year+2)+1):
                try:v=day.replace(year=y)
                except ValueError:v=dt.date(y,2,28)
                occurrences.setdefault(str(y),v.isoformat())
            for d in sorted(occurrences.values()):
                # Explicit occurrences allow each year to retain its own completed state.
                r=dict(t)
                if t.get('endDate'):
                    r['endDate']=(date_value(d)+(date_value(t['endDate'])-day)).isoformat()
                add(key+':'+d[:4],title,cat,r,d,d in done)
        else:add(key,title,cat,t,t.get('date'),bool(t.get('done')))
    for b in s['books']:add('book:'+b['id'],'读完《'+str(b.get('title',''))+'》','reading',b,b.get('deadline'),b.get('status')=='已读完')
    return sorted(out,key=lambda e:(e['start'],e['id']))

def escape(s):return str(s).replace('\\','\\\\').replace('\r\n','\n').replace('\r','\n').replace('\n','\\n').replace(';','\\;').replace(',','\\,')
def fold(line):
    result=[];buf='';limit=75
    for c in line:
        if len((buf+c).encode('utf-8'))>limit:result.append(buf);buf=' ';limit=75
        buf+=c
    return '\r\n'.join(result+[buf])
def ics(s):
    stamp=dt.datetime.now(UTC).strftime('%Y%m%dT%H%M%SZ');zone=zone_for(s)
    lines=['BEGIN:VCALENDAR','VERSION:2.0','PRODID:-//yez//Workbench 2.0//ZH-CN','CALSCALE:GREGORIAN','METHOD:PUBLISH','X-WR-CALNAME:yez的工作台','X-WR-TIMEZONE:'+str(zone)]
    for e in events(s):
        lines+=['BEGIN:VEVENT','UID:'+e['id']+'@yez-workbench','DTSTAMP:'+stamp,'SUMMARY:'+escape(e['title']),'DESCRIPTION:'+escape(e['description'])]
        for k,field in [('DTSTART','start'),('DTEND','end')]:
            lines.append(k+';VALUE=DATE:'+e[field].replace('-','') if e['allDay'] else k+':'+dt.datetime.fromisoformat(e[field]).astimezone(UTC).strftime('%Y%m%dT%H%M%SZ'))
        if e['remind'] is not None:lines+=['BEGIN:VALARM','ACTION:DISPLAY','TRIGGER:'+('-P%dD'%e['remind'] if e['remind'] else 'PT0S'),'DESCRIPTION:'+escape(e['title']),'END:VALARM']
        lines+=['END:VEVENT']
    return '\r\n'.join(fold(x) for x in lines+['END:VCALENDAR'])+'\r\n'

def helper(payload, colored=False):
    """Send a private on-disk request to an independently running GUI-session app.
    A resident app claims each request once. A timed-out/uncertain write is never replayed.
    """
    app = ROOT/'calendar-agent-v32.app' if colored else APP
    executable = app/'Contents/MacOS/CalendarHelper'
    requests = DATA/'calendar-requests-v32' if colored else REQUESTS
    if sys.platform!='darwin' or not executable.is_file():raise RuntimeError('请在主 Mac 运行 calendar_setup.py 安装并授权 日历助手')
    requests.mkdir(mode=0o700,parents=True,exist_ok=True);os.chmod(requests,0o700)
    with (requests/'lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        for old in requests.glob('req-*'):
            if not old.is_dir():continue
            if (old/'response.json').is_file():shutil.rmtree(old)
            else:raise RuntimeError('上次日历助手未确认完成；为防止重复写入，暂停新请求。请按 README 核对日历并归档未完成请求。')
        folder=Path(tempfile.mkdtemp(prefix='req-',dir=requests))
        request=folder/'request.json';response=folder/'response.json'
        write(request,{**payload,'protocol':2})
        try:
            # No -n, -W, or direct executable: reuse the authorized GUI app in this login session.
            cmd=['/usr/bin/open']
            if payload.get('mode')!='list':cmd.append('-g')
            cmd+=['-a',str(app)]
            try:
                proc=subprocess.run(cmd,text=True,capture_output=True,timeout=15)
            except subprocess.TimeoutExpired as exc:
                (folder/'cancel').touch(mode=0o600)
                raise RuntimeError('无法启动日历助手（超时）；请在 Finder 双击 日历助手应用 并按 README 检查。') from exc
            if proc.returncode:
                (folder/'cancel').touch(mode=0o600)
                raise RuntimeError('无法打开独立日历助手：'+proc.stderr[-500:])
            deadline=time.monotonic()+150
            while not response.is_file() and time.monotonic()<deadline:time.sleep(.25)
            if not response.is_file():
                (folder/'cancel').touch(mode=0o600)
                raise RuntimeError('日历助手未响应（超时）；已请求取消，暂不重试写入。检查授权弹窗和 README。')
            r=read(response,{})
            if r.get('protocol')!=2:raise RuntimeError('日历助手协议版本不符，请运行 V2.0 配置脚本。')
            if r.get('error'):raise RuntimeError(r['error'])
            return r
        finally:
            if response.is_file():shutil.rmtree(folder)


def status():
    cfg=read(CFG,{}); log=read(LOG,{})
    return {'colorMode':bool(cfg.get('categoryCalendars')),'enabled':bool(cfg.get('enabled') and (cfg.get('agentReady') and cfg.get('agentProtocol')==2) and not cfg.get('autoPending') and log.get('lastSuccess')),'configured':bool(cfg.get('calendarId') and (cfg.get('agentReady') and cfg.get('agentProtocol')==2)),'lastSuccess':log.get('lastSuccess'),'lastAttempt':log.get('lastAttempt'),'error':log.get('error'),'history':log.get('history',[]),'message':('已连接分色助手，首次手动同步后启用自动同步' if cfg.get('categoryCalendars') else '已绑定独立日历助手，首次手动同步成功后启用自动同步') if cfg.get('calendarId') and (cfg.get('agentReady') and cfg.get('agentProtocol')==2) else '请在主 Mac 运行 calendar_setup.py 授权 V2.0 日历助手；原绑定保留。'}

def sync(state,mode,revision=None,allow_empty=False):
    with (DATA/'calendar-transition.lock').open('a') as transition:
        fcntl.flock(transition,fcntl.LOCK_EX)
        if mode=='apply' and not allow_empty and read(CFG,{}).get('autoPending'):
            raise RuntimeError('请先在工作台手动同步一次。')
        return sync_locked(state,mode,revision,allow_empty)

def sync_locked(state,mode,revision=None,allow_empty=False):
    with LOCK:
        cfg=read(CFG,{});log=read(LOG,{})
        if not cfg.get('calendarId') or not cfg.get('owner') or not (cfg.get('agentReady') and cfg.get('agentProtocol')==2):raise RuntimeError('未绑定独立日历，请先运行 calendar_setup.py')
        if state is None:raise RuntimeError('主数据未初始化；不执行任何日历修改')
        now=dt.datetime.now().astimezone().isoformat()
        if mode=='apply':log['lastAttempt']=now;write(LOG,log)
        try:
            desired=events(state,repeat_from=cfg.get('repeatFromYear'))
            if mode=='apply' and not desired and log.get('manifest') and not allow_empty:raise RuntimeError('待同步事项为空。自动同步不清空专属日历；请在本机预览并手动确认同步。')
            bindings = cfg.get('categoryCalendars')
            if bindings is not None and (not isinstance(bindings,dict) or set(bindings) != {'life','fitness','media','work','reading','finance'}):
                raise RuntimeError('分色日历绑定异常，请重新运行分色设置。')
            r=helper({'categoryCalendars':bindings,'mode':mode,'calendarId':cfg['calendarId'],'owner':cfg['owner'],'events':desired,'manifest':log.get('manifest',{}),'years':log.get('years',[])},colored=bool(bindings))
            if mode=='apply':
                log.update(lastSuccess=now,lastAttempt=now,error=None,manifest=r['manifest'],years=r['years'],revision=revision)
                log['history']=([{'time':now,'counts':{k:len(v) for k,v in r['changes'].items()}}]+log.get('history',[]))[:30];write(LOG,log)
                if cfg.get('autoPending'):cfg['autoPending']=False;write(CFG,cfg)
            return {**status(),'changes':r.get('changes',{}),'message':'本机日历同步完成（iCloud 上传由系统处理）' if mode=='apply' else '预览实际日历差异，未修改日历'}
        except Exception as e:
            if mode=='apply':log['error']=str(e);write(LOG,log)
            raise

def auto_due():
    cfg=read(CFG,{});log=read(LOG,{})
    if not(cfg.get('enabled') and (cfg.get('agentReady') and cfg.get('agentProtocol')==2) and not cfg.get('autoPending') and log.get('lastSuccess')):return False
    last=log.get('lastAttempt') or log['lastSuccess']
    return (dt.datetime.now(UTC)-dt.datetime.fromisoformat(last)).total_seconds()>=1800
