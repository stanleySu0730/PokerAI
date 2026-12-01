import io
import json
import threading
from types import SimpleNamespace
import unittest
from pokerai.web.analysis import AnalysisService
from pokerai.web.server import make_handler
from pokerai.holdem.policies import PROFILE_NAMES


class MemorySocket:
    def __init__(self, request):
        self.incoming = io.BytesIO(request)
        self.outgoing = bytearray()

    def makefile(self, *args):
        return self.incoming

    def sendall(self, data):
        self.outgoing.extend(data)


class HttpTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.handler = make_handler(AnalysisService(), threading.Lock())
        cls.handler.log_message = lambda *args: None

    def request(self, path="/", payload=None, host="127.0.0.1:8765", origin=None, mime="application/json", raw=None):
        method = "GET" if payload is None and raw is None else "POST"
        body = (raw if raw is not None else json.dumps(payload)).encode() if method == "POST" else b""
        headers = [f"{method} {path} HTTP/1.1", f"Host: {host}", "Connection: close"]
        if origin is not None:
            headers.append(f"Origin: {origin}")
        if method == "POST":
            headers.extend([f"Content-Type: {mime}", f"Content-Length: {len(body)}"])
        socket = MemorySocket(("\r\n".join(headers) + "\r\n\r\n").encode() + body)
        self.handler(socket, ("127.0.0.1", 1000), SimpleNamespace(server_port=8765))
        head, response = bytes(socket.outgoing).split(b"\r\n\r\n", 1)
        return int(head.split()[1]), head.decode(), response

    def test_html_javascript_and_styles_are_served(self):
        for path, mime in (("/", "text/html"), ("/app.js", "text/javascript"),
                           ("/node.js", "text/javascript"), ("/player.js", "text/javascript"),
                           ("/history.js", "text/javascript"),
                           ("/styles.css", "text/css")):
            status, headers, body = self.request(path)
            self.assertEqual(status, 200)
            self.assertIn(mime, headers)
            self.assertIn("Content-Security-Policy", headers)
            self.assertGreater(len(body), 100)

    def test_health_and_complete_analysis_response(self):
        status, _, body = self.request("/api/health")
        self.assertEqual(status, 200)
        health = json.loads(body)
        self.assertTrue(health["ready"])
        self.assertEqual(health["trained_stack_bb"], 100)
        self.assertTrue(health["starts_preflop"])
        self.assertGreater(health["training_coverage"]["decisions_by_street"]["preflop"], 0)
        status, _, body = self.request("/api/analyze", {"hole": ["As", "Kh"], "board": ["Qs", "Jh", "2d"], "samples": 4})
        self.assertEqual(status, 200)
        result = json.loads(body)
        self.assertAlmostEqual(sum(action["frequency"] for action in result["actions"]), 1)
        self.assertEqual(result["opponent_range"]["source"], "analysis_samples")
        self.assertEqual(len(result["opponent_range"]["cells"]), 169)
        self.assertEqual(sum(cell["sample_count"] for cell in result["opponent_range"]["cells"]), 4)

    def test_duplicate_cards_return_clear_validation_error(self):
        status, _, body = self.request("/api/analyze", {"hole": ["As", "As"], "board": []})
        self.assertEqual(status, 400)
        self.assertIn("twice", json.loads(body)["error"])

    def test_comparison_endpoint_runs_both_models_and_keeps_validation(self):
        payload = {"hole": ["As", "Kh"], "board": ["Qs", "Jh", "2d"], "samples": 4,
                   "opponent": "overfolder", "mode": "neural"}
        status, _, body = self.request("/api/compare", payload)
        self.assertEqual(status, 200)
        result = json.loads(body)
        self.assertEqual(result["comparison_type"], "opponent_assumptions")
        self.assertEqual(result["reference"]["opponent"], "unknown")
        self.assertEqual(result["selected"]["opponent"], "overfolder")
        self.assertEqual(result["policy_mode"], "neural")
        self.assertTrue(result["rows"])
        payload["hole"] = ["As", "As"]
        self.assertEqual(self.request("/api/compare", payload)[0], 400)
        self.assertEqual(self.request("/api/compare", {}, origin="https://example.com")[0], 403)

    def test_custom_player_is_validated_and_returned_with_manual_evidence(self):
        payload = {"hole": ["As", "Kh"], "board": ["Qs", "Jh", "2d"], "samples": 4,
                   "opponent": "custom", "player_model": {"name": "Local regular", "confidence": 0.5,
                   "weights": {key: 100 if key == "overfolder" else 0 for key in PROFILE_NAMES}}}
        status, _, body = self.request("/api/analyze", payload)
        self.assertEqual(status, 200)
        model = json.loads(body)["player_model"]
        self.assertEqual(model["name"], "Local regular")
        self.assertEqual(model["weights"]["overfolder"], 1)
        self.assertEqual(model["evidence_source"], "manual_assumption")
        payload["player_model"]["confidence"] = True
        status, _, body = self.request("/api/analyze", payload)
        self.assertEqual(status, 400)
        self.assertIn("finite numbers", json.loads(body)["error"])

    def test_opponent_action_selection_reaches_analysis_and_rejects_mismatch(self):
        payload = {"hole": ["As", "Kh"], "board": ["Qs", "Jh", "2d"], "samples": 4,
                   "opponent_action": "bet", "pot_bb": 8, "to_call_bb": 2, "opponent_stack_bb": 95}
        status, _, body = self.request("/api/analyze", payload)
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body)["history"][-1]["action"], "bet")
        payload["opponent_action"] = "check"
        status, _, body = self.request("/api/analyze", payload)
        self.assertEqual(status, 400)
        self.assertIn("selected opponent action", json.loads(body)["error"])

    def test_nonlocal_origins_and_hosts_are_rejected(self):
        self.assertEqual(self.request("/api/health", host="example.com")[0], 403)
        self.assertEqual(self.request("/api/analyze", {}, origin="https://example.com")[0], 403)

    def test_bad_json_and_wrong_content_type(self):
        self.assertEqual(self.request("/api/analyze", raw="{")[0], 400)
        self.assertEqual(self.request("/api/analyze", {}, mime="text/plain")[0], 415)

    def test_deeply_nested_json_returns_validation_error_and_server_recovers(self):
        nested = "[" * 1100 + "0" + "]" * 1100
        status, _, body = self.request("/api/analyze", raw=nested)
        self.assertEqual(status, 400)
        self.assertEqual(json.loads(body)["error"], "Invalid JSON request")
        status, _, body = self.request("/api/analyze", {"hole": ["As", "Kh"], "board": ["Qs", "Jh", "2d"], "samples": 4})
        self.assertEqual(status, 200)
        self.assertTrue(json.loads(body)["actions"])

    def test_only_whitelisted_assets_and_routes_are_available(self):
        self.assertEqual(self.request("/../checkpoints/holdem_ppo.pt")[0], 404)
        self.assertEqual(self.request("/api/unknown", {})[0], 404)

    def test_player_console_routes_hide_review_until_the_hand_ends(self):
        for path in ("/play", "/play.css", "/play.js"):
            self.assertEqual(self.request(path)[0], 200)
        route = "/api/play/"
        status, _, body = self.request(route + "deal", {"opponent": "tight", "seat": "button"})
        self.assertEqual(status, 200)
        start = json.loads(body)
        key = {"hand_id": start["hand_id"]}
        self.assertEqual(self.request(route + "review", key)[0], 409)
        self.assertEqual(self.request(route + "state", {"hand_id": "missing"})[0], 404)
        self.assertEqual(self.request(route + "state", key, origin="https://example.com")[0], 403)
        args = {**key, "action": 0, "revision": 0}
        status, _, body = self.request(route + "act", args)
        self.assertEqual(status, 200)
        self.assertIsNone(json.loads(body)["opponent_hole"])
        self.assertEqual(self.request(route + "act", args)[0], 409)
        status, _, body = self.request(route + "review", key)
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body)["decisions"][0]["played"], "Fold")


if __name__ == "__main__":
    unittest.main()
