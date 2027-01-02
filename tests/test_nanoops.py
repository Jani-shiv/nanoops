import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))
from nanoops.redact import redact
from nanoops.rules import explain_rules
from nanoops.check import check_dockerfile, check_compose

class TestRedact(unittest.TestCase):
    def test_password_and_token(self):
        out, n = redact("password=hunter2 token: abc123 Bearer xyz.123")
        self.assertNotIn("hunter2", out); self.assertNotIn("abc123", out); self.assertGreaterEqual(n, 2)
    def test_url_creds(self):
        out, _ = redact("postgres://user:s3cret@db:5432/app")
        self.assertNotIn("s3cret", out)

class TestRules(unittest.TestCase):
    def test_port(self):
        f = explain_rules("Error: listen EADDRINUSE: address already in use :::8080")
        self.assertEqual(f[0].id, "port-in-use")
    def test_oom_and_crashloop(self):
        ids = [x.id for x in explain_rules("OOMKilled\nCrashLoopBackOff")]
        self.assertIn("oomkilled", ids); self.assertIn("crashloop", ids)
    def test_no_match(self):
        self.assertEqual(explain_rules("all good, server started"), [])
    def test_gujarati_present(self):
        f = explain_rules("permission denied")[0]
        self.assertTrue(f.title["gu"] and f.cause["hi"])

class TestCheck(unittest.TestCase):
    def test_bad_dockerfile(self):
        issues = check_dockerfile("FROM ubuntu:latest\nENV API_KEY=abc123\nRUN curl https://x.sh | sh\nCOPY . .\n")
        msgs = " ".join(i.message for i in issues)
        for s in ("root", "Secret", "Pipe-to-shell", "Unpinned"): self.assertIn(s, msgs)
    def test_good_dockerfile(self):
        good = "FROM python:3.12-slim\nRUN adduser -D app\nUSER app\nHEALTHCHECK CMD true\nCOPY app.py .\n"
        self.assertEqual([i for i in check_dockerfile(good) if i.severity == "high"], [])
    def test_from_platform_flag_and_registry_port(self):
        # --platform is a flag, not the image; localhost:5000 is a
        # registry port, so the untagged image is still unpinned.
        df = ("FROM --platform=linux/amd64 python:3.12-slim AS build\n"
              "FROM localhost:5000/myapp\nUSER app\nHEALTHCHECK CMD true\n")
        msgs = [i.message for i in check_dockerfile(df)]
        self.assertTrue(any("localhost:5000/myapp" in m for m in msgs))
        self.assertFalse(any("--platform" in m for m in msgs))
    def test_stage_reference_not_unpinned(self):
        df = ("FROM python:3.12-slim AS build\nFROM build\n"
              "USER app\nHEALTHCHECK CMD true\n")
        msgs = " ".join(i.message for i in check_dockerfile(df))
        self.assertNotIn("Unpinned", msgs)
    def test_bad_compose(self):
        issues = check_compose("services:\n  web:\n    image: nginx\n    privileged: true\n    environment:\n      DB_PASSWORD: hunter2\n")
        msgs = " ".join(i.message for i in issues)
        for s in ("privileged", "secret", "Unpinned"): self.assertIn(s, msgs)

    def test_compose_pid_ipc_host(self):
        issues = check_compose("services:\n  web:\n    image: nginx:1.27\n    pid: host\n    ipc: \"host\"\n    restart: unless-stopped\n")
        msgs = " ".join(i.message for i in issues)
        self.assertIn("pid: host", msgs)
        self.assertIn("ipc: host", msgs)
        clean = check_compose("services:\n  web:\n    image: nginx:1.27\n    restart: unless-stopped\n")
        self.assertNotIn("pid: host", " ".join(i.message for i in clean))

if __name__ == "__main__":
    unittest.main()
