# CV Management

The frontend and backend run with Docker Compose. Qwen runs separately in WSL
through vLLM so model weights and CUDA are not included in the application
containers.

## Architecture

```text
browser -> frontend :5173 -> backend :8000 -> vLLM :8100
                              |            -> merged Qwen3 0.6B CV model
                              +-> MinIO :9000
                              +-> configured PostgreSQL database
```

The backend reads PDF/TXT/Markdown documents, builds section-specific extraction
tasks, sends up to four concurrent JSON-schema requests to vLLM, merges the
responses, and rejects values that cannot be copied from the reader text.

## One-time configuration

Create the ignored environment files:

```bash
cp .env.example .env
cp backend/.env.example backend/.env
```

Set the PostgreSQL URL and use the same MinIO credentials in both files. When
using the previous Windows configuration, its `.env` values can be reused. The
Docker backend receives its vLLM URL from `compose.yaml`.

## Start vLLM

Create the merged checkpoint once after training or replacing the adapter:

```bash
uv pip install --python ~/.venvs/vllm/bin/python peft accelerate
~/.venvs/vllm/bin/python scripts/merge_cv_model.py
```

Then start vLLM in the first WSL terminal:

```bash
source ~/.venvs/vllm/bin/activate

vllm serve ~/models/qwen3-cv-4task/merged \
  --served-model-name cv-document-lora \
  --host 0.0.0.0 \
  --port 8100 \
  --api-key local-vllm-key \
  --gpu-memory-utilization 0.80 \
  --max-model-len 8192 \
  --generation-config vllm \
  --enable-prefix-caching
```

Verify it from a second terminal:

```bash
curl http://127.0.0.1:8100/v1/models \
  -H 'Authorization: Bearer local-vllm-key'
```

## Start the application

With vLLM still running:

```bash
docker compose up --build
```

Open <http://localhost:5173>. Backend documentation is available at
<http://localhost:8000/docs> and MinIO's console at
<http://localhost:9001>.

Stop the application with `Ctrl+C`, then `docker compose down`. Stop vLLM with
`Ctrl+C` in its terminal.

## Tests

```bash
cd backend
uv run pytest -q
```
