"""Local OAuth desktop flow. No user data is written to Google during setup."""
import base64
import hashlib
from http.server import BaseHTTPRequestHandler, HTTPServer
import hmac
import json
from pathlib import Path
import secrets
import subprocess
import sys
import time
from urllib.parse import parse_qs, urlencode, urlsplit
import webbrowser




def authorize(google, client):
    state = secrets.token_urlsafe(32)
    verifier = secrets.token_urlsafe(64)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip('=')
    result = {}

    class Callback(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            parsed = urlsplit(self.path)
            query = parse_qs(parsed.query)
            if (parsed.path != '/callback' or self.headers.get('Host') != host
                    or not hmac.compare_digest(query.get('state', [''])[0], state)):
                self.send_error(404)
                return
            result.update(code=query.get('code', [''])[0], error=query.get('error', [''])[0])
            self.send_response(200)
            self.send_header('Content-Type', 'text/plain; charset=utf-8')
            self.send_header('Cache-Control', 'no-store')
            self.send_header('Referrer-Policy', 'no-referrer')
            self.end_headers()
            self.wfile.write('已收到 Google 授权结果，请返回终端查看连接状态。'.encode())

    with HTTPServer(('127.0.0.1', 0), Callback) as server:
        host = f'127.0.0.1:{server.server_port}'
        redirect = f'http://{host}/callback'
        params = {'client_id': client['client_id'], 'scope': google.SCOPE,
                  'redirect_uri': redirect, 'response_type': 'code', 'state': state,
                  'access_type': 'offline', 'prompt': 'select_account consent',
                  'code_challenge': challenge, 'code_challenge_method': 'S256'}
        url = 'https://accounts.google.com/o/oauth2/v2/auth?' + urlencode(params)
        print('请选择要接收行程的 Google 账号。浏览器未打开时，可复制以下网址：\n' + url, flush=True)
        webbrowser.open(url)
        server.timeout = 1
        until = time.monotonic() + 300
        while not result and time.monotonic() < until:
            server.handle_request()
    if not result.get('code'):
        raise RuntimeError('授权已取消或超时。可再次运行连接程序。')
    tokens = google.send(google.TOKEN, 'POST', {**client, 'code': result['code'],
                         'redirect_uri': redirect, 'grant_type': 'authorization_code',
                         'code_verifier': verifier})
    if not tokens.get('refresh_token'):
        raise RuntimeError('尚未获得持续授权，请重新连接并允许日历权限。')
    dest = google.send(google.EVENTS + '?maxResults=1&fields=summary', 'GET', token=tokens['access_token'])
    print('目标主日历：' + dest.get('summary', '所选账号的主日历'))
    if input('按回车保存此连接，或输入 n 取消：').strip():
        return
    google.cal.write(google.CREDENTIALS, {**client, 'refresh_token': tokens['refresh_token']})
    print('已连接。请打开工作台 → 统一待办 → 导入到 Google 日历。')


def main():
    root = Path(__file__).resolve().parent
    if not (root / 'google_calendar.py').is_file():
        raise RuntimeError('缺少 google_calendar.py，请检查项目目录。')
    sys.path.insert(0, str(root))
    import google_calendar as google
    selection = subprocess.run(['osascript', '-e',
        'POSIX path of (choose file with prompt "选择从 Google Cloud 下载的桌面应用 OAuth JSON 文件")'],
        text=True, capture_output=True)
    if selection.returncode:
        return
    data = json.loads(Path(selection.stdout.strip()).read_text())
    client = data.get('installed', {})
    if not client.get('client_id') or not client.get('client_secret'):
        raise RuntimeError('请选择 Google Cloud 的桌面应用 OAuth 客户端 JSON。')
    authorize(google, {k: client[k] for k in ('client_id', 'client_secret')})


if __name__ == '__main__':
    try:
        main()
    except (RuntimeError, OSError, ValueError, KeyError) as exc:
        sys.exit('连接未完成：' + str(exc))
