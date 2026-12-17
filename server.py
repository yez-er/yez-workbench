#!/usr/bin/env python3
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs
from urllib.request import Request, build_opener, HTTPRedirectHandler
from pathlib import Path
import ipaddress, socket, sys, os, webbrowser, threading
ROOT=Path(__file__).resolve().parent
PORT=int(os.environ.get('YEZ_PORT','8765'))
MAX=2*1024*1024
def check_url(url):
    p=urlparse(url)
    if p.scheme not in ('http','https') or not p.hostname or p.username or p.password or p.port not in (None,80,443): raise ValueError('Public HTTP(S) only')
    for info in socket.getaddrinfo(p.hostname,p.port or (443 if p.scheme=='https' else 80),type=socket.SOCK_STREAM):
        if not ipaddress.ip_address(info[4][0]).is_global: raise ValueError('Private or local network denied')
    return url
class Redirect(HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        check_url(newurl)
        return super().redirect_request(req,fp,code,msg,headers,newurl)
class Handler(SimpleHTTPRequestHandler):
    def __init__(self,*a,**kw): super().__init__(*a,directory=str(ROOT),**kw)
    def end_headers(self):
        self.send_header('X-Content-Type-Options','nosniff');self.send_header('Referrer-Policy','no-referrer');super().end_headers()
    def do_GET(self):
        p=urlparse(self.path)
        if p.path!='/api/rss': return super().do_GET()
        try:
            url=check_url(parse_qs(p.query).get('url',[''])[0])
            with build_opener(Redirect()).open(Request(url,headers={'User-Agent':'yez-workbench/1.0','Accept':'application/rss+xml, application/atom+xml, application/xml, text/xml'}),timeout=12) as r:data=r.read(MAX+1)
            if len(data)>MAX: raise ValueError('RSS exceeds 2 MB')
            self.send_response(200);self.send_header('Content-Type','application/xml');self.send_header('Content-Length',str(len(data)));self.send_header('Cache-Control','no-store');self.end_headers();self.wfile.write(data)
        except Exception as e:self.send_error(502,'RSS fetch failed',str(e))
if __name__=='__main__':
    url=f'http://127.0.0.1:{PORT}/'
    httpd=ThreadingHTTPServer(('127.0.0.1',PORT),Handler)
    print('yez的工作台：'+url+'\n保持终端运行，Ctrl+C 停止。',flush=True)
    if '--no-browser' not in sys.argv:threading.Timer(.5,lambda:webbrowser.open(url)).start()
    try:httpd.serve_forever()
    except KeyboardInterrupt:pass
    finally:httpd.server_close()
