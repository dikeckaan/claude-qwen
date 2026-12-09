"""End-to-end tests for claude-qwen with fake llama-server, claude, EVREN and Hugging Face.

Run from the repo root:  python3 -m unittest discover -s tests -v
Nothing real is started or downloaded; everything runs in a temp dir. Works on macOS, Linux and Windows
(the interactive key prompt test needs a pseudo-terminal and is skipped on Windows).
"""
import http.server
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "claude-qwen")
IS_WIN = os.name == "nt"


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


FAKE_LLAMA = r'''
import json, sys, http.server
args = sys.argv[1:]
port = int(args[args.index("--port") + 1]); ctx = int(args[args.index("-c") + 1]); model = args[args.index("-m") + 1]
with open(__import__("os").environ["FAKE_LLAMA_ARGS"], "w") as f: json.dump(args, f)
class H(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_GET(self):
        body = {"/health": {"status": "ok"},
                "/props": {"model_path": model, "default_generation_settings": {"n_ctx": ctx}}}.get(self.path)
        self.send_response(200 if body else 404); self.end_headers()
        self.wfile.write(json.dumps(body or {}).encode())
http.server.HTTPServer(("127.0.0.1", port), H).serve_forever()
'''

FAKE_CLAUDE = r'''
import json, os, sys
keep = {k: v for k, v in os.environ.items() if k.startswith(("ANTHROPIC_", "CLAUDE_CODE_", "CLAUDE_AUTOCOMPACT", "API_TIMEOUT"))}
with open(os.environ["FAKE_CLAUDE_OUT"], "w") as f: json.dump({"args": sys.argv[1:], "env": keep}, f)
'''


def make_exe(bindir, name, code):
    py = os.path.join(bindir, name + "_impl.py")
    with open(py, "w") as f:
        f.write(code)
    if IS_WIN:
        with open(os.path.join(bindir, name + ".cmd"), "w") as f:
            f.write('@"%s" "%s" %%*\r\n' % (sys.executable, py))
    else:
        exe = os.path.join(bindir, name)
        with open(exe, "w") as f:
            f.write('#!/bin/sh\nexec "%s" "%s" "$@"\n' % (sys.executable, py))
        os.chmod(exe, 0o755)


class Mock(http.server.BaseHTTPRequestHandler):
    """Fake EVREN gateway (key evren_llm_good) + fake Hugging Face."""
    state = {"accepted": True, "accept_calls": []}
    blob = b"GGUF" + bytes(range(256)) * 40

    def log_message(self, *a):
        pass

    def send(self, code, obj, headers=None):
        b = obj if isinstance(obj, bytes) else json.dumps(obj).encode()
        self.send_response(code)
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def authed(self):
        if self.headers.get("Authorization") != "Bearer evren_llm_good":
            self.send(401, {"error": {"code": "unauthorized"}})
            return False
        return True

    def do_GET(self):
        p = self.path
        if p.startswith("/api/models/org/repo/tree/main"):
            return self.send(200, [{"path": "small.Q4.gguf", "size": len(self.blob)},
                                   {"path": "mmproj-F16.gguf", "size": 10}, {"path": "README.md", "size": 1}])
        if p.startswith("/org/repo/resolve/main/"):
            data = self.blob if p.endswith("small.Q4.gguf") else b"proj"
            rng = self.headers.get("Range")
            if rng:
                start = int(rng.split("=")[1].rstrip("-"))
                return self.send(206, data[start:], {"Content-Range": "bytes %d-%d/%d" % (start, len(data) - 1, len(data))})
            return self.send(200, data)
        if not self.authed():
            return
        if p.startswith("/v1/models") and not self.state["accepted"]:
            return self.send(403, {"error": {"message": "terms not accepted: GET /v1/terms/text, POST /v1/terms/accept",
                                             "type": "terms_not_accepted"}})
        if p == "/v1/models":
            return self.send(200, {"data": [
                {"id": "auto", "task": "chat", "context_length": 32768},
                {"id": "glm-5.3", "task": "chat", "context_length": 524288,
                 "pricing": {"prompt_token_price": 5.293e-6, "completion_token_price": 1.6635e-5, "currency": "CR"}},
                {"id": "qwen3.8-flash-next", "task": "chat", "modalities": ["text", "image"]},
                {"id": "dots-ocr", "task": "ocr"}]})
        if p == "/v1/models/qwen3.8-flash-next":
            return self.send(200, {"id": "qwen3.8-flash-next", "context_length": 262144})
        if p == "/v1/terms/status":
            return self.send(200, {"current_version": 4, "accepted": self.state["accepted"]})
        if p == "/v1/terms/text":
            return self.send(200, {"version": 4, "content": "TERMS TEXT"})
        self.send(404, {})

    def do_POST(self):
        if not self.authed():
            return
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if self.path == "/v1/terms/accept":
            self.state["accept_calls"].append(body)
            self.state["accepted"] = True
            return self.send(200, {"accepted_version": body["version"]})
        self.send(404, {})


class PathWithTest(unittest.TestCase):
    def test_path_with(self):
        import importlib.machinery
        import importlib.util
        loader = importlib.machinery.SourceFileLoader("cq", SCRIPT)
        spec = importlib.util.spec_from_loader("cq", loader)
        cq = importlib.util.module_from_spec(spec)
        loader.exec_module(cq)
        d = os.path.join(os.sep + "home", "u", "claude-qwen")
        self.assertEqual(cq.path_with("", d), d)
        self.assertEqual(cq.path_with("a;b;", d), "a;b;" + d)
        self.assertIsNone(cq.path_with("a;" + d + os.sep, d))


class ClaudeQwenTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.api_port = free_port()
        cls.api = http.server.ThreadingHTTPServer(("127.0.0.1", cls.api_port), Mock)
        threading.Thread(target=cls.api.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.api.shutdown()

    def setUp(self):
        Mock.state.update(accepted=True, accept_calls=[])
        self.tmp = tempfile.mkdtemp(prefix="cq-test-")
        self.bin = os.path.join(self.tmp, "bin")
        os.makedirs(self.bin)
        make_exe(self.bin, "llama-server", FAKE_LLAMA)
        make_exe(self.bin, "claude", FAKE_CLAUDE)
        self.data = os.path.join(self.tmp, "data")
        os.makedirs(os.path.join(self.data, "models"))
        self.cfg = os.path.join(self.tmp, "cfg")
        self.port = free_port()
        self.env = {k: v for k, v in os.environ.items()
                    if not k.startswith(("QWEN_", "EVREN_", "ANTHROPIC_", "CLAUDE_QWEN_"))}
        self.env.update({
            "PATH": self.bin + os.pathsep + os.environ["PATH"],
            "CLAUDE_QWEN_HOME": self.data,
            "CLAUDE_QWEN_PROVIDERS": os.path.join(self.cfg, "providers.conf"),
            "QWEN_PORT": str(self.port),
            "EVREN_BASE_URL": "http://127.0.0.1:%d" % self.api_port,
            "HF_ENDPOINT": "http://127.0.0.1:%d" % self.api_port,
            "FAKE_CLAUDE_OUT": os.path.join(self.tmp, "claude.json"),
            "FAKE_LLAMA_ARGS": os.path.join(self.tmp, "llama.json"),
            "QWEN_MTP": "0",
        })

    def tearDown(self):
        self.run_cq("stop")
        shutil.rmtree(self.tmp, ignore_errors=True)

    def run_cq(self, *args, **extra_env):
        e = dict(self.env, **extra_env)
        return subprocess.run([sys.executable, SCRIPT] + list(args), env=e, stdin=subprocess.DEVNULL,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True, timeout=120)

    def claude_call(self):
        with open(self.env["FAKE_CLAUDE_OUT"]) as f:
            return json.load(f)

    def add_model(self, name, vision=False):
        path = os.path.join(self.data, "models", name)
        with open(path, "wb") as f:
            f.write(b"GGUF")
        if vision:
            with open(path[:-5] + ".mmproj.gguf", "wb") as f:
                f.write(b"proj")
        return path

    def server_up(self):
        try:
            socket.create_connection(("127.0.0.1", self.port), timeout=1).close()
            return True
        except OSError:
            return False

    # --- basic commands ---
    def test_version_and_help(self):
        r = self.run_cq("version")
        self.assertRegex(r.stdout, r"^claude-qwen \d+\.\d+\.\d+")
        self.assertIn("download", self.run_cq("help").stdout)

    def test_providers_lists_builtin_evren_unless_disabled(self):
        self.assertIn("evren", self.run_cq("providers").stdout)
        self.assertNotIn("evren", self.run_cq("providers", QWEN_NO_EVREN="1").stdout.split("Config:")[1].split("\n", 1)[1])

    def test_no_models(self):
        r = self.run_cq("-p", "hi", QWEN_BACKEND="local")
        self.assertEqual(r.returncode, 1)
        self.assertIn("No models found", r.stdout)

    # --- local backend ---
    def test_local_session_starts_server_passes_env_and_stops_it(self):
        model = self.add_model("Qwen3.8-27B-test.gguf", vision=True)
        r = self.run_cq("-p", "hello", QWEN_BACKEND="local", QWEN_CTX="65536")
        self.assertEqual(r.returncode, 0, r.stdout)
        call = self.claude_call()
        self.assertEqual(call["args"], ["-p", "hello"])
        e = call["env"]
        self.assertEqual(e["ANTHROPIC_BASE_URL"], "http://127.0.0.1:%d" % self.port)
        self.assertEqual(e["ANTHROPIC_MODEL"], "local-model")
        # 64K < 100K: fixed window + percentage + blocking limit
        self.assertEqual(e["CLAUDE_CODE_AUTO_COMPACT_WINDOW"], "100000")
        self.assertEqual(e["CLAUDE_AUTOCOMPACT_PCT_OVERRIDE"], str((65536 - 16000) // 1000))
        self.assertEqual(e["CLAUDE_CODE_BLOCKING_LIMIT_OVERRIDE"], str(65536 - 3000))
        with open(self.env["FAKE_LLAMA_ARGS"]) as f:
            largs = json.load(f)
        self.assertIn("--mmproj", largs)
        self.assertIn("--chat-template-file", largs)
        self.assertEqual(os.path.realpath(largs[largs.index("-m") + 1]), os.path.realpath(model))
        # last session closed -> server stopped
        for _ in range(20):
            if not self.server_up():
                break
            time.sleep(0.5)
        self.assertFalse(self.server_up(), "server should stop after the last session")

    def test_start_status_stop_and_keep(self):
        self.add_model("a.gguf")
        r = self.run_cq("start")
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("Running", self.run_cq("status").stdout)
        r = self.run_cq("-p", "x", QWEN_BACKEND="local", QWEN_KEEP="1")
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertEqual(self.claude_call()["env"]["CLAUDE_CODE_AUTO_COMPACT_WINDOW"], str(102400 * 100000 // 102400))
        self.assertTrue(self.server_up(), "QWEN_KEEP=1 keeps the server")
        self.assertIn("Server stopped", self.run_cq("stop").stdout)
        self.assertIn("Stopped", self.run_cq("status").stdout)

    def test_vision_off(self):
        self.add_model("b.gguf", vision=True)
        self.run_cq("-p", "x", QWEN_BACKEND="local", QWEN_VISION="0")
        with open(self.env["FAKE_LLAMA_ARGS"]) as f:
            self.assertNotIn("--mmproj", json.load(f))

    # --- EVREN backend ---
    def test_evren_with_env_key(self):
        # launched from inside another Claude Code session: its login must not reach the child
        r = self.run_cq("-p", "hi", QWEN_BACKEND="evren", EVREN_API_KEY="evren_llm_good",
                        CLAUDE_CODE_ENTRYPOINT="desktop", CLAUDE_CODE_OAUTH_TOKEN="parent", ANTHROPIC_API_KEY="parent")
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertNotIn("dots-ocr", r.stdout)
        e = self.claude_call()["env"]
        for k in ("CLAUDE_CODE_ENTRYPOINT", "CLAUDE_CODE_OAUTH_TOKEN", "ANTHROPIC_API_KEY"):
            self.assertNotIn(k, e)
        self.assertEqual(e["ANTHROPIC_AUTH_TOKEN"], "evren_llm_good")
        self.assertEqual(e["ANTHROPIC_MODEL"], "glm-5.3")  # first non-auto model
        self.assertEqual(e["ANTHROPIC_DEFAULT_HAIKU_MODEL"], "qwen3.8-flash-next")
        self.assertEqual(e["CLAUDE_CODE_MAX_CONTEXT_TOKENS"], "524288")
        self.assertEqual(e["CLAUDE_CODE_ENABLE_GATEWAY_MODEL_DISCOVERY"], "1")
        # remembered for next time
        with open(os.path.join(self.cfg, ".last-model-evren")) as f:
            self.assertEqual(f.read().strip(), "glm-5.3")

    def test_evren_context_from_list_card_and_auto(self):
        self.run_cq("-p", "x", QWEN_BACKEND="evren", EVREN_API_KEY="evren_llm_good", QWEN_REMOTE_MODEL="auto")
        e = self.claude_call()["env"]
        self.assertEqual(e["CLAUDE_CODE_MAX_CONTEXT_TOKENS"], "32768")
        self.assertEqual(e["ANTHROPIC_DEFAULT_HAIKU_MODEL"], "auto")
        self.run_cq("-p", "x", QWEN_BACKEND="evren", EVREN_API_KEY="evren_llm_good", QWEN_REMOTE_MODEL="qwen3.8-flash-next")
        self.assertEqual(self.claude_call()["env"]["CLAUDE_CODE_MAX_CONTEXT_TOKENS"], "262144")

    def test_evren_bad_key(self):
        r = self.run_cq("-p", "x", QWEN_BACKEND="evren", EVREN_API_KEY="evren_llm_bad")
        self.assertEqual(r.returncode, 1)
        self.assertIn("HTTP 401", r.stdout)

    def test_evren_terms_not_accepted_noninteractive(self):
        Mock.state["accepted"] = False
        r = self.run_cq("-p", "x", QWEN_BACKEND="evren", EVREN_API_KEY="evren_llm_good")
        self.assertEqual(r.returncode, 1)
        self.assertIn("not accepted yet", r.stdout)
        self.assertIn("QWEN_ACCEPT_TERMS=1", r.stdout)
        self.assertEqual(Mock.state["accept_calls"], [])

    def test_evren_terms_accept_by_env(self):
        Mock.state["accepted"] = False
        r = self.run_cq("-p", "x", QWEN_BACKEND="evren", EVREN_API_KEY="evren_llm_good", QWEN_ACCEPT_TERMS="1")
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertEqual(Mock.state["accept_calls"], [{"version": 4}])
        self.assertEqual(self.claude_call()["env"]["ANTHROPIC_MODEL"], "glm-5.3")

    def test_evren_terms_declined_by_env(self):
        Mock.state["accepted"] = False
        r = self.run_cq("-p", "x", QWEN_BACKEND="evren", EVREN_API_KEY="evren_llm_good", QWEN_ACCEPT_TERMS="0")
        self.assertEqual(r.returncode, 1)
        self.assertIn("Not accepted", r.stdout)
        self.assertEqual(Mock.state["accept_calls"], [])

    def test_no_key_noninteractive(self):
        r = self.run_cq("-p", "x", QWEN_BACKEND="evren")
        self.assertEqual(r.returncode, 1)
        self.assertIn("no terminal", r.stdout)

    def test_custom_provider_with_file_key(self):
        os.makedirs(self.cfg)
        keyf = os.path.join(self.tmp, "my key.txt")
        with open(keyf, "w") as f:
            f.write("  evren_llm_good \n")
        with open(self.env["CLAUDE_QWEN_PROVIDERS"], "w") as f:
            f.write("# comment\nmine  http://127.0.0.1:%d  file:%s\n" % (self.api_port, keyf))
        r = self.run_cq("-p", "x", QWEN_BACKEND="mine", QWEN_NO_EVREN="1")
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertEqual(self.claude_call()["env"]["ANTHROPIC_AUTH_TOKEN"], "evren_llm_good")

    # --- interactive key prompt (needs a pty) ---
    @unittest.skipIf(IS_WIN, "pty is POSIX-only")
    def test_interactive_key_prompt_terms_and_revoked_key(self):
        import pty
        import select

        def drive(answers, extra):
            pid, fd = pty.fork()
            if pid == 0:
                os.execve(sys.executable, [sys.executable, SCRIPT], dict(self.env, PAGER="cat", **extra))
            out, pending = b"", list(answers)
            deadline = time.time() + 60
            while time.time() < deadline:
                r, _, _ = select.select([fd], [], [], 0.2)
                if r:
                    try:
                        chunk = os.read(fd, 4096)
                    except OSError:
                        break
                    if not chunk:
                        break
                    out += chunk
                if pending and pending[0][0].encode() in out.split(b"<<SENT>>")[-1]:
                    os.write(fd, (pending.pop(0)[1] + "\n").encode())
                    out += b"<<SENT>>"
            os.waitpid(pid, 0)
            return out.decode("utf-8", "replace")

        Mock.state["accepted"] = False
        out = drive([("API key (hidden", "evren_plt_x"), ("API key (hidden", "evren_llm_bad"), ("API key (hidden", "evren_llm_good"),
                     ("Show the terms", "y"), ("Accept the EVREN", "y"), ("Start with", "2"), ("Skip all", "")],
                    {"QWEN_BACKEND": "evren"})
        self.assertIn("evren_plt_", out)
        self.assertIn("rejected this key (401)", out)
        self.assertIn("TERMS TEXT", out)
        self.assertEqual(Mock.state["accept_calls"], [{"version": 4}])
        keyf = os.path.join(self.cfg, "evren.key")
        self.assertEqual(os.stat(keyf).st_mode & 0o777, 0o600)
        self.assertEqual(self.claude_call()["env"]["ANTHROPIC_MODEL"], "qwen3.8-flash-next")
        # a revoked saved key is asked again
        with open(keyf, "w") as f:
            f.write("evren_llm_revoked\n")
        out = drive([("API key (hidden", "evren_llm_good"), ("Start with", ""), ("Skip all", "")], {"QWEN_BACKEND": "evren"})
        self.assertIn("rejected the saved key", out)
        self.assertIn("[2]", out, "menu defaults to the model picked last time")
        with open(keyf) as f:
            self.assertEqual(f.read().strip(), "evren_llm_good")

    # --- download ---
    def test_download_with_resume(self):
        out = os.path.join(self.data, "models", "small.Q4.gguf")
        with open(out + ".part", "wb") as f:
            f.write(Mock.blob[:1000])  # interrupted earlier
        r = self.run_cq("download", "org/repo", "small.Q4.gguf")
        self.assertEqual(r.returncode, 0, r.stdout)
        with open(out, "rb") as f:
            self.assertEqual(f.read(), Mock.blob)
        self.assertFalse(os.path.exists(out + ".part"))
        self.assertIn("small.Q4.gguf", self.run_cq("models").stdout)


if __name__ == "__main__":
    unittest.main()
