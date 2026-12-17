#!/usr/bin/env python3
"""User-level macOS LaunchAgent; do not manage an agent belonging to another installation."""
from pathlib import Path
import argparse, os, plistlib, socket, subprocess, sys, tempfile, time
from urllib.request import urlopen

ROOT=Path(__file__).resolve().parent
LABEL='local.yez.workbench'
DOMAIN=f'gui/{os.getuid()}'
SERVICE=f'{DOMAIN}/{LABEL}'
AGENT=Path.home()/'Library'/'LaunchAgents'/f'{LABEL}.plist'
PORT=8765

def launch(*args,check=False):
    return subprocess.run(['launchctl',*args],capture_output=True,text=True,check=check)

def belongs_to_root():
    if not AGENT.is_file():return False
    with AGENT.open('rb') as f:cfg=plistlib.load(f)
    return any(Path(a).expanduser().resolve()==ROOT/'server.py' for a in cfg.get('ProgramArguments',[]) if isinstance(a,str) and a.endswith('/server.py'))

def listening():
    with socket.socket() as s:
        s.settimeout(.4)
        return s.connect_ex(('127.0.0.1',PORT))==0

def bootout():
    if launch('print',SERVICE).returncode==0:
        if not belongs_to_root():raise RuntimeError('已存在其他目录的同名后台服务，未停止。请确认原安装目录。')
        result=launch('bootout',SERVICE)
        if result.returncode!=0 and launch('print',SERVICE).returncode==0:
            raise RuntimeError('无法停止原后台服务：'+result.stderr.strip())
        for _ in range(30):
            if not listening():break
            time.sleep(.2)

def health():
    try:
        with urlopen(f'http://127.0.0.1:{PORT}/api/health',timeout=1) as r:
            return r.status==200
    except OSError:return False

def main():
    p=argparse.ArgumentParser(description='工作台后台服务（默认仅本机）')
    p.add_argument('--lan',action='store_true',help='仅在公司 IT 许可的可信局域网中启用')
    mode=p.add_mutually_exclusive_group()
    mode.add_argument('--remove',action='store_true',help='停止并取消登录自启动（保留所有数据）')
    mode.add_argument('--status',action='store_true',help='查询后台服务')
    p.add_argument('--no-open',action='store_true',help='启动后不自动打开浏览器')
    a=p.parse_args()
    if sys.platform!='darwin':p.exit(1,'此脚本仅支持 macOS。\n')
    if sys.version_info<(3,9):p.exit(1,'需要 Python 3.9 或更高版本。\n')
    try:
        if a.status:
            print('登录启动项：'+('已配置' if AGENT.is_file() and belongs_to_root() else '未配置在此目录'))
            print('后台服务：'+('已加载' if launch('print',SERVICE).returncode==0 else '未加载'))
            print('本机 HTTP：'+('可访问' if health() else '暂未响应'));return
        if AGENT.exists() and not belongs_to_root():
            raise RuntimeError('同名启动项指向其他安装目录，为保护原服务，未修改。')
        if a.remove:
            bootout()
            if AGENT.exists():AGENT.unlink()
            print('已停止并移除登录自启动，个人数据保留。');return
        if a.lan:print('已明确选择局域网模式。HTTP 未加密，只能在公司 IT 许可的可信网络中使用。')
        # A loaded agent owned by this project can be restarted safely; never kill arbitrary port owners.
        bootout()
        if listening():raise RuntimeError('8765 端口被其他进程占用。若旧工作台在终端运行，请回原终端按 Control+C 后重试。')
        AGENT.parent.mkdir(parents=True,exist_ok=True)
        (ROOT/'data').mkdir(mode=0o700,exist_ok=True)
        os.chmod(ROOT/'data',0o700)
        args=[sys.executable,'-u',str(ROOT/'server.py'),'--no-browser']+(['--lan'] if a.lan else [])
        obj={'Label':LABEL,'ProgramArguments':args,'WorkingDirectory':str(ROOT),
             'RunAtLoad':True,'KeepAlive':True,'ThrottleInterval':10,
             'StandardOutPath':str(ROOT/'data/server.log'),'StandardErrorPath':str(ROOT/'data/server.log')}
        old=AGENT.read_bytes() if AGENT.exists() else None
        fd,tmp=tempfile.mkstemp(prefix='.yez-agent-',dir=AGENT.parent)
        try:
            with os.fdopen(fd,'wb') as f:plistlib.dump(obj,f);f.flush();os.fsync(f.fileno())
            os.replace(tmp,AGENT)
        finally:
            if os.path.exists(tmp):os.unlink(tmp)
        r=launch('bootstrap',DOMAIN,str(AGENT))
        if r.returncode!=0:
            if old is not None:AGENT.write_bytes(old)
            else:AGENT.unlink(missing_ok=True)
            raise RuntimeError('启动项未能加载：'+r.stderr.strip()+'。如受公司策略限制，请联系 IT。')
        for _ in range(25):
            if health():
                print('后台服务已启动；以后登录 Mac 时自动运行，关闭终端和浏览器不影响服务。')
                print('访问：http://127.0.0.1:8765/')
                if not a.no_open:subprocess.run(['open','http://127.0.0.1:8765/'],check=False)
                return
            time.sleep(.4)
        raise RuntimeError('启动项已加载，但 HTTP 未就绪。请检查 data/server.log（不要分享含密码的日志）。')
    except (RuntimeError,OSError,ValueError,plistlib.InvalidFileException) as err:p.exit(1,'后台操作停止：'+str(err)+'\n')
if __name__=='__main__':main()
