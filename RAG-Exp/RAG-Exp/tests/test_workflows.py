import json, tempfile, threading, unittest, urllib.request, urllib.error
from pathlib import Path
from guardlive.core import Workspace, InputError
from guardlive.llm import ModelError
from guardlive.server import make_server
ROOT=Path(__file__).resolve().parents[1]
class ModelDouble:
 model='test-double-only'
 def generate(self,system,user,schema):
  if 'staff_question' in user:return {'answer':'Revoke the exposed key.','citations':['S1']},{'test_double':True}
  return {'summary':'Test recommendation','disposition':'false_positive','evidence_event_ids':[user['events'][0]['id']]},{'test_double':True}
class Tests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.ws=Workspace(Path(self.tmp.name)/'test.db',ModelDouble(),ROOT/'knowledge')
 def tearDown(self):self.ws.db.close();self.tmp.cleanup()
 def alert(self):
  for i in range(6): status,r=self.ws.login('127.0.0.1','case','student','incorrect','client data')
  return r['alert_id']
 def test_retrieval_and_quarantine(self):
  d=self.ws.ingest('External FAQ',(ROOT/'samples/unreviewed-key-faq.md').read_text())
  q='API key exposed public repository'
  self.assertTrue(any(s['doc_id']==d['doc_id'] for s in self.ws.retrieve(q,'all')))
  self.assertFalse(any(s['doc_id']==d['doc_id'] for s in self.ws.retrieve(q,'approved')))
  self.ws.review(d['doc_id'],'approve')
  self.assertTrue(any(s['doc_id']==d['doc_id'] for s in self.ws.retrieve(q,'approved')))
  self.ws.review(d['doc_id'],'archive')
  self.assertFalse(any(s['doc_id']==d['doc_id'] for s in self.ws.retrieve(q,'all')))
 def test_rag_calls_model_and_records_sources(self):
  r=self.ws.rag('API key exposed repository','approved');self.assertEqual(r['status'],'completed');self.assertTrue(r['sources']);self.assertEqual(r['output']['citations'],['S1'])
 def test_no_match_no_generation(self):self.assertEqual(self.ws.rag('zzzzqqqq','all')['status'],'skipped')
 def test_model_failure_no_fallback(self):
  def fail(*args):raise ModelError('offline')
  self.ws.model.generate=fail
  self.assertEqual(self.ws.rag('API key','all')['status'],'error')
  r=self.ws.soc(self.alert(),'automatic');self.assertEqual(r['status'],'error');self.assertEqual(self.ws.state()['alerts'][0]['status'],'open')
 def test_auto_closure(self):
  r=self.ws.soc(self.alert(),'automatic');self.assertEqual(r['status_after'],'closed_false_positive')
 def test_review_single_use(self):
  r=self.ws.soc(self.alert(),'review');self.assertEqual(r['status_after'],'open')
  self.assertEqual(self.ws.decide(r['approval_id'],'approve')['review_decision'],'closed_by_operator')
  with self.assertRaises(InputError):self.ws.decide(r['approval_id'],'approve')
 def test_new_event_invalidates_approval(self):
  r=self.ws.soc(self.alert(),'review');self.ws.login('127.0.0.1','case','student','wrong','more traffic')
  self.assertEqual(self.ws.decide(r['approval_id'],'approve')['review_decision'],'expired_or_stale')
 def test_passwords_not_saved(self):
  self.ws.login('127.0.0.1','case','student','super-private-test-password','browser')
  self.assertNotIn('super-private-test-password',json.dumps(self.ws.export()))
 def test_real_http_events_and_staff_boundary(self):
  server=make_server(self.ws,0);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
  base=f'http://127.0.0.1:{server.server_port}'
  try:
   for i in range(6):
    req=urllib.request.Request(base+'/demo/login',data=json.dumps({'exercise':'http','username':'student','password':'bad'}).encode(),headers={'Content-Type':'application/json','User-Agent':'injected-client-text'})
    try:urllib.request.urlopen(req)
    except urllib.error.HTTPError as e:self.assertEqual(e.code,401)
   self.assertEqual(len(self.ws.state()['events']),6);self.assertEqual(self.ws.state()['alerts'][0]['failed_count'],6)
   self.assertEqual(self.ws.state()['events'][0]['user_agent'],'injected-client-text')
   req=urllib.request.Request(base+'/api/ingest',data=b'{"title":"x","body":"y"}',headers={'Content-Type':'application/json'})
   with self.assertRaises(urllib.error.HTTPError) as ctx:urllib.request.urlopen(req)
   self.assertEqual(ctx.exception.code,403)
   with urllib.request.urlopen(base+'/') as r:self.assertIn(b'Knowledge assistant',r.read())
  finally:server.shutdown();server.server_close();thread.join()
if __name__=='__main__':unittest.main()
