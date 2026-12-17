#!/usr/bin/env python3
"""Run once in foreground on the main Mac; never select a personal calendar automatically."""
import sys,subprocess,plistlib,uuid,datetime,os,tempfile,shutil
from pathlib import Path
import calendar_sync as c
if sys.platform!='darwin':sys.exit('仅 macOS 支持原生日历同步。')
if '--disable' in sys.argv:
    cfg=c.read(c.CFG,{});cfg['enabled']=False;c.write(c.CFG,cfg);sys.exit('已关闭自动同步；日历内容保留。')
root=c.ROOT; helper=c.HELPER; cfg=c.read(c.CFG,{})
if '--rebuild' in sys.argv:
    sys.exit('请先在活动监视器退出 V2.0 日历助手，按 README 处理；不要覆盖正在运行的应用。')
if not helper.exists() or not (c.APP/'Contents/Info.plist').is_file():
    if c.APP.exists():sys.exit('发现不完整的 V2.0 助手。请先确认该应用已退出，再将 calendar-agent-v2.app 移到其他位置后重试；不要删除 data。')
    with tempfile.TemporaryDirectory(prefix='.calendar-build-',dir=root) as tmp:
        app=Path(tmp)/c.APP.name; binary=app/'Contents/MacOS/CalendarHelper';binary.parent.mkdir(parents=True)
        info={'CFBundleIdentifier':'local.yez.workbench.calendar.agent.v2','CFBundleName':'yez日历助手 V2.0','CFBundleDisplayName':'yez日历助手 V2.0','CFBundleExecutable':'CalendarHelper','CFBundlePackageType':'APPL','CFBundleInfoDictionaryVersion':'6.0','CFBundleVersion':'200','CFBundleShortVersionString':'2.0','NSCalendarsUsageDescription':'同步 yez 工作台的专属日历。','NSCalendarsFullAccessUsageDescription':'核对并新增、修改、去重工作台专属日历事件。','LSUIElement':True}
        with (app/'Contents/Info.plist').open('wb') as f:plistlib.dump(info,f)
        subprocess.run(['xcrun','swiftc','-swift-version','5','-framework','EventKit','-framework','AppKit',str(root/'CalendarHelper.swift'),'-o',str(binary)],check=True)
        subprocess.run(['codesign','--force','--sign','-',str(app)],check=True)
        subprocess.run(['codesign','--verify','--strict',str(app)],check=True)
        os.rename(app,c.APP)
print('V2.0 独立驻留助手将启动，请在系统弹窗中为「yez日历助手 V2.0」选择完全访问。')
print('请选择已有的 iCloud 专属日历「yez的工作台」；已有绑定无需新建，也不要删除此前已同步的事件。')
print('即将请求完整日历访问权限；请在系统弹窗中选择允许。')
calendars=c.helper({'mode':'list'})['calendars']; choices=[x for x in calendars if x['title']=='yez的工作台']
if not choices:sys.exit('未找到同名可写日历，请先创建，再运行本脚本。')
for i,x in enumerate(choices,1):print(i,x['source'],x['title'],x['id'])
try: n=int(input('请选择新建的 iCloud 专属日历编号（0取消）：')); selected=choices[n-1] if 1<=n<=len(choices) else None
except (ValueError,IndexError):selected=None
if not selected:sys.exit('已取消。')
if cfg.get('calendarId') and cfg['calendarId']!=selected['id']:sys.exit('已有绑定，不允许直接改绑；请先备份并联系维护者，避免双重同步。')
if input('确认继续使用原工作台专属日历（不删除已同步事件）？输入 y：' if cfg.get('calendarId') else '确认此日历为你专门创建、且旧导入事项已手动清理？输入 y：').strip().lower()!='y':sys.exit('已取消。')
cfg.update(calendarId=selected['id'],owner=cfg.get('owner') or uuid.uuid4().hex,repeatFromYear=cfg.get('repeatFromYear') or datetime.date.today().year,enabled=True,agentReady=True,agentProtocol=2,autoPending=True);c.write(c.CFG,cfg)
print('配置已保存。请回工作台预览，再手动同步一次。成功后每30分钟自动同步。')
