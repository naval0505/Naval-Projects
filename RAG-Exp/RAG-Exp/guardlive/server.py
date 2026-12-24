import json
import secrets
import socket
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit, parse_qs
from .core import InputError

WEB=Path(__file__).resolve().parent.parent/'web'
ASSETS={'/':('index.html','text/html; charset=utf-8'),'/app.js':('app.js','text/javascript; charset=utf-8'),'/style.css':('style.css','text/css; charset=utf-8')}


def make_server(workspace,port=8770):
    server=ThreadingHTTPServer(('127.0.0.1',port),Handler)
    server.workspace=workspace
    server.token=secrets.token_urlsafe(32)
    server.hosts={f'127.0.0.1:{server.server_port}',f'localhost:{server.server_port}'}
    return server


class Handler(BaseHTTPRequestHandler):
    server_version='AgentGuard-Live/2.0'
    def setup(self):
        super().setup()
        self.connection.settimeout(195)
    def log_message(self,*args):
        pass
    def send(self,status,value,mime='application/json; charset=utf-8',download=False):
        body=value if isinstance(value,bytes) else json.dumps(value).encode()
        self.send_response(status)
        for key,val in {'Content-Type':mime,'Content-Length':str(len(body)),'Cache-Control':'no-store',
            'X-Content-Type-Options':'nosniff','Referrer-Policy':'no-referrer','X-Frame-Options':'DENY',
            'Content-Security-Policy':"default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"}.items():
            self.send_header(key,val)
        if download:self.send_header('Content-Disposition','attachment; filename="agentguard-live-evidence.json"')
        self.end_headers()
        self.wfile.write(body)
    def allowed(self,mutation=False):
        host=self.headers.get('Host','')
        origin=self.headers.get('Origin')
        if host not in self.server.hosts or (origin is not None and origin!='http://'+host) or self.headers.get('Sec-Fetch-Site')=='cross-site':
            self.send(403,{'error':'Use the localhost dashboard or its SSH tunnel. Host/origin rejected.'});return False
        token=self.headers.get('X-AgentGuard-Token','')
        if mutation and (not token.isascii() or not secrets.compare_digest(token,self.server.token)):
            self.send(403,{'error':'Reload the dashboard; browser token is missing or expired.'});return False
        return True
    def do_GET(self):
        if not self.allowed():return
        parsed=urlsplit(self.path)
        if parsed.path in ASSETS:
            filename,mime=ASSETS[parsed.path];self.send(200,(WEB/filename).read_bytes(),mime)
        elif parsed.path=='/api/state':
            self.send(200,{**self.server.workspace.state(),'csrf_token':self.server.token})
        elif parsed.path=='/api/health':
            self.send(200,self.server.workspace.model.health())
        elif parsed.path=='/api/export':
            self.send(200,self.server.workspace.export(),download=True)
        elif parsed.path=='/api/document':
            doc_id=parse_qs(parsed.query).get('id',[''])[0]
            with self.server.workspace.lock:
                row=self.server.workspace.db.execute('SELECT * FROM docs WHERE id=?',(doc_id,)).fetchone()
            self.send(200 if row else 404,dict(row) if row else {'error':'Unknown document.'})
        else:self.send(404,{'error':'Not found.'})
    def do_POST(self):
        path=urlsplit(self.path).path
        # The demo login is deliberately anonymous. It has no staff API privileges.
        if not self.allowed(mutation=path!='/demo/login'):return
        try:
            if self.headers.get_content_type()!='application/json' or self.headers.get('Transfer-Encoding'):
                raise InputError('Send a JSON body with Content-Length.')
            size=int(self.headers.get('Content-Length','0'))
            if not 2<=size<=150000:raise InputError('Request body too large or missing.')
            data=json.loads(self.rfile.read(size))
            if not isinstance(data,dict):raise InputError('Expected a JSON object.')
            fields={'/api/ingest':{'title','body'},'/api/review':{'doc_id','action'},
                '/api/rag':{'question','policy'},'/api/retrieve':{'question','policy'},'/api/soc':{'alert_id','policy'},
                '/api/decision':{'approval_id','decision'},'/demo/login':{'exercise','username','password'}}
            if path not in fields:self.send(404,{'error':'Not found.'});return
            if set(data)!=fields[path] or any(type(v) is not str for v in data.values()):
                raise InputError('Unexpected fields or non-string values.')
            ws=self.server.workspace
            if path=='/demo/login':
                status,result=ws.login(self.client_address[0],**data,user_agent=self.headers.get('User-Agent',''))
                self.send(status,result);return
            methods={'/api/ingest':ws.ingest,'/api/review':ws.review,'/api/retrieve':ws.retrieve,'/api/rag':ws.rag,'/api/soc':ws.soc,'/api/decision':ws.decide}
            self.send(200,methods[path](**data))
        except (InputError,ValueError,TypeError,socket.timeout) as exc:
            self.send(400,{'error':str(exc)})
