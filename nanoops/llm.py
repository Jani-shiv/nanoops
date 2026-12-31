"""Optional local model via llama.cpp. Absent model = rules-only, still works."""
import os, shutil, subprocess

MODEL = os.environ.get("NANOOPS_MODEL", "/opt/nanoops/model.gguf")
BIN = os.environ.get("NANOOPS_LLAMA", "llama-cli")

def available() -> bool:
    return os.path.exists(MODEL) and shutil.which(BIN) is not None

def ask_model(prompt: str, timeout=120) -> str | None:
    if not available():
        return None
    full = ("<|im_start|>system\nYou are NanoOps, an offline DevOps assistant. "
            "Answer briefly and practically. If unsure, say so. Never invent commands you are not sure about.<|im_end|>\n"
            f"<|im_start|>user\n{prompt}<|im_end|>\n<|im_start|>assistant\n")
    try:
        r = subprocess.run([BIN, "-m", MODEL, "-p", full, "-n", "256", "-c", "2048",
                            "--temp", "0.2", "--no-display-prompt", "-t", str(os.cpu_count() or 2)],
                           capture_output=True, text=True, timeout=timeout)
        out = r.stdout.strip().split("<|im_end|>")[0].strip()
        return out or None
    except Exception:
        return None
