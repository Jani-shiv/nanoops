# NanoOps — offline DevOps doctor in one small image.
# Default model: SmolLM2-360M Q4_K_M (~271MB). Nano variant (~105MB model):
#   docker build --build-arg MODEL_URL=https://huggingface.co/bartowski/SmolLM2-135M-Instruct-GGUF/resolve/main/SmolLM2-135M-Instruct-Q4_K_M.gguf -t nanoops:nano .
ARG MODEL_URL=https://huggingface.co/bartowski/SmolLM2-360M-Instruct-GGUF/resolve/main/SmolLM2-360M-Instruct-Q4_K_M.gguf

# Stage 1: build llama.cpp (static, CLI only)
FROM alpine:3.20 AS llama
RUN apk add --no-cache build-base cmake git linux-headers
RUN git clone --depth 1 https://github.com/ggml-org/llama.cpp /src \
 && cmake -S /src -B /src/build -DCMAKE_BUILD_TYPE=Release \
      -DBUILD_SHARED_LIBS=OFF -DLLAMA_CURL=OFF -DGGML_NATIVE=OFF \
 && cmake --build /src/build --target llama-cli -j"$(nproc)" \
 && strip /src/build/bin/llama-cli

# Stage 2: fetch the model (build-time only; runtime is fully offline)
FROM alpine:3.20 AS model
ARG MODEL_URL
RUN apk add --no-cache wget ca-certificates \
 && wget -q -O /model.gguf "$MODEL_URL" \
 && ls -lh /model.gguf

# Stage 3: runtime — Python stdlib only, no pip packages
FROM python:3.12-alpine
RUN adduser -D nanoops
COPY --from=llama /src/build/bin/llama-cli /usr/local/bin/llama-cli
COPY --from=model /model.gguf /opt/nanoops/model.gguf
COPY nanoops /opt/nanoops/nanoops
ENV PYTHONPATH=/opt/nanoops NANOOPS_MODEL=/opt/nanoops/model.gguf
USER nanoops
WORKDIR /work
ENTRYPOINT ["python3", "-m", "nanoops"]
CMD ["--help"]
