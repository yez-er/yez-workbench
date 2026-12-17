"""Application-level screen lock. Not encryption of synchronized business records."""
import hashlib, hmac, secrets, time, threading, json, os
from pathlib import Path
CONFIG=Path(__file__).resolve().parent/'data'/'finance-lock.json'
LOCK=threading.RLock(); ATTEMPTS={}; ROUNDS=600000

def read():
    if not CONFIG.exists():return None
    v=json.loads(CONFIG.read_text(encoding='utf-8'))
    if v.get('version')!=1 or v.get('rounds')!=ROUNDS or len(bytes.fromhex(v['salt']))!=16 or len(bytes.fromhex(v['digest']))!=32:raise ValueError('财务密码配置损坏，请检查原配置文件；不会自动解锁')
    return v

def status():
    with LOCK:
        v=read();return {'configured':v is not None,'allowLan':bool(v and v.get('allowLan'))}

def derive(password,salt):
    if not isinstance(password,str) or len(password)>128:raise ValueError('密码格式无效')
    return hashlib.pbkdf2_hmac('sha256',password.encode('utf-8'),salt,ROUNDS).hex()

def write(v):
    CONFIG.parent.mkdir(mode=0o700,exist_ok=True)
    tmp=CONFIG.with_suffix('.tmp');fd=os.open(str(tmp),os.O_WRONLY|os.O_CREAT|os.O_TRUNC,0o600)
    with os.fdopen(fd,'w',encoding='utf-8') as f:
        json.dump(v,f);f.flush();os.fsync(f.fileno())
    os.replace(tmp,CONFIG)

def check(v,password,ip):
    now=time.monotonic();recent=[t for t in ATTEMPTS.get(ip,[]) if now-t<60];ATTEMPTS[ip]=recent
    if len(recent)>=5:raise ValueError('尝试次数过多，请 60 秒后重试')
    if not hmac.compare_digest(derive(password,bytes.fromhex(v['salt'])),v['digest']):
        recent.append(now);raise ValueError('财务密码错误')
    ATTEMPTS.pop(ip,None)

def verify(password,ip,local):
    with LOCK:
        v=read()
        if not v:raise ValueError('请先在主 Mac 设置财务密码')
        if not local and not v.get('allowLan'):raise ValueError('财务密码默认仅允许主 Mac 本机验证；可在主 Mac 设置中授权可信局域网访问')
        check(v,password,ip);return {'ok':True}

def configure(password,old,allow_lan,ip,local):
    with LOCK:
        if not local:raise ValueError('仅主 Mac 本机可以设置或修改财务密码')
        v=read()
        if v:check(v,old,ip)
        if not isinstance(password,str) or not 8<=len(password)<=128 or not password.strip():raise ValueError('新密码须为 8–128 个字符')
        salt=secrets.token_bytes(16)
        write({'version':1,'rounds':ROUNDS,'salt':salt.hex(),'digest':derive(password,salt),'allowLan':allow_lan is True})
        return status()
