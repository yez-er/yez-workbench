#!/usr/bin/env python3
"""Install per-user macOS LaunchAgent; no sudo required."""
import os,sys,plistlib,subprocess,shutil
from pathlib import Path
ROOT=Path(__file__).resolve().parent
LABEL='local.yez.workbench'; DOMAIN=f'gui/{os.getuid()}'
AGENT=Path.home()/'Library/LaunchAgents'/f'{LABEL}.plist'
if sys.platform!='darwin':sys.exit('此脚本仅支持 macOS。')
if '--remove' in sys.argv:
    subprocess.run(['launchctl','bootout',f'{DOMAIN}/{LABEL}'],capture_output=True);AGENT.unlink(missing_ok=True);sys.exit('已移除登录启动项，数据保留。')
if '--lan' in sys.argv: print('局域网模式使用 HTTP 明文及密码认证。仅在公司 IT 允许、可信隔离网络使用；禁止端口转发。')
if subprocess.run(['lsof','-nP','-iTCP:8765','-sTCP:LISTEN'],capture_output=True).returncode==0:
    print('8765 端口正在使用。若为旧版前台服务器，请 Ctrl+C 停止；若为旧后台服务，请先运行本脚本 --remove。');sys.exit(1)
AGENT.parent.mkdir(parents=True,exist_ok=True);(ROOT/'data').mkdir(mode=0o700,exist_ok=True);os.chmod(ROOT/'data',0o700)
args=[sys.executable,'-u',str(ROOT/'server.py'),'--no-browser']+(['--lan'] if '--lan' in sys.argv else [])
obj={'Label':LABEL,'ProgramArguments':args,'WorkingDirectory':str(ROOT),'RunAtLoad':True,'KeepAlive':True,'ThrottleInterval':10,'StandardOutPath':str(ROOT/'data/server.log'),'StandardErrorPath':str(ROOT/'data/server.log')}
subprocess.run(['launchctl','bootout',f'{DOMAIN}/{LABEL}'],capture_output=True)
with AGENT.open('wb') as f:plistlib.dump(obj,f)
subprocess.run(['launchctl','bootstrap',DOMAIN,str(AGENT)],check=True)
print('已配置登录后自启动和异常自动恢复。打开 http://127.0.0.1:8765/ 检查服务。日志：'+str(ROOT/'data/server.log'))
subprocess.run(['open','http://127.0.0.1:8765/'])
