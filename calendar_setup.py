#!/usr/bin/env python3
"""Run once in foreground on the main Mac; never select a personal calendar automatically."""
import sys,subprocess,plistlib,uuid,datetime,os
from pathlib import Path
import calendar_sync as c
if sys.platform!='darwin':sys.exit('仅 macOS 支持原生日历同步。')
if '--disable' in sys.argv:
    cfg=c.read(c.CFG,{});cfg['enabled']=False;c.write(c.CFG,cfg);sys.exit('已关闭自动同步；日历内容保留。')
root=c.ROOT; helper=c.HELPER; cfg=c.read(c.CFG,{})
if not helper.exists() or not (c.APP/'Contents/Info.plist').is_file() or '--rebuild' in sys.argv:
    helper.parent.mkdir(parents=True,exist_ok=True)
    info={'CFBundleIdentifier':'local.yez.workbench.calendar.agent','CFBundleName':'yez日历助手','CFBundleDisplayName':'yez日历助手','CFBundleExecutable':'CalendarHelper','CFBundlePackageType':'APPL','CFBundleVersion':'143','CFBundleShortVersionString':'1.4.3','NSCalendarsUsageDescription':'同步 yez 工作台的专属日历。','NSCalendarsFullAccessUsageDescription':'核对并新增、修改、去重工作台专属日历事件。','LSUIElement':True}
    with (helper.parent.parent/'Info.plist').open('wb') as f:plistlib.dump(info,f)
    subprocess.run(['xcrun','swiftc','-swift-version','5','-framework','EventKit','-framework','AppKit',str(root/'CalendarHelper.swift'),'-o',str(helper)],check=True)
    subprocess.run(['codesign','--force','--sign','-',str(c.APP)],check=True)
print('新版日历助手将通过 macOS 独立应用启动，请在日历授权弹窗中选择完全访问。')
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
cfg.update(calendarId=selected['id'],owner=cfg.get('owner') or uuid.uuid4().hex,repeatFromYear=cfg.get('repeatFromYear') or datetime.date.today().year,enabled=True,agentReady=True,autoPending=True);c.write(c.CFG,cfg)
print('配置已保存。请回工作台预览，再手动同步一次。成功后每30分钟自动同步。')
