#!/usr/bin/env python3
"""Run once in foreground on the main Mac; never select a personal calendar automatically."""
import sys,subprocess,plistlib,uuid,datetime,os,tempfile,shutil
from pathlib import Path
import calendar_sync as c
if sys.platform!='darwin':sys.exit('仅 macOS 支持原生日历同步。')
if '--disable' in sys.argv:
    cfg=c.read(c.CFG,{});cfg['enabled']=False;c.write(c.CFG,cfg);sys.exit('已关闭自动同步；日历内容保留。')
root=c.ROOT
app_path=root/'calendar-agent-v32.app'
helper=app_path/'Contents/MacOS/CalendarHelper'
cfg=c.read(c.CFG,{})
if not cfg.get('calendarId') or not cfg.get('owner') or cfg.get('agentProtocol')!=2:
    print('先连接 iCloud 中名为「yez的工作台」的专属日历。')
    subprocess.run([sys.executable,str(root/'calendar_setup.py')],check=True)
    cfg=c.read(c.CFG,{})
if not helper.exists() or not (app_path/'Contents/Info.plist').is_file():
    if app_path.exists():sys.exit('发现不完整的 V3.2 助手。请先确认该应用已退出，再将 calendar-agent-v32.app 移到其他位置后重试；不要删除 data。')
    with tempfile.TemporaryDirectory(prefix='.calendar-build-',dir=root) as tmp:
        app=Path(tmp)/app_path.name; binary=app/'Contents/MacOS/CalendarHelper';binary.parent.mkdir(parents=True)
        info={'CFBundleIdentifier':'local.yez.workbench.calendar.agent.v32','CFBundleName':'yez日历助手 V3.2','CFBundleDisplayName':'yez日历助手 V3.2','CFBundleExecutable':'CalendarHelper','CFBundlePackageType':'APPL','CFBundleInfoDictionaryVersion':'6.0','CFBundleVersion':'320','CFBundleShortVersionString':'3.2','NSCalendarsUsageDescription':'同步 yez 工作台的专属日历。','NSCalendarsFullAccessUsageDescription':'核对并新增、修改、去重工作台专属日历事件。','LSUIElement':True}
        with (app/'Contents/Info.plist').open('wb') as f:plistlib.dump(info,f)
        subprocess.run(['xcrun','swiftc','-swift-version','5','-framework','EventKit','-framework','AppKit',str(root/'ColorHelper.swift'),'-o',str(binary)],check=True)
        subprocess.run(['codesign','--force','--sign','-',str(app)],check=True)
        subprocess.run(['codesign','--verify','--strict',str(app)],check=True)
        os.rename(app,app_path)
print('将使用原专属日历所在账号，在其中建立正职工作、生活、副业、阅读、健身、财务六本日历。')
print('请选择完全访问。此步骤完成后，请回到统一待办，打开 Apple 日历同步中心，先预览再立即同步。')
with (c.DATA/'calendar-transition.lock').open('a') as lock:
    c.fcntl.flock(lock,c.fcntl.LOCK_EX)
    cfg=c.read(c.CFG,{})
    result=c.helper(dict(mode='setup',calendarId=cfg['calendarId'],owner=cfg['owner'],
                         categoryCalendars=cfg.get('categoryCalendars')),colored=True)
    ids=result['categoryCalendars']
    if len(set(ids.values()))!=6 or not all(ids.values()):
        sys.exit('未能确认全部日历编号，请核对 Mac 日历。')
    if not cfg.get('categoryCalendars'):
        c.write(c.DATA/'calendar-before-colors.json',cfg)
        cfg.update(categoryCalendars=ids,autoPending=True)
        c.write(c.CFG,cfg)
print('分色绑定完成。首次同步仍需在工作台手动执行。')
