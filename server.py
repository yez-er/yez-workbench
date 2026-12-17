#!/usr/bin/env python3
"""Local-first workbench server. Python 3.9+, standard library only."""
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs, unquote
from urllib.request import Request, build_opener, HTTPRedirectHandler
from pathlib import Path
from datetime import datetime, date, timedelta
import ipaddress, socket, sys, os, webbrowser, threading, json, secrets, hmac, base64, subprocess, re
import calendar_sync as cal
import google_calendar
import finance_lock as finlock
ROOT=Path(__file__).resolve().parent
DATA=ROOT/'data'; BACKUPS=ROOT/'backups'; PORT=int(os.environ.get('YEZ_PORT','8765'))
LAN='--lan' in sys.argv or os.environ.get('YEZ_LAN')=='1'
MAX=2*1024*1024; LIMIT=30*1024*1024; LOCK=threading.RLock()
ARRAYS=('tasks','books','readingLogs','finance','fitnessLogs','mediaSessions')
DATA.mkdir(mode=0o700,exist_ok=True); BACKUPS.mkdir(mode=0o700,exist_ok=True)
def atomic(path,obj):
    tmp=path.with_suffix('.tmp'); fd=os.open(str(tmp),os.O_WRONLY|os.O_CREAT|os.O_TRUNC,0o600)
    with os.fdopen(fd,'w',encoding='utf-8') as f: json.dump(obj,f,ensure_ascii=False,indent=2); f.flush(); os.fsync(f.fileno())
    os.replace(tmp,path)
def read(path,default=None):
    if not path.exists(): return default
    return json.loads(path.read_text(encoding='utf-8'))
STATE=DATA/'state.json'; AUTH=DATA/'access.json'; NOTIFIED=DATA/'notifications.json'
if not AUTH.exists(): atomic(AUTH,{'password':secrets.token_urlsafe(18)})
PASSWORD=read(AUTH)['password']
def valid(s):
    if not isinstance(s,dict) or s.get('version')!=1: raise ValueError('Invalid data version')
    for k in ARRAYS:
        a=s.get(k); ids=[x.get('id') for x in a if isinstance(x,dict)] if isinstance(a,list) else []
        if not isinstance(a,list) or len(ids)!=len(a) or any(not isinstance(i,str) or not i for i in ids) or len(set(ids))!=len(ids): raise ValueError('Invalid '+k)
    for k in ('settings','notes','notified'):
        if not isinstance(s.get(k),dict): raise ValueError('Invalid '+k)
    return s
def snapshot(): return read(STATE,{'revision':0,'state':None,'updated':None})
def backup(day=None):
    with LOCK:
        st=snapshot()['state']; day=day or date.today().isoformat()
        if st is None:return
        p=BACKUPS/('yez-'+day+'.json')
        # Daily snapshot, first successful run of the day; refresh current day on writes.
        atomic(p,st)
        for old in sorted(BACKUPS.glob('yez-????-??-??.json'))[:-2]: old.unlink()
def due_date(t,now):
    d=t.get('date')
    if not d:return None
    dt=date.fromisoformat(d)
    if t.get('repeat'):
        y=max(now.year,dt.year)
        def at(y):
            try:return dt.replace(year=y)
            except ValueError:return date(y,2,28)
        dt=at(y)
        if dt<now or t.get('lastDone')==dt.isoformat():dt=at(y+1)
    return dt
def reminder_items(s,now):
    for t in s['tasks']:
        if t.get('done') and not t.get('repeat'):continue
        if t.get('category')=='media':
            if t.get('mediaState') in ('idea','paused','done'):continue
            for h in cal.pending(t):
                try:d=date.fromisoformat(h.get('due') or '')
                except (ValueError,TypeError):continue
                yield 'task',{**t,'id':h['id'],'title':str(t.get('title','副业'))+' · '+str(h.get('text','行动')),'remind':h.get('remind',1),'time':h.get('time'),'endTime':h.get('endTime')},d
            continue
        try:d=due_date(t,now)
        except (ValueError,TypeError):continue
        if d:yield 'task',t,d
    for b in s['books']:
        if b.get('status')=='已读完':continue
        try:d=date.fromisoformat(b.get('deadline',''))
        except (ValueError,TypeError):continue
        yield 'book',b,d

def notify(title,body):
    if sys.platform!='darwin':return False
    try:
        script='on run argv\n display notification (item 2 of argv) with title (item 1 of argv)\nend run'
        return subprocess.run(['osascript','-e',script,title,body],timeout=10,capture_output=True).returncode==0
    except Exception:return False

def reminders():
    with LOCK:
        s=snapshot()['state']
        if not s:return
        seen=read(NOTIFIED,{}) ; now=date.today(); changed=False
        for kind,t,d in reminder_items(s,now):
            delta=(d-now).days
            try:advance=int(t.get('remind',s['settings'].get('remind',1)))
            except (ValueError,TypeError):advance=1
            if delta>advance:continue
            key=f'{kind}:{t["id"]}:{d}:{"advance" if delta>0 else "due"}'
            if key not in seen and notify('yez的工作台',str(t.get('title','待办'))+(' · 还剩 '+str(delta)+' 天' if delta>0 else ' · 今天到期' if delta==0 else ' · 已逾期')+(' '+str(t.get('time'))+('–'+str(t['endTime']) if t.get('endTime') else '') if t.get('time') else '')):
                seen[key]=now.isoformat();changed=True
        if changed:atomic(NOTIFIED,seen)
def worker():
    while True:
        try:
            with LOCK:
                if not (BACKUPS/('yez-'+date.today().isoformat()+'.json')).exists():backup()
            reminders()
        except Exception as e:print('后台检查失败:',e,flush=True)
        threading.Event().wait(60)
def calendar_worker():
    while True:
        try:
            with cal.LOCK:
                if cal.auto_due():
                    with LOCK: st=snapshot()
                    cal.sync(st['state'],'apply',st['revision'])
        except Exception as e:print('日历自动同步失败:',e,flush=True)
        threading.Event().wait(30)
def check_url(url):
    p=urlparse(url)
    if p.scheme not in ('http','https') or not p.hostname or p.username or p.password or p.port not in (None,80,443):raise ValueError('Public HTTP(S) only')
    for info in socket.getaddrinfo(p.hostname,p.port or (443 if p.scheme=='https' else 80),type=socket.SOCK_STREAM):
        if not ipaddress.ip_address(info[4][0]).is_global:raise ValueError('Private or local network denied')
    return url
class Redirect(HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        check_url(newurl);return super().redirect_request(req,fp,code,msg,headers,newurl)
def lan_ips():
    ips=set()
    try:
        for x in socket.getaddrinfo(socket.gethostname(),None,socket.AF_INET):ips.add(x[4][0])
    except OSError:pass
    if sys.platform=='darwin':
        for iface in ('en0','en1','en2'):
            try:ips.add(subprocess.check_output(['ipconfig','getifaddr',iface],stderr=subprocess.DEVNULL,text=True).strip())
            except Exception:pass
    try:
        with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as sock:sock.connect(('192.0.2.1',80));ips.add(sock.getsockname()[0])
    except OSError:pass
    return sorted(i for i in ips if i and i!='127.0.0.1')
def private(ip):
    a=ipaddress.ip_address(ip);return a.is_loopback or any(a in ipaddress.ip_network(n) for n in ('10.0.0.0/8','172.16.0.0/12','192.168.0.0/16'))
class Handler(SimpleHTTPRequestHandler):
    def __init__(self,*a,**kw):super().__init__(*a,directory=str(ROOT),**kw)
    def end_headers(self):
        self.send_header('X-Content-Type-Options','nosniff');self.send_header('Referrer-Policy','no-referrer');self.send_header('Cache-Control','no-store');self.send_header('X-Frame-Options','DENY');super().end_headers()
    def json(self,obj,status=200):
        data=json.dumps(obj,ensure_ascii=False).encode();self.send_response(status);self.send_header('Content-Type','application/json; charset=utf-8');self.send_header('Content-Length',str(len(data)));self.end_headers();self.wfile.write(data)
    def authorized(self):
        host=self.headers.get('Host',''); name=host.split(':')[0]
        try:host_ok=name=='localhost' or private(name)
        except ValueError:host_ok=False
        if not host_ok or (self.headers.get('Origin') and self.headers['Origin']!='http://'+host):self.send_error(403);return False
        if self.headers.get('Sec-Fetch-Site')=='cross-site':self.send_error(403);return False
        ip=self.client_address[0]
        if ipaddress.ip_address(ip).is_loopback:return True
        if not LAN or not private(ip):self.send_error(403);return False
        expected='Basic '+base64.b64encode(('yez:'+PASSWORD).encode()).decode()
        if hmac.compare_digest(self.headers.get('Authorization',''),expected):return True
        self.send_response(401);self.send_header('WWW-Authenticate','Basic realm="yez workbench"');self.end_headers();return False
    def static_allowed(self):
        p=unquote(urlparse(self.path).path);parts=p.split('/')
        if '..' in parts or '\\' in p:return False
        if p in ('/','/index.html','/style.css','/favicon.ico'):return True
        return len(parts)>2 and parts[1] in ('js','vendor','assets') and (ROOT/p.lstrip('/')).is_file() and (ROOT/p.lstrip('/')).resolve().is_relative_to(ROOT/parts[1])
    def do_HEAD(self):
        if self.authorized():
            if self.static_allowed():super().do_HEAD()
            else:self.send_error(404)
    def do_GET(self):
        if not self.authorized():return
        p=urlparse(self.path)
        if p.path=='/api/finance-lock/status':
            try:self.json(finlock.status())
            except (ValueError,OSError,KeyError):self.json({'error':'财务锁配置不可读取；请在主 Mac 检查配置'},500)
        elif p.path=='/api/state':
            with LOCK:self.json(snapshot())
        elif p.path=='/api/health':
            with LOCK:
                st=snapshot();self.json({'revision':st['revision'],'updated':st['updated'],'backups':[x.name for x in sorted(BACKUPS.glob('yez-????-??-??.json'))],'lan':LAN,'addresses':[f'http://{i}:{PORT}/' for i in lan_ips()] if LAN else [],'macNotifications':sys.platform=='darwin'})
        elif p.path=='/api/rss':
            try:
                url=check_url(parse_qs(p.query).get('url',[''])[0]);
                with build_opener(Redirect()).open(Request(url,headers={'User-Agent':'yez-workbench/1.1'}),timeout=12) as r:data=r.read(MAX+1)
                if len(data)>MAX:raise ValueError('RSS exceeds 2 MB')
                self.send_response(200);self.send_header('Content-Type','application/xml');self.send_header('Content-Length',str(len(data)));self.end_headers();self.wfile.write(data)
            except Exception as e:self.send_error(502,'RSS fetch failed',str(e))
        elif self.static_allowed():super().do_GET()
        else:self.send_error(404)
    def do_POST(self):
        if not self.authorized():return
        if self.headers.get('Origin')!='http://'+self.headers.get('Host','') or self.headers.get('Content-Type','').split(';')[0]!='application/json':self.send_error(403);return
        if self.path.startswith('/api/finance-lock/'):
            try:
                n=int(self.headers.get('Content-Length','0'))
                if not 0<n<=4096:raise ValueError('请求格式错误')
                obj=json.loads(self.rfile.read(n));ip=self.client_address[0];local=ipaddress.ip_address(ip).is_loopback
                if self.path=='/api/finance-lock/verify':self.json(finlock.verify(obj.get('password'),ip,local));return
                if self.path=='/api/finance-lock/configure':self.json(finlock.configure(obj.get('password'),obj.get('old',''),obj.get('allowLan'),ip,local));return
                self.json({'error':'未知操作'},404);return
            except (ValueError,KeyError,TypeError,OSError) as e:self.json({'error':str(e)},400);return
        if self.path == '/api/calendar/google-import':
            if not ipaddress.ip_address(self.client_address[0]).is_loopback:
                self.json({'error': '请在运行工作台的 Mac 本机导入。'}, 403)
                return
            try:
                size = int(self.headers.get('Content-Length', 0))
                if not 0 < size <= LIMIT:
                    raise ValueError('请求大小无效')
                incoming = json.loads(self.rfile.read(size))
                with LOCK:
                    saved = snapshot()['state']
                if saved is None or saved != incoming.get('state'):
                    self.json({'error': '请等待工作台显示已同步后再导入。'}, 409)
                    return
                self.json(google_calendar.apply(saved))
            except (ValueError, KeyError, TypeError, RuntimeError, OSError) as exc:
                self.json({'error': str(exc)}, 400)
            return
        if self.path.startswith('/api/calendar/'):
            try:
                mode=self.path.rsplit('/',1)[-1]
                n=int(self.headers.get('Content-Length','0'))
                if not 0<n<=LIMIT:raise ValueError('请求过大或为空')
                obj=json.loads(self.rfile.read(n))
                if mode=='ics':
                    payload=cal.ics(valid(obj['state'])).encode('utf-8');self.send_response(200);self.send_header('Content-Type','text/calendar; charset=utf-8');self.send_header('Content-Length',str(len(payload)));self.end_headers();self.wfile.write(payload);return
                if not ipaddress.ip_address(self.client_address[0]).is_loopback:self.json({'error':'请在主 Mac 本机操作日历同步；远程设备可导出 ICS'},403);return
                if mode=='status':self.json(cal.status());return
                if mode not in ('preview','apply'):self.json({'error':'未知操作'},404);return
                with cal.LOCK:
                    with LOCK:st=snapshot()
                    if mode=='apply' and obj.get('state')!=st['state']:self.json({'error':'本机修改尚未全部同步到主数据，请关闭弹窗、等待同步完成后重试'},409);return
                    self.json(cal.sync(st['state'],mode,st['revision'],allow_empty=(mode=='apply')));return
            except (ValueError,KeyError,TypeError,RuntimeError,OSError,subprocess.SubprocessError) as e:self.json({'error':str(e)},400);return
        if self.path=='/api/notify-test':self.json({'ok':notify('yez的工作台','后台通知测试')});return
        if self.path!='/api/state':self.send_error(404);return
        try:
            n=int(self.headers.get('Content-Length','0'))
            if not 0<n<=LIMIT:raise ValueError('Request too large or empty')
            obj=json.loads(self.rfile.read(n));s=valid(obj['state'])
            with LOCK:
                cur=snapshot()
                if obj['revision']!=cur['revision']:self.json(cur,409);return
                if cur['state']==s:self.json(cur);return
                st={'revision':cur['revision']+1,'state':s,'updated':datetime.now().astimezone().isoformat()};atomic(STATE,st)
                try:backup()
                except OSError as e:print('备份失败:',e,flush=True)
                self.json(st)
        except (ValueError,KeyError,TypeError) as e:self.json({'error':str(e)},400)
        except OSError as e:self.json({'error':'服务器写入失败'},500)
if __name__=='__main__':
    httpd=ThreadingHTTPServer(('0.0.0.0' if LAN else '127.0.0.1',PORT),Handler)
    url=f'http://127.0.0.1:{PORT}/'; print('yez的工作台：'+url,flush=True)
    if LAN:print('局域网地址：'+', '.join(f'http://{i}:{PORT}/' for i in lan_ips())+'\n账号：yez  密码：'+PASSWORD+'\n仅限可信且获授权的局域网，HTTP 未加密。',flush=True)
    threading.Thread(target=worker,daemon=True).start()
    threading.Thread(target=calendar_worker,daemon=True).start()
    if '--no-browser' not in sys.argv:threading.Timer(.5,lambda:webbrowser.open(url)).start()
    try:httpd.serve_forever()
    except KeyboardInterrupt:pass
    finally:httpd.server_close()
