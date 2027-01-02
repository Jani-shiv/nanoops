"""Static checks for Dockerfile + compose. Stdlib only, no YAML dependency."""
import re
from dataclasses import dataclass
from pathlib import Path

@dataclass
class Issue:
    severity: str  # high|medium|low
    where: str
    message: str
    fix: str

def _image_pinned(img: str) -> bool:
    """True when img carries a non-latest tag or a digest.

    A colon before the last slash is a registry port
    (localhost:5000/myapp), not a tag.
    """
    if "@" in img:
        return True
    last = img.rsplit("/", 1)[-1]
    if ":" not in last:
        return False
    return last.rsplit(":", 1)[-1].lower() != "latest"


def _from_image(line: str) -> str:
    """Image from a FROM line, skipping flags like --platform=linux/amd64."""
    parts = line.split()[1:]
    while parts and parts[0].startswith("--"):
        flag = parts.pop(0)
        if "=" not in flag and parts:
            parts.pop(0)  # flag value, e.g. --platform linux/amd64
    return parts[0] if parts else ""


def check_dockerfile(text: str, name="Dockerfile") -> list[Issue]:
    issues, lines = [], text.splitlines()
    froms = [l for l in lines if re.match(r"\s*FROM\s+", l, re.I)]
    stages = set()
    for l in froms:
        m = re.search(r"\sAS\s+(\S+)\s*$", l, re.I)
        if m:
            stages.add(m.group(1).lower())
    for l in froms:
        img = _from_image(l)
        if img and img.lower() != "scratch" and img.lower() not in stages \
                and not _image_pinned(img):
            issues.append(Issue("medium", name, f"Unpinned base image '{img}' — builds can change overnight.", "Pin a version tag (or digest), e.g. python:3.12-slim."))
        if any(b in img.lower() for b in ("ubuntu", "debian")) and "slim" not in img.lower():
            issues.append(Issue("low", name, f"Full base '{img}' makes a big image.", "Use a slim/alpine variant or multi-stage build."))
    if not re.search(r"^\s*USER\s+(?!root\b|0\b)\S+", text, re.I | re.M):
        issues.append(Issue("high", name, "Container runs as root (no non-root USER).", "Add: RUN adduser -D app && USER app"))
    if re.search(r"^\s*ADD\s+(?!https?://)", text, re.I | re.M):
        issues.append(Issue("low", name, "ADD used for local files.", "Prefer COPY (ADD silently extracts tarballs)."))
    if re.search(r"apt(-get)?\s+install", text) and "/var/lib/apt/lists" not in text:
        issues.append(Issue("low", name, "apt cache not cleaned — image bigger than needed.", "Append: && rm -rf /var/lib/apt/lists/*"))
    if re.search(r"(curl|wget)[^|]*\|\s*(sh|bash)", text):
        issues.append(Issue("high", name, "Pipe-to-shell install (curl | sh) — unverified code runs at build time.", "Download, verify checksum, then run."))
    for m in re.finditer(r"^\s*(ENV|ARG)\s+(\w*(PASSWORD|SECRET|TOKEN|API_KEY)\w*)\s*=\s*\S+", text, re.I | re.M):
        issues.append(Issue("high", name, f"Secret baked into image via {m.group(1)} {m.group(2)}.", "Pass secrets at runtime / BuildKit --mount=type=secret."))
    if re.search(r"chmod\s+(-R\s+)?777", text):
        issues.append(Issue("medium", name, "chmod 777 — world-writable files.", "Give ownership to the app user instead."))
    if re.search(r"^\s*COPY\s+\.\s+\.", text, re.I | re.M):
        issues.append(Issue("medium", name, "COPY . . copies everything (check .dockerignore exists).", "Add .dockerignore (.git, node_modules, .env) and copy only what's needed."))
    if not re.search(r"^\s*HEALTHCHECK", text, re.I | re.M):
        issues.append(Issue("low", name, "No HEALTHCHECK.", "Add HEALTHCHECK so orchestrators know real health."))
    if len(froms) == 1 and re.search(r"(gcc|build-essential|make|git)\b", text):
        issues.append(Issue("medium", name, "Build tools in final image (single stage).", "Use multi-stage: build in stage 1, copy only the artifact."))
    return issues

def check_compose(text: str, name="docker-compose.yml") -> list[Issue]:
    issues = []
    if re.search(r"privileged:\s*true", text):
        issues.append(Issue("high", name, "privileged: true — container ≈ root on host.", "Remove it; add only the specific cap_add needed."))
    if "docker.sock" in text:
        issues.append(Issue("high", name, "Docker socket mounted — full control of host Docker.", "Avoid; if required, use a read-only socket proxy."))
    if re.search(r"network_mode:\s*[\"']?host", text):
        issues.append(Issue("medium", name, "network_mode: host — no network isolation.", "Use a bridge network and publish only needed ports."))
    if re.search(r"^\s*pid:\s*[\"']?host\b", text, re.M):
        issues.append(Issue("high", name, "pid: host — container sees/signals every host process.", "Remove it; share a PID namespace only with a sidecar that truly needs it."))
    if re.search(r"^\s*ipc:\s*[\"']?host\b", text, re.M):
        issues.append(Issue("medium", name, "ipc: host — shared memory with the host, no IPC isolation.", "Remove it; use ipc: shareable/private between services instead."))
    for m in re.finditer(r"image:\s*(\S+)", text):
        img = m.group(1).strip("\"'")
        if not _image_pinned(img):
            issues.append(Issue("medium", name, f"Unpinned image '{img}'.", "Pin a version tag."))
    if re.search(r"(PASSWORD|SECRET|TOKEN|API_KEY)\s*[:=]\s*[\"']?(?!\$\{)[A-Za-z0-9_\-]{4,}", text):
        issues.append(Issue("high", name, "Plaintext secret in compose file.", "Use ${VAR} from .env (git-ignored) or Docker secrets."))
    if "restart:" not in text:
        issues.append(Issue("low", name, "No restart policy.", "Add restart: unless-stopped for long-running services."))
    if re.search(r"ports:", text) and re.search(r"[\"']?\d+:\d+[\"']?", text) and "127.0.0.1:" not in text:
        issues.append(Issue("low", name, "Ports published on all interfaces (0.0.0.0).", "Bind local-only services with 127.0.0.1:<port>:<port>."))
    return issues

def check_path(path: Path) -> list[Issue]:
    issues = []
    targets = [path] if path.is_file() else sorted(
        p for p in path.iterdir() if p.name.startswith("Dockerfile") or p.name in
        ("docker-compose.yml", "docker-compose.yaml", "compose.yml", "compose.yaml"))
    for t in targets:
        text = t.read_text(errors="ignore")
        issues += check_compose(text, t.name) if "compose" in t.name else check_dockerfile(text, t.name)
    return issues
