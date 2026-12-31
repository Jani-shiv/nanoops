import argparse, json, sys
from pathlib import Path
from .redact import redact
from .rules import explain_rules
from .check import check_path
from . import llm

LANGS = {"en": "English", "gu": "Gujarati (Roman script)", "hi": "Hindi (Roman script)"}
T = {
 "en": dict(problem="Problem", cause="Cause", fix="Fix", evidence="Evidence", none="No known pattern matched.",
            redacted="secrets redacted before analysis", check_ok="No issues found. Nice and clean.", score="Health score"),
 "gu": dict(problem="Problem", cause="Karan", fix="Upay", evidence="Puraavo", none="Koi known pattern match nathi thayo.",
            redacted="secrets analysis pela redact karya", check_ok="Koi issue nathi malyo. Saras, clean chhe.", score="Health score"),
 "hi": dict(problem="Problem", cause="Wajah", fix="Upay", evidence="Saboot", none="Koi known pattern match nahi hua.",
            redacted="secrets analysis se pehle redact kiye", check_ok="Koi issue nahi mila. Badhiya, clean hai.", score="Health score"),
}

def cmd_explain(a):
    text = Path(a.file).read_text(errors="ignore") if a.file else (
        " ".join(a.text) if a.text else sys.stdin.read())
    text, n = redact(text)
    findings = explain_rules(text)
    if a.json:
        print(json.dumps({"redacted": n, "findings": [
            {"id": f.id, "title": f.title[a.lang], "cause": f.cause[a.lang],
             "fix": f.fix, "evidence": f.evidence} for f in findings]}, indent=2, ensure_ascii=False))
        return 0 if findings else 1
    t = T[a.lang]
    if n: print(f"🔒 {n} {t['redacted']}\n")
    if not findings:
        print(t["none"])
        if not a.no_ai:
            out = llm.ask_model(f"Explain this DevOps error in {LANGS[a.lang]}, root cause + fix, briefly:\n{text[-3000:]}")
            print(out if out else "(local model not present — rules-only mode)")
        return 1
    for f in findings:
        print(f"❌ {t['problem']}: {f.title[a.lang]}")
        print(f"   {t['evidence']}: {f.evidence}")
        print(f"   {t['cause']}: {f.cause[a.lang]}")
        print(f"   {t['fix']}:")
        for step in f.fix: print(f"     - {step}")
        print()
    return 0

def cmd_check(a):
    issues = check_path(Path(a.path))
    score = max(0, 100 - sum({"high": 25, "medium": 10, "low": 4}[i.severity] for i in issues))
    if a.json:
        print(json.dumps({"score": score, "issues": [vars(i) for i in issues]}, indent=2))
        return 0 if score >= 70 else 1
    t = T[a.lang]
    icon = {"high": "🔴", "medium": "🟠", "low": "🟡"}
    if not issues: print("✅", t["check_ok"])
    for i in issues:
        print(f"{icon[i.severity]} [{i.where}] {i.message}\n   → {i.fix}")
    print(f"\n{t['score']}: {score}/100")
    return 0 if score >= 70 else 1

def cmd_ask(a):
    q, n = redact(" ".join(a.question))
    findings = explain_rules(q)
    if findings:
        return cmd_explain(argparse.Namespace(file=None, text=[q], lang=a.lang, json=False, no_ai=True))
    out = None if a.no_ai else llm.ask_model(f"Answer in {LANGS[a.lang]}, briefly and practically: {q}")
    print(out if out else "Local model not present in this build (rules-only). "
          "Use `explain` with logs or `check` on your Dockerfile/compose.")
    return 0 if out else 1

def main(argv=None):
    p = argparse.ArgumentParser(prog="nanoops", description="Offline DevOps doctor in one small image. Logs never leave your machine.")
    p.add_argument("--lang", choices=["en", "gu", "hi"], default="en", help="en | gu (Gujarati) | hi (Hindi)")
    sub = p.add_subparsers(dest="cmd", required=True)
    e = sub.add_parser("explain", help="Explain logs/errors (stdin, file, or text)")
    e.add_argument("text", nargs="*"); e.add_argument("-f", "--file"); e.add_argument("--json", action="store_true"); e.add_argument("--no-ai", action="store_true")
    e.set_defaults(fn=cmd_explain)
    c = sub.add_parser("check", help="Check Dockerfile/compose for security + size issues")
    c.add_argument("path", nargs="?", default="/work"); c.add_argument("--json", action="store_true")
    c.set_defaults(fn=cmd_check)
    q = sub.add_parser("ask", help="Ask a DevOps question (local model)")
    q.add_argument("question", nargs="+"); q.add_argument("--no-ai", action="store_true")
    q.set_defaults(fn=cmd_ask)
    a = p.parse_args(argv)
    return a.fn(a)

if __name__ == "__main__":
    sys.exit(main())
