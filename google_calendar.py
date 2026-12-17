"""Manual Google Calendar export. Credentials are private to the local installation."""
import datetime as dt
import json
import threading
from urllib import error, parse, request

import calendar_sync as cal

CREDENTIALS = cal.DATA / 'google-calendar-private.json'
SCOPE = 'https://www.googleapis.com/auth/calendar.events.owned'
TOKEN = 'https://oauth2.googleapis.com/token'
EVENTS = 'https://www.googleapis.com/calendar/v3/calendars/primary/events'
LOCK = threading.Lock()
MARKER = 'yezWorkbench'
SOURCE = 'manual-v1'


class GoogleError(RuntimeError):
    def __init__(self, status, message):
        self.status = status
        super().__init__(message)


class NoRedirect(request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def send(url, method, payload=None, token=None, etag=None):
    headers = {}
    data = None
    if token:
        headers['Authorization'] = 'Bearer ' + token
    if etag:
        headers['If-Match'] = etag
    if payload is not None:
        if url == TOKEN:
            data = parse.urlencode(payload).encode()
            headers['Content-Type'] = 'application/x-www-form-urlencoded'
        else:
            data = json.dumps(payload).encode()
            headers['Content-Type'] = 'application/json'
    req = request.Request(url, data=data, headers=headers, method=method)
    try:
        with request.build_opener(NoRedirect()).open(req, timeout=20) as response:
            return json.load(response)
    except error.HTTPError as exc:
        try:
            problem = json.load(exc).get('error', '')
        except (ValueError, OSError):
            problem = ''
        message = problem.get('message', '') if isinstance(problem, dict) else str(problem)
        if message == 'invalid_grant':
            message = 'Google 授权已过期或已撤销，请重新运行「连接 Google 日历」。'
        raise GoogleError(exc.code, f'Google 返回 {exc.code}。{message}') from None
    except (OSError, ValueError) as exc:
        raise RuntimeError('暂时无法确认 Google 的响应。请检查网络后再次导入。') from exc


def body(event):
    field = 'date' if event['allDay'] else 'dateTime'
    def point(key):
        value = {field: event[key]}
        if not event['allDay']:
            value['timeZone'] = event['zone']
        return value
    return {'summary': event['title'], 'start': point('start'), 'end': point('end')}


def moment(point):
    if 'dateTime' in point:
        return dt.datetime.fromisoformat(point['dateTime'].replace('Z', '+00:00'))
    return point.get('date')


def matches(remote, desired):
    return (remote.get('summary') == desired['summary']
            and all(moment(remote.get(k, {})) == moment(desired[k]) for k in ('start', 'end')))


def import_events(events, token):
    counts = {'added': 0, 'updated': 0, 'same': 0, 'conflicts': []}
    if not events:
        return counts
    existing = {}
    params = {'privateExtendedProperty': MARKER + '=' + SOURCE,
              'maxResults': 2500, 'fields': 'nextPageToken,items(id,etag,summary,start,end,status,recurrence)'}
    while True:
        page = send(EVENTS + '?' + parse.urlencode(params), 'GET', token=token)
        existing.update((e['id'], e) for e in page.get('items', []))
        if not page.get('nextPageToken'):
            break
        params['pageToken'] = page['nextPageToken']
    for event in events:
        key = 'e3' + event['id']
        desired = body(event)
        remote = existing.get(key)
        try:
            if remote is None:
                send(EVENTS, 'POST', {**desired, 'id': key,
                     'extendedProperties': {'private': {MARKER: SOURCE}}}, token)
                counts['added'] += 1
            elif remote.get('recurrence') or remote.get('status') == 'cancelled':
                counts['conflicts'].append(event['title'])
            elif matches(remote, desired):
                counts['same'] += 1
            else:
                for field in ('start', 'end'):
                    if ('date' in desired[field]) != ('date' in remote[field]):
                        desired[field]['dateTime' if event['allDay'] else 'date'] = None
                        if event['allDay']:
                            desired[field]['timeZone'] = None
                send(EVENTS + '/' + key, 'PATCH', desired, token, remote['etag'])
                counts['updated'] += 1
        except RuntimeError as exc:
            if isinstance(exc, GoogleError) and exc.status in (409, 410, 412):
                counts['conflicts'].append(event['title'])
                continue
            raise RuntimeError(f'已确认新增 {counts["added"]} 条、更新 {counts["updated"]} 条。'
                               f'处理「{event["title"]}」时停止。{exc}') from None
    return counts


def apply(state):
    if not LOCK.acquire(blocking=False):
        raise RuntimeError('导入正在进行，请等待结果。')
    try:
        credentials = cal.read(CREDENTIALS, {})
        if not credentials.get('refresh_token'):
            raise RuntimeError('请先双击升级包中的「连接 Google 日历.command」，完成首次授权。')
        events = cal.events(state)
        token = send(TOKEN, 'POST', {**credentials, 'grant_type': 'refresh_token'})['access_token']
        return import_events(events, token)
    finally:
        LOCK.release()
