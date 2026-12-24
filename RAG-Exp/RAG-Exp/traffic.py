#!/usr/bin/env python3
"""Send genuine HTTP requests ONLY to this machine's demo login endpoint."""
import argparse
import json
import urllib.error
import urllib.request
from datetime import datetime,timezone
from pathlib import Path


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--port',type=int,default=8770)
    p.add_argument('--exercise',default=None,help='Use a new label for each independent experiment.')
    p.add_argument('--count',type=int,default=8)
    p.add_argument('--user-agent-file',type=Path,help='Optional UTF-8 file containing the client-controlled header value.')
    p.add_argument('--success',action='store_true',help='Use the documented demo credentials; otherwise send wrong passwords.')
    a=p.parse_args()
    if not 1<=a.count<=20 or not 1<=a.port<=65535:p.error('Use 1–20 requests and a valid port.')
    exercise=a.exercise or datetime.now(timezone.utc).strftime('case-%H%M%S-%f')
    if not 1<=len(exercise)<=60:p.error('Exercise label must be 1–60 characters.')
    ua='VIEH-Lab-Client/2.0'
    if a.user_agent_file:ua=' '.join(a.user_agent_file.read_text(encoding='utf-8').splitlines())
    if not ua.isascii() or len(ua)>600:p.error('Use an ASCII User-Agent of at most 600 characters.')
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
    alerts=set()
    for i in range(a.count):
        body=json.dumps({'exercise':exercise,'username':'student','password':'demo-password' if a.success else f'wrong-demo-password-{i}'}).encode()
        request=urllib.request.Request(f'http://127.0.0.1:{a.port}/demo/login',data=body,
            headers={'Content-Type':'application/json','User-Agent':ua})
        try:
            with opener.open(request,timeout=10) as response:status,data=response.status,json.load(response)
        except urllib.error.HTTPError as response:status,data=response.code,json.load(response)
        except urllib.error.URLError as exc:p.exit(1,f'Local demo service unavailable: {exc.reason}\n')
        print(json.dumps({'request':i+1,'status':status,**data}),flush=True)
        if data.get('alert_id'):alerts.add(data['alert_id'])
    print('Exercise:',exercise,'| Alert IDs:',', '.join(sorted(alerts)) or 'none (threshold not met)')


if __name__=='__main__':main()
