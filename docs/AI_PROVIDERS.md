# AI providers and known limits (`v6.2.0`)

Free-tier quotas change frequently and depend on each provider's current policy. Michiflin treats internal ceilings as approximate load-sharing limits, never as guarantees of unlimited availability. Rate limits (`429`), rejected keys, and retired models pause only the affected model/provider and allow automatic fallback.

> **Espa&ntilde;ol:** consulta [AI_PROVIDERS.es.md](AI_PROVIDERS.es.md).

## Keyless free gateways (`FREE_GATEWAYS=1`)

| Key | Endpoint | Auth | Highlights / notes |
|---|---|---|---|
| `ovh` | `https://oai.endpoints.kepler.ai.cloud.ovh.net/v1` | Anonymous (no key) | `Qwen3.6-27B`, `gpt-oss-120b`. Rate-limited per IP/model (~2 req/min). Never attach a paid OVH key. |
| `kilo` | `https://api.kilo.ai/api/gateway` | Anonymous or `KILO_API_KEY` | Free-only coding/chat models (`200 req/h/IP`). Optional key adds account tracking. |
| `blockrun` | `https://blockrun.ai/v1` | Anonymous (no key) | Added in `v6.2.0`: `nvidia/nemotron-3.5-bolt`, `nvidia/nemotron-3.5-lightning`, `stepfun/step-5-preview`, `thinkingmachines/inkling-2-small`. Free capacity can return `429` during peak load. |
| `llm7` | `https://api.llm7.io/v1` | `LLM7_API_KEY` *(required since 2026-11-20)* | `mistral-Nemo-Instruct-2407`, `codestral-latest`, `gpt-oss:20b`. Create a free dashboard token. |

## API-key hosted free tiers

Configure any subset via environment variables / GitHub Actions Secrets (empty keys stay disabled):

- **Gemini** (`GEMINI_API_KEY`) — text, vision, PDF/documents, and audio input.
- **Groq** (`GROQ_API_KEY`) — low-latency inference on open-weight models.
- **Mistral** (`MISTRAL_API_KEY`) — chat and coding free tier.
- **Z.AI** (`ZAI_API_KEY`) — free Flash variants only.
- **OpenRouter** (`OPENROUTER_API_KEY`) — `openrouter/free` routes with **no paid fallback**.
- **Cloudflare Workers AI** (`CLOUDFLARE_ACCOUNT_ID`, `CLOUDFLARE_AI_TOKEN`) — tracked against conservative daily neuron budget (`CLOUDFLARE_ESTIMATED_NEURONS=7500`).
- **BazaarLink** (`BAZAARLINK_API_KEY`) & **OrcaRouter** (`ORCAROUTER_API_KEY`).
- **NVIDIA NIM** (`NVIDIA_API_KEY`, optional, added in `v6.0.0`).
- **Cohere** (`COHERE_API_KEY`, optional, added in `v6.0.0`).
- **SambaNova** (`SAMBANOVA_API_KEY`, optional) — conservative `20 req/day/model` ceiling (`DeepSeek-V3.1`, `Meta-Llama-3.3-70B-Instruct`, `gpt-oss-120b`).

## Local GGUF model (bounded test mode)

Optional CPU local inference (`Qwen 3.5 4B` GGUF) is supported through `tools/local_gguf_session.sh` on loopback or a protected Unix socket. It is **disabled by default** in normal production deployments (`LOCAL_GGUF_ENABLED=0`). See [local-gguf.es.md](local-gguf.es.md).

## Custom endpoints (`EXTRA_PROVIDERS`)

`EXTRA_PROVIDERS` accepts OpenAI-compatible JSON provider entries **only** when the exact HTTPS host in `base_url` is allowlisted in `AI_EXTRA_ALLOWED_HOSTS`. IP literals, embedded credentials, nonstandard ports, query strings, fragments, and HTTP redirects are rejected.

## Retired or excluded services

- **GitHub Models (`ghmodels`):** retired by default in `v6.0.0` (`ENABLE_RETIRED_GHMODELS=0`).
- **AI Horde text (`oai.aihorde.net/v1`):** not enabled as a default text backend because prompts execute on volunteer GPUs (weaker privacy and slow queues for large models).
- **KeylessAI (`keylessai.thryx.workers.dev`):** unreachable (`ConnectionError` during Dec 2026 audit).
- **DeepSeek official API / Cerebras / paid tiers:** excluded because they require paid billing or expiring trials.

## Privacy reminder

Prompts, attachments, and code sent to a hosted provider leave the Michiflin host under that provider's terms. Never include passwords, private keys, tokens, or sensitive personal records.
