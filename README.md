# CV Management

The frontend and backend run with Docker Compose. Qwen runs separately in WSL
through vLLM so model weights and CUDA are not included in the application
containers.

## Architecture

```text
browser -> frontend :5173 -> backend :8000 -> vLLM :8100
                              |            -> selected merged CV model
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

Create each merged checkpoint once after training or replacing its adapter:

```bash
uv pip install --python ~/.venvs/vllm/bin/python peft accelerate
~/.venvs/vllm/bin/python scripts/merge_cv_model.py qwen25
~/.venvs/vllm/bin/python scripts/merge_cv_model.py qwen3
```

Then start vLLM in the first WSL terminal:

```bash
source ~/.venvs/vllm/bin/activate

scripts/start_vllm.sh qwen25

# Or use the Qwen3 model:
scripts/start_vllm.sh qwen3
```

Verify it from a second terminal:

```bash
curl http://127.0.0.1:8100/v1/models \
  -H 'Authorization: Bearer local-vllm-key'
```

## Start the application

Set the matching backend profile, then start the application:

```bash
CV_MODEL_PROFILE=qwen25 docker compose up --build

# Or, when vLLM is running Qwen3:
CV_MODEL_PROFILE=qwen3 docker compose up --build
```

The default is Qwen2.5. Each profile has a matching served name
(`cv-qwen25` or `cv-qwen3`) so a server/backend mismatch fails clearly instead
of silently applying the wrong generation settings. Qwen2.5 uses deterministic
decoding. Qwen3 uses its notebook sampling settings with thinking disabled.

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
