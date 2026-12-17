#!/usr/bin/env python3
"""Run once in foreground on the main Mac; never select a personal calendar automatically."""
import sys,subprocess,plistlib,uuid,datetime,os
from pathlib import Path
import calendar_sync as c
if sys.platform!='darwin':sys.exit('仅 macOS 支持原生日历同步。')
if '--disable' in sys.argv:
    cfg=c.read(c.CFG,{});cfg['enabled']=False;c.write(c.CFG,cfg);sys.exit('已关闭自动同步；日历内容保留。')
root=c.ROOT; helper=c.HELPER; cfg=c.read(c.CFG,{})
if not helper.exists() or '--rebuild' in sys.argv:
    helper.parent.mkdir(parents=True,exist_ok=True)
    info={'CFBundleIdentifier':'local.yez.workbench.calendar','CFBundleName':'yez Calendar Helper','CFBundleExecutable':'CalendarHelper','CFBundlePackageType':'APPL','CFBundleVersion':'1','NSCalendarsUsageDescription':'同步 yez 工作台的专属日历。','NSCalendarsFullAccessUsageDescription':'核对并新增、修改、去重工作台专属日历事件。','LSUIElement':True}
    with (helper.parent.parent/'Info.plist').open('wb') as f:plistlib.dump(info,f)
    subprocess.run(['xcrun','swiftc','-swift-version','5','-framework','EventKit','-framework','AppKit',str(root/'CalendarHelper.swift'),'-o',str(helper)],check=True)
    subprocess.run(['codesign','--force','--sign','-',str(root/'calendar-helper.app')],check=True)
print('请先在 Apple 日历的 iCloud 账户中新建独立日历，名称必须为「yez的工作台」。不要选现有个人日历。')
print('即将请求完整日历访问权限；请在系统弹窗中选择允许。')
calendars=c.helper({'mode':'list'})['calendars']; choices=[x for x in calendars if x['title']=='yez的工作台']
if not choices:sys.exit('未找到同名可写日历，请先创建，再运行本脚本。')
for i,x in enumerate(choices,1):print(i,x['source'],x['title'],x['id'])
try: n=int(input('请选择新建的 iCloud 专属日历编号（0取消）：')); selected=choices[n-1] if 1<=n<=len(choices) else None
except (ValueError,IndexError):selected=None
if not selected:sys.exit('已取消。')
if cfg.get('calendarId') and cfg['calendarId']!=selected['id']:sys.exit('已有绑定，不允许直接改绑；请先备份并联系维护者，避免双重同步。')
if input('确认此日历为你专门创建、且旧导入事项已手动清理？输入 y：').strip().lower()!='y':sys.exit('已取消。')
cfg.update(calendarId=selected['id'],owner=cfg.get('owner') or uuid.uuid4().hex,repeatFromYear=cfg.get('repeatFromYear') or datetime.date.today().year,enabled=True);c.write(c.CFG,cfg)
print('配置已保存。请回工作台预览，再手动同步一次。成功后每30分钟自动同步。')
