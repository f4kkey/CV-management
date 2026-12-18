# CV Management

The frontend and backend run with Docker Compose. Extraction can use local Qwen
served by vLLM in WSL or a hosted API. Model weights and CUDA are external to
the application containers.

## Architecture

```text
browser -> frontend :5173 -> backend :8000 -> vLLM :8100
                              |            -> hosted extraction API
                              +-> MinIO :9000
                              +-> configured PostgreSQL database
```

For PDFs sent to a hosted provider, the backend renders every page and sends the
ordered images to its vision model. It requests the full CV profile in one call
when the images fit the provider's limits. For local vLLM, the backend reads PDFs
using native text with OCR fallback. TXT and Markdown continue through the text
reader. Text extraction sends four section tasks and verifies values against the
reader output.

## One-time configuration

Create the ignored environment files:

```bash
cp .env.example .env
cp backend/.env.example backend/.env
```

Set the PostgreSQL URL and use the same MinIO credentials in both files. When
using the previous Windows configuration, its `.env` values can be reused. The
Docker backend receives its vLLM URL from `compose.yaml`.

## Select the extraction provider

Set one `EXTRACTION_MODEL_PROVIDER` value in the ignored `backend/.env` file.
Set credentials for the selected provider. The backend sends rendered PDF pages
or indexed TXT/Markdown text to that provider.

| Value | Model for PDFs | Model for TXT/Markdown | Credentials |
| --- | --- | --- | --- |
| `vllm` | `cv-qwen25` via the reader | `cv-qwen25` | `VLLM_API_KEY` and a running vLLM server |
| `gemini` | `gemini-3.5-flash-lite` | Same model | `GEMINI_API_KEY` |
| `groq` | `qwen/qwen3.8-27b` | `openai/gpt-oss-20b` | `GROQ_API_KEY` |
| `openrouter` | `nvidia/nemotron-3.5-super-vl:free` | Same model | `OPENROUTER_API_KEY` |
| `cloudflare` | `@cf/meta/llama-4-scout-17b-16e-instruct` | `@cf/meta/llama-3.3-70b-instruct-fp8-fast` | `CLOUDFLARE_API_TOKEN`, `CLOUDFLARE_ACCOUNT_ID` |

See `backend/.env.example` for the corresponding model-name variables. After
building this backend once, apply environment changes with
`docker compose up -d --no-deps --force-recreate backend`. For local Qwen,
start vLLM as below and select the matching `CV_MODEL_PROFILE`.

A hosted PDF usually makes one API request. Groq sends at most two pages per request
under the account's vision token budget, and request-size limits may require
more page groups. The backend sends groups in order and merges their profiles.
Hosted extraction retries HTTP 503 twice and reports HTTP 429 as a quota or rate-limit error. Use synthetic or anonymized
CVs when testing on hosted services.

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

On local Docker startup, FastAPI creates the missing accounts listed in
`backend/src/thesis_backend/bootstrap_accounts.py`. That file lists the initial
username, password, and role. Existing accounts retain their credentials and
settings. Set `BOOTSTRAP_LOCAL_ACCOUNTS=false` to disable the local sample accounts.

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
