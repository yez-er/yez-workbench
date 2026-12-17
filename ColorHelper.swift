import Foundation
import EventKit
import AppKit
import Darwin

struct Spec: Decodable { let category: String; let id: String; let title: String; let start: String; let end: String; let allDay: Bool; let zone: String; let remind: Int?; let done: Bool; let description: String }
struct Manifest: Codable { let identifier: String; let year: Int }
struct Payload: Decodable { let categoryCalendars: [String:String]?; let mode: String; let calendarId: String?; let owner: String?; let events: [Spec]?; let manifest: [String:Manifest]?; let years: [Int]? }
struct Failure: Error, LocalizedError { let message: String; var errorDescription: String? { message }; init(_ s:String){message=s} }
let root = Bundle.main.bundleURL.deletingLastPathComponent().standardizedFileURL
let requests = root.appendingPathComponent("data/calendar-requests-v32", isDirectory: true)
var requestURL: URL? = nil
func validRequest() throws -> URL {
    let bundle=Bundle.main.bundleURL.deletingLastPathComponent().standardizedFileURL
    guard let u=requestURL, u.lastPathComponent=="request.json", u.deletingLastPathComponent().lastPathComponent.hasPrefix("req-"), u.deletingLastPathComponent().deletingLastPathComponent().path==bundle.appendingPathComponent("data/calendar-requests-v32").path else {throw Failure("无效本地请求路径")}
    return u
}
func checkRequest() throws {
    let u=try validRequest()
    if FileManager.default.fileExists(atPath:u.deletingLastPathComponent().appendingPathComponent("cancel").path){throw Failure("请求已取消")}
}
func output(_ object: [String:Any]) throws {
    var result=object; result["protocol"]=2
    let data=try JSONSerialization.data(withJSONObject:result,options:[.sortedKeys])
    let u=try validRequest()
    try data.write(to:u.deletingLastPathComponent().appendingPathComponent("response.json"),options:.atomic)
}
func permission(_ store: EKEventStore, _ ask: Bool) throws {
    func allowed() -> Bool {
        let a = EKEventStore.authorizationStatus(for: .event)
        if #available(macOS 14.0, *) { return a == .fullAccess }
        return a == .authorized
    }
    if allowed() { return }
    guard ask else { throw Failure("未获得完整日历访问权限，请重新运行 Apple 分色设置 并检查系统隐私设置") }
    var finished = false; var granted = false; var problem: Error?
    let handler: (Bool, Error?) -> Void = { ok, error in DispatchQueue.main.async { granted = ok; problem = error; finished = true } }
    if #available(macOS 14.0, *) { store.requestFullAccessToEvents(completion: handler) } else { store.requestAccess(to: .event, completion: handler) }
    let until = Date().addingTimeInterval(105)
    while !finished && Date() < until { _ = RunLoop.current.run(mode: .default, before: Date().addingTimeInterval(0.1)) }
    if !granted { throw Failure(problem?.localizedDescription ?? "未获得完整日历访问授权") }
}
func parse(_ value:String, _ all:Bool) throws -> Date {
    if all { let f=DateFormatter(); f.locale=Locale(identifier:"en_US_POSIX"); f.calendar=Calendar(identifier:.gregorian); f.timeZone=TimeZone.current; f.dateFormat="yyyy-MM-dd"; if let d=f.date(from:value){return d} }
    else { let f=ISO8601DateFormatter(); if let d=f.date(from:value){return d} }
    throw Failure("无效日程日期：\(value)")
}
func main() throws {
    try checkRequest()
    guard let u=requestURL else{throw Failure("缺少本地请求")}
    let data=try Data(contentsOf:u)
    guard let envelope=try JSONSerialization.jsonObject(with:data) as? [String:Any], envelope["protocol"] as? Int == 2 else {throw Failure("日历请求协议不符")}
    let p=try JSONDecoder().decode(Payload.self,from:data)
    let store=EKEventStore()
    _ = NSApplication.shared
    if p.mode == "list" || p.mode == "setup" { NSApp.activate(ignoringOtherApps:true) }
    try permission(store, p.mode == "list" || p.mode == "setup")
    try checkRequest()
    if p.mode == "list" {
        try output(["calendars":store.calendars(for:.event).filter{$0.allowsContentModifications}.map{["id":$0.calendarIdentifier,"title":$0.title,"source":$0.source.title,"type":String($0.source.sourceType.rawValue)]}]);return
    }
    guard let cid = p.calendarId, let owner = p.owner, !owner.isEmpty,
          let cal = store.calendar(withIdentifier: cid), cal.title == "yez的工作台",
          cal.allowsContentModifications, let source = cal.source as EKSource? else {
        throw Failure("请先检查原专属日历的名称、权限与账号")
    }
    let palette: [(String,String,Int)] = [
        ("work","正职工作",0x4C87BA), ("media","副业",0xD39A48),
        ("reading","阅读",0x92684F), ("life","生活",0xCD796B),
        ("fitness","健身",0x769750), ("finance","财务",0x328B83)
    ]
    let setup = p.mode == "setup"
    var targets: [String:EKCalendar] = [:]
    var created = false
    guard source.sourceType != .local else {
        throw Failure("原专属日历仅保存在 Mac 上。请核对 iCloud 日历绑定。")
    }
    let writable = store.calendars(for: .event).filter { $0.source.sourceIdentifier == source.sourceIdentifier }
    for (key, label, hex) in palette {
        let name = "yez · " + label
        if let id = p.categoryCalendars?[key] {
            guard let bound = writable.first(where: { $0.calendarIdentifier == id }),
                  bound.title == name, bound.allowsContentModifications else {
                throw Failure("分色日历不可用，请检查账号、名称和权限：" + name)
            }
            targets[key] = bound
        } else if setup {
            guard !writable.contains(where: { $0.title == name }) else {
                throw Failure("已存在同名日历，未自动绑定。请先在日历中核对并重命名冲突项：" + name)
            }
            let dest = EKCalendar(for: .event, eventStore: store)
            dest.source = source
            dest.title = name
            dest.color = NSColor(srgbRed: CGFloat((hex >> 16) & 255)/255,
                                 green: CGFloat((hex >> 8) & 255)/255,
                                 blue: CGFloat(hex & 255)/255, alpha: 1)
            try store.saveCalendar(dest, commit: false)
            targets[key] = dest
            created = true
        } else {
            throw Failure("分色日历配置不完整")
        }
    }
    if setup {
        try checkRequest()
        if created { try store.commit() }
        let ids = targets.mapValues { $0.calendarIdentifier }
        try output(["categoryCalendars":ids])
        return
    }
    guard ["preview","apply"].contains(p.mode), let specs=p.events else { throw Failure("缺少工作台日程") }
    let calendars = [cal] + Array(targets.values)
    let allowed = Set(calendars.map { $0.calendarIdentifier })
    func destination(_ spec:Spec) -> EKCalendar { return targets[spec.category] ?? cal }
    let ownerPrefix="yez-workbench://\(owner)/"
    func identity(_ e:EKEvent)->String? { guard allowed.contains(e.calendar.calendarIdentifier), let u=e.url?.absoluteString, u.hasPrefix(ownerPrefix) else{return nil}; let id=String(u.dropFirst(ownerPrefix.count)); return id.range(of:"^[a-f0-9]{64}$",options:.regularExpression) != nil ? id:nil }
    var greg=Calendar(identifier:.gregorian);greg.timeZone=TimeZone.current
    var years=Set(p.years ?? []); var dates:[String:(Date,Date)]=[:];var want:[String:Spec]=[:]
    for s in specs { guard want[s.id]==nil, s.id.range(of:"^[a-f0-9]{64}$",options:.regularExpression) != nil else{throw Failure("重复或非法身份编号")};let a=try parse(s.start,s.allDay),b=try parse(s.end,s.allDay);guard b>a else{throw Failure("无效时段")};want[s.id]=s;dates[s.id]=(a,b);years.insert(greg.component(.year,from:a));years.insert(greg.component(.year,from:b)) }
    for x in (p.manifest ?? [:]).values {years.insert(x.year)}
    guard years.count<=120, years.allSatisfy({1900...2201 ~= $0}) else {throw Failure("扫描年份超出安全范围")}
    var found:[String:[EKEvent]]=[:];var seen=Set<String>()
    func collect(_ e:EKEvent){guard let id=identity(e),let eid=e.eventIdentifier,!seen.contains(eid) else{return};seen.insert(eid);found[id,default:[]].append(e)}
    for y in years { guard let a=greg.date(from:DateComponents(year:y,month:1,day:1)),let b=greg.date(from:DateComponents(year:y+1,month:1,day:1)) else{continue};let pred=store.predicateForEvents(withStart:a,end:b,calendars:calendars);for e in store.events(matching:pred){collect(e)} }
    for (id,m) in (p.manifest ?? [:]) {if let e=store.event(withIdentifier:m.identifier){guard identity(e)==id else{throw Failure("已有同步事件的身份标记或所属日历被修改，请在 Apple 日历核对后再同步；不会自动创建重复事件")};collect(e)}}
    // Never modify recurring series created manually; our annual events are individual occurrences.
    for list in found.values {if list.contains(where:{$0.hasRecurrenceRules}){throw Failure("发现带工作台标记的循环系列，请手动检查后重试")}}
    var changes:[String:[String]]=["add":[],"update":[],"remove":[],"same":[]];var result:[String:Manifest]=[:];var kept:[String:EKEvent]=[:]
    func matches(_ e:EKEvent,_ s:Spec,_ a:Date,_ b:Date)->Bool {
        let offsets=(e.alarms ?? []).map{$0.relativeOffset};let expected=s.remind.map{[-Double($0)*86400]} ?? []
        return e.calendar.calendarIdentifier == destination(s).calendarIdentifier && e.title==s.title && e.isAllDay==s.allDay && abs(e.startDate.timeIntervalSince(a))<1 && abs(e.endDate.timeIntervalSince(b))<1 && (e.notes ?? "")==s.description && offsets==expected && (s.allDay || e.timeZone?.identifier==s.zone)
    }
    func describe(_ s:Spec)->String {
        let prefix = "[" + destination(s).title + "] "
        if s.allDay { return prefix + "\(s.title) · \(s.start) 全天" }
        let f=DateFormatter();f.locale=Locale(identifier:"zh_CN");f.timeZone=TimeZone(identifier:s.zone);f.dateFormat="yyyy-MM-dd HH:mm"
        if let (a,b)=dates[s.id] {return prefix + "\(s.title) · \(f.string(from:a)) → \(f.string(from:b)) [\(s.zone)]"}
        return s.title
    }
    func describeExisting(_ e:EKEvent)->String {
        let f=DateFormatter();f.locale=Locale(identifier:"zh_CN");f.timeZone=e.timeZone ?? TimeZone.current;f.dateFormat=e.isAllDay ? "yyyy-MM-dd":"yyyy-MM-dd HH:mm"
        return (e.title ?? "")+" · "+f.string(from:e.startDate)+(e.isAllDay ? " 全天":" → "+f.string(from:e.endDate))
    }
    // Build complete plan before staging modifications. Keep a deterministic matching event.
    var saves:[(EKEvent,Spec,Date,Date)]=[];var removals:[EKEvent]=[]
    for id in want.keys.sorted() { let s=want[id]!;let (a,b)=dates[id]!;let existing=found[id] ?? [];let e=existing.first(where:{matches($0,s,a,b)}) ?? existing.sorted{($0.eventIdentifier ?? "")<($1.eventIdentifier ?? "")}.first
        if let e=e {if matches(e,s,a,b){changes["same"]!.append(describe(s))}else{changes["update"]!.append(describeExisting(e)+" ⇒ "+describe(s));saves.append((e,s,a,b))};kept[id]=e;for extra in existing where extra.eventIdentifier != e.eventIdentifier {changes["remove"]!.append("重复："+describeExisting(extra));removals.append(extra)}}
        else {let new=EKEvent(eventStore:store);kept[id]=new;changes["add"]!.append(describe(s));saves.append((new,s,a,b))}
    }
    for (id,list) in found where want[id]==nil {for e in list {changes["remove"]!.append(describeExisting(e));removals.append(e)}}
    if p.mode=="apply" {
        try checkRequest()
        for (e,s,a,b) in saves {e.calendar=destination(s);e.title=s.title;e.isAllDay=s.allDay;e.timeZone=s.allDay ? nil:TimeZone(identifier:s.zone);e.startDate=a;e.endDate=b;e.notes=s.description;e.url=URL(string:ownerPrefix+s.id);e.alarms=s.remind.map{[EKAlarm(relativeOffset:-Double($0)*86400)]} ?? [];try store.save(e,span:.thisEvent,commit:false)}
        for e in removals {guard identity(e) != nil else{throw Failure("所有权校验失败，停止")};try store.remove(e,span:.thisEvent,commit:false)}
        try checkRequest();try store.commit()
        for (id,e) in kept {guard let eid=e.eventIdentifier else{throw Failure("同步后未取得事件编号，请重试")};result[id]=Manifest(identifier:eid,year:greg.component(.year,from:e.startDate))}
    }
    let manifest=try JSONSerialization.jsonObject(with:JSONEncoder().encode(result));try output(["changes":changes,"manifest":manifest,"years":years.sorted()])
}
// This is a real accessory application, launched by Launch Services (or Finder).
// A single GUI-session process serves requests without inheriting Terminal's TCC context.
try FileManager.default.createDirectory(at: requests, withIntermediateDirectories:true, attributes:[.posixPermissions:0o700])
let lockPath=requests.appendingPathComponent("agent-v2.lock").path
let lockFD=Darwin.open(lockPath,O_CREAT|O_RDWR|O_EXLOCK|O_NONBLOCK,mode_t(0o600))
guard lockFD >= 0 else {exit(0)}
let app=NSApplication.shared
app.setActivationPolicy(.accessory)
var busy=false
func poll() {
    if busy {return}
    busy=true;defer{busy=false}
    let fm=FileManager.default
    guard let dirs=try? fm.contentsOfDirectory(at:requests,includingPropertiesForKeys:[.isDirectoryKey,.isSymbolicLinkKey]) else{return}
    for dir in dirs.sorted(by:{$0.path<$1.path}) {
        guard dir.lastPathComponent.hasPrefix("req-"), let values=try? dir.resourceValues(forKeys:[.isDirectoryKey,.isSymbolicLinkKey]), values.isDirectory==true, values.isSymbolicLink != true else{continue}
        let request=dir.appendingPathComponent("request.json"), response=dir.appendingPathComponent("response.json"), claim=dir.appendingPathComponent("claimed-v2")
        guard fm.fileExists(atPath:request.path), !fm.fileExists(atPath:response.path), !fm.fileExists(atPath:claim.path) else{continue}
        // Ignore requests from pre-V2.0 (including after a source rollback).
        guard let bytes=try? Data(contentsOf:request), let envelope=(try? JSONSerialization.jsonObject(with:bytes)) as? [String:Any], envelope["protocol"] as? Int == 2 else{continue}
        // Claim before permission or EventKit writes. Never replay an interrupted claim.
        guard fm.createFile(atPath:claim.path,contents:Data(),attributes:[.posixPermissions:0o600]) else{continue}
        requestURL=request
        do {try main()} catch {try? output(["error":error.localizedDescription])}
        requestURL=nil
    }
}
let timer=Timer(timeInterval:0.5,repeats:true){_ in poll()}
RunLoop.main.add(timer,forMode:.common)
app.run()

