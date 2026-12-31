![NanoOps — The Daily Build](assets/banner.png)

# NanoOps 🩺

**Offline DevOps doctor in one small Docker image.** Explain errors, check your
Dockerfile/compose, ask questions — in English, Gujarati or Hindi. No API key,
no account, and your logs never leave your machine.

```bash
# Why did my container die?
docker logs myapp | docker run --rm -i jani712/nanoops explain

# Is my Dockerfile/compose safe and small?
docker run --rm -v "$PWD:/work" jani712/nanoops check

# Ask anything (local model, offline)
docker run --rm jani712/nanoops ask "why does my container exit with code 137?"

# Gujarati / Hindi
docker logs myapp | docker run --rm -i jani712/nanoops --lang gu explain
```

## How it works

1. **Secrets are redacted first** — passwords, tokens, JWTs, DB URLs are masked
   before anything is analysed.
2. **Rules diagnose, the model explains.** Deterministic rules catch known
   failures (port in use, OOMKilled, CrashLoopBackOff, permission denied, DNS,
   image pull, disk full, wrong architecture, DB auth, expired certs…) with a
   root cause and concrete fix commands. A tiny local model
   (SmolLM2-360M via llama.cpp) only handles what rules don't recognise — so a
   small model can't invent a wrong diagnosis for common errors.
3. **Fully offline at runtime.** The model is baked into the image.

## Tags

| Tag | Model | Image size (target) |
|---|---|---|
| `latest` | SmolLM2-360M Q4_K_M | ~330MB |
| `nano` | SmolLM2-135M Q4_K_M | ~165MB |

## Honest limits

NanoOps is not a general chatbot and not a cluster agent. It does not connect
to your cluster or cloud. For deep Kubernetes investigation, tools like
K8sGPT/HolmesGPT go further (they need cluster access and usually a cloud
model). NanoOps is the thing you run in 5 seconds on a laptop, a server, or an
air-gapped box, with logs you'd never paste into a website.

## Build it yourself

```bash
docker build -t nanoops .
docker build --build-arg MODEL_URL=https://huggingface.co/bartowski/SmolLM2-135M-Instruct-GGUF/resolve/main/SmolLM2-135M-Instruct-Q4_K_M.gguf -t nanoops:nano .
```

Rules-only mode (no model) also works: `python3 -m nanoops explain` from a clone.

## License

MIT. Model: SmolLM2 by Hugging Face (Apache-2.0), GGUF quant by bartowski.
Runtime: llama.cpp (MIT).
