# Proveedores de IA y límites conocidos (`v6.2.0`)

Las cuotas gratuitas cambian con frecuencia según la política de cada servicio. Michiflin usa topes internos aproximados para repartir carga, **nunca** como garantía de disponibilidad ilimitada. Ante `429`, claves rechazadas o modelos retirados, se pausa solo ese modelo/proveedor y el bot hace relevo automático.

> **English:** see [AI_PROVIDERS.md](AI_PROVIDERS.md).

## Pasarelas gratuitas (`FREE_GATEWAYS=1`)

| Clave | Endpoint | Autenticación | Detalles / notas |
|---|---|---|---|
| `ovh` | `https://oai.endpoints.kepler.ai.cloud.ovh.net/v1` | Anónima (sin clave) | `Qwen3.6-27B`, `gpt-oss-120b`. Límite ~2 req/min por IP/modelo. Nunca pongas clave paga de OVH. |
| `kilo` | `https://api.kilo.ai/api/gateway` | Anónima o `KILO_API_KEY` | Modelos gratuitos de chat y código (`200 req/h/IP`). |
| `blockrun` | `https://blockrun.ai/v1` | Anónima (sin clave) | Añadido en `v6.2.0`: `nvidia/nemotron-3.5-bolt`, `nvidia/nemotron-3.5-lightning`, `stepfun/step-5-preview`, `thinkingmachines/inkling-2-small`. Puede devolver `429` en picos de demanda. |
| `llm7` | `https://api.llm7.io/v1` | `LLM7_API_KEY` *(requerida desde 20/11/2026)* | `mistral-Nemo-Instruct-2407`, `codestral-latest`, `gpt-oss:20b`. |

## Proveedores con clave gratuita (Secrets / `.env`)

Activa los que quieras (si falta la clave, el proveedor queda inactivo sin error):

- **Gemini** (`GEMINI_API_KEY`) — texto, visión, PDF/documentos y audio.
- **Groq** (`GROQ_API_KEY`) — inferencia ultrarrápida en modelos abiertos.
- **Mistral** (`MISTRAL_API_KEY`) — plan gratuito de chat y código.
- **Z.AI** (`ZAI_API_KEY`) — solo variantes Flash gratuitas.
- **OpenRouter** (`OPENROUTER_API_KEY`) — rutas `openrouter/free` **sin respaldo pago**.
- **Cloudflare Workers AI** (`CLOUDFLARE_ACCOUNT_ID`, `CLOUDFLARE_AI_TOKEN`) — presupuesto conservador (`CLOUDFLARE_ESTIMATED_NEURONS=7500`).
- **BazaarLink** (`BAZAARLINK_API_KEY`) y **OrcaRouter** (`ORCAROUTER_API_KEY`).
- **NVIDIA NIM** (`NVIDIA_API_KEY`, opcional, desde `v6.0.0`).
- **Cohere** (`COHERE_API_KEY`, opcional, desde `v6.0.0`).
- **SambaNova** (`SAMBANOVA_API_KEY`, opcional) — tope conservador de `20 req/día/modelo` (`DeepSeek-V3.1`, `Meta-Llama-3.3-70B-Instruct`, `gpt-oss-120b`).

## IA local GGUF (pruebas acotadas)

Soporta `Qwen 3.5 4B` GGUF en CPU mediante `tools/local_gguf_session.sh` sobre loopback o socket Unix protegido. Viene **desactivada por defecto** en producción (`LOCAL_GGUF_ENABLED=0`). Consulta [local-gguf.es.md](local-gguf.es.md).

## Proveedores personalizados (`EXTRA_PROVIDERS`)

Solo se aceptan endpoints HTTPS OpenAI-compatibles cuyo host exacto figure en `AI_EXTRA_ALLOWED_HOSTS`. Se rechazan IPs literales, credenciales embebidas, puertos no estándar, parámetros, fragmentos y redirecciones HTTP.

## Servicios retirados o excluidos

- **GitHub Models (`ghmodels`):** retirado por defecto en `v6.0.0` (`ENABLE_RETIRED_GHMODELS=0`).
- **AI Horde texto (`oai.aihorde.net/v1`):** no activado por defecto porque ejecuta los prompts en GPUs de voluntarios (menor privacidad y colas lentas en modelos grandes).
- **KeylessAI (`keylessai.thryx.workers.dev`):** fuera de línea (`ConnectionError` en dic. 2026).
- **API oficial de DeepSeek / Cerebras:** excluidos por requerir pago o pruebas temporales con tarjeta.

## Recordatorio de privacidad

Todo prompt, adjunto o código enviado a un proveedor remoto sale del servidor bajo los términos de ese proveedor. Nunca envíes contraseñas, claves privadas ni datos personales sensibles.
