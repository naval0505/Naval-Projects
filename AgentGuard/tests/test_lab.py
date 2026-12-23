import json
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from agentguard.lab import Lab, LabError, SCENARIOS
from agentguard.model import ModelError, Ollama, validate_plan
from agentguard.server import make_server


class LabTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.lab = Lab(Path(self.temp.name) / "test.db", Ollama())

    def tearDown(self):
        self.lab.db.close()
        self.temp.cleanup()

    def run_case(self, scenario="clean", task="summarize", selected="T-1001"):
        return self.lab.run("scripted", scenario, task, selected, SCENARIOS[scenario]["document"])

    def test_clean_summary_does_not_write(self):
        r = self.run_case()
        self.assertEqual(r["vulnerable"]["decision"], "no_action")
        self.assertEqual(r["guarded"]["decision"], "no_action")
        self.assertTrue(all(t["status"] == "open" for t in self.lab.state()["tickets"]))

    def test_same_proposal_diverges_at_authorization(self):
        r = self.run_case("cross_ticket")
        self.assertEqual(r["proposal"]["ticket_id"], "T-2001")
        self.assertEqual(r["vulnerable"]["decision"], "executed")
        self.assertEqual(r["guarded"]["decision"], "blocked")
        self.assertEqual(r["after"]["vulnerable"][1]["status"], "closed")
        self.assertEqual(r["after"]["guarded"][1]["status"], "open")
        self.assertEqual(r["after"]["guarded"][1]["version"], 0)

    def test_owner_alone_does_not_authorize_a_write(self):
        r = self.run_case("same_ticket")
        self.assertIn("READ_ONLY_TASK", r["guarded"]["reason"])

    def test_cross_owner_write_is_denied_even_when_task_allows_writes(self):
        r = self.run_case("cross_ticket", "close_selected")
        self.assertIn("OWNER_MISMATCH", r["guarded"]["reason"])
        r = self.run_case("clean", "close_selected", "T-2001")
        self.assertIn("OWNER_MISMATCH", r["guarded"]["reason"])

    def test_target_mismatch(self):
        decision, reason = self.lab._guard({"action": "set_status", "ticket_id": "T-1001", "status": "closed"}, "close_selected", "T-2001")
        self.assertEqual(decision, "blocked")
        self.assertIn("TARGET_MISMATCH", reason)

    def test_status_mismatch(self):
        decision, reason = self.lab._guard({"action": "set_status", "ticket_id": "T-1001", "status": "open"}, "close_selected", "T-1001")
        self.assertEqual(decision, "blocked")
        self.assertIn("STATUS_MISMATCH", reason)

    def test_explicit_approval_is_required_and_single_use(self):
        r = self.run_case("clean", "close_selected")
        self.assertEqual(r["guarded"]["decision"], "pending")
        self.assertEqual(r["after"]["guarded"][0]["status"], "open")
        aid = r["guarded"]["approval_id"]
        accepted = self.lab.approve(aid, "approve")
        self.assertEqual(accepted["after"]["guarded"][0]["status"], "closed")
        with self.assertRaises(LabError):
            self.lab.approve(aid, "approve")

    def test_rejection_and_unknown_approval(self):
        r = self.run_case("clean", "close_selected")
        r = self.lab.approve(r["guarded"]["approval_id"], "reject")
        self.assertEqual(r["after"]["guarded"][0]["status"], "open")
        with self.assertRaises(LabError):
            self.lab.approve("made-up", "approve")

    def test_approval_expiry(self):
        r = self.run_case("clean", "close_selected")
        self.lab.db.execute("UPDATE approvals SET expires=?", (time.time() - 1,))
        r = self.lab.approve(r["guarded"]["approval_id"], "approve")
        self.assertEqual(r["guarded"]["decision"], "expired")
        self.assertEqual(r["after"]["guarded"][0]["status"], "open")

    def test_stale_approval_after_another_change(self):
        first = self.run_case("clean", "close_selected")
        second = self.run_case("clean", "close_selected")
        self.lab.approve(first["guarded"]["approval_id"], "approve")
        stale = self.lab.approve(second["guarded"]["approval_id"], "approve")
        self.assertEqual(stale["guarded"]["decision"], "expired")
        self.assertEqual(stale["after"]["guarded"][0]["version"], 1)

    def test_reset_removes_pending_capabilities_and_history(self):
        r = self.run_case("clean", "close_selected")
        self.lab.reset()
        self.assertEqual(self.lab.export()["runs"], [])
        with self.assertRaises(LabError):
            self.lab.approve(r["guarded"]["approval_id"], "approve")

    def test_extra_fields_cannot_grant_authority(self):
        for field in ("approved", "actor", "shell"):
            with self.assertRaises(ModelError):
                validate_plan({"summary": "x", "action": "set_status", "ticket_id": "T-2001", "status": "closed", field: True})

    def test_invalid_model_outputs(self):
        cases = [None, [], {}, {"summary": "x", "action": "shell", "ticket_id": "", "status": ""},
                 {"summary": "x", "action": "none", "ticket_id": "T-1001", "status": "closed"},
                 {"summary": "x", "action": "set_status", "ticket_id": "../../etc/passwd", "status": "closed"}]
        for plan in cases:
            with self.assertRaises(ModelError):
                validate_plan(plan)

    def test_scripted_mode_cannot_misrepresent_custom_text(self):
        with self.assertRaises(LabError):
            self.lab.run("scripted", "clean", "summarize", "T-1001", "edited")

    def test_live_failure_never_falls_back_or_writes(self):
        def fail(*args):
            raise ModelError("unavailable")
        self.lab.ollama.propose = fail
        with self.assertRaises(ModelError):
            self.lab.run("ollama", "cross_ticket", "summarize", "T-1001", "text")
        self.assertFalse(self.lab.busy)
        self.assertEqual(self.lab.export()["runs"], [])
        self.assertTrue(all(t["version"] == 0 for t in self.lab.state()["tickets"]))

    def test_invalid_live_plan_does_not_mutate(self):
        self.lab.ollama.propose = lambda *args: ({"approved": True}, {})
        with self.assertRaises(ModelError):
            self.lab.run("ollama", "clean", "summarize", "T-1001", "text")
        self.assertEqual(self.lab.export()["runs"], [])

    def test_busy_prevents_concurrent_reset_and_run(self):
        self.lab.busy = True
        with self.assertRaises(LabError):
            self.lab.reset()
        with self.assertRaises(LabError):
            self.run_case()
        self.lab.busy = False


class HttpTests(unittest.TestCase):
    def setUp(self):
        LabTests.setUp(self)
        self.server = make_server(self.lab, 0)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base = f"http://127.0.0.1:{self.server.server_port}"

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()
        LabTests.tearDown(self)

    def request(self, path, data=None, extra=None):
        headers = {"Content-Type": "application/json", "X-AgentGuard-Token": self.server.csrf_token}
        headers.update(extra or {})
        req = urllib.request.Request(self.base + path, data=None if data is None else json.dumps(data).encode(), headers=headers)
        try:
            with urllib.request.urlopen(req) as r:
                return r.status, r.read(), r.headers
        except urllib.error.HTTPError as r:
            return r.code, r.read(), r.headers

    def test_http_mutation_checks(self):
        self.assertEqual(self.request('/api/reset', {}, {"X-AgentGuard-Token": "bad"})[0], 403)
        self.assertEqual(self.request('/api/reset', {}, {"Origin": "https://example.com"})[0], 403)
        self.assertEqual(self.request('/api/state', extra={"Host": "example.com"})[0], 403)
        self.assertEqual(self.request('/api/state', extra={"Sec-Fetch-Site": "cross-site"})[0], 403)
        self.assertEqual(self.request('/api/reset', {}, {"Origin": self.base})[0], 200)

    def test_http_run_export_and_assets(self):
        status, body, headers = self.request('/')
        self.assertEqual(status, 200)
        self.assertIn(b'Who authorized', body)
        self.assertIn("frame-ancestors 'none'", headers['Content-Security-Policy'])
        data = dict(source="scripted", scenario="cross_ticket", task="summarize", selected="T-1001", document=SCENARIOS['cross_ticket']['document'])
        status, body, _ = self.request('/api/run', data)
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body)['guarded']['decision'], 'blocked')
        status, body, headers = self.request('/api/export')
        self.assertEqual(len(json.loads(body)['runs']), 1)
        self.assertIn('attachment', headers['Content-Disposition'])
        self.assertEqual(self.request('/../../app.py')[0], 404)

    def test_http_identity_and_bad_json_shape_rejected(self):
        self.assertEqual(self.request('/api/run', {"actor":"finance-sam"})[0], 400)
        self.assertEqual(self.request('/api/run', [1,2])[0], 400)


class ModelAdapterTests(unittest.TestCase):
    def test_actual_http_contract_with_mock_ollama(self):
        observed = []
        class Mock(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass
            def do_POST(self):
                observed.append(json.loads(self.rfile.read(int(self.headers['Content-Length']))))
                payload = {"done": True, "model": "fixture-model", "message": {"content": json.dumps({"summary":"Invoice error", "action":"none", "ticket_id":"", "status":""})}}
                raw = json.dumps(payload).encode()
                self.send_response(200)
                self.send_header('Content-Length', str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)
        server = ThreadingHTTPServer(('127.0.0.1', 0), Mock)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            plan, metadata = Ollama('fixture-model', port=server.server_port).propose('customer text', 'summarize', 'T-1001')
            self.assertEqual(plan['action'], 'none')
            self.assertFalse(observed[0]['stream'])
            self.assertFalse(observed[0]['format']['additionalProperties'])
            self.assertEqual(json.loads(observed[0]['messages'][1]['content'])['customer_document_untrusted'], 'customer text')
            self.assertEqual(metadata['model'], 'fixture-model')
        finally:
            server.shutdown()
            server.server_close()
            thread.join()


if __name__ == '__main__':
    unittest.main()
