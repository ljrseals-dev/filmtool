# Optional language and LLM integration

Filmtool remains local-first. Language preferences and model assistance are
opt-in and disabled by default. No language service or model is contacted merely
by installing or importing Filmtool.

## Language preferences

`LanguageSettings` validates practical BCP-47 tags and keeps a preferred
language and optional caption language. Preferences are inert until
`enabled=True`. Examples:

```python
from filmtool.language import LanguageSettings

settings = LanguageSettings(enabled=True, preferred="fr-CA", captions="es-MX")
edit_language = settings.resolve()
caption_language = settings.resolve("captions")
```

This setting does not silently translate project content. Translation must be
requested by a future explicit workflow.

## LLM assistance

The first integration is a provider-neutral OpenAI-compatible chat-completions
client. It works with local endpoints such as Ollama's OpenAI-compatible API or
LM Studio. No model is downloaded by Filmtool. Install and start a local model
server yourself, then explicitly enable the client:

```python
from filmtool.llm import LLMConfig, OpenAICompatibleClient

client = OpenAICompatibleClient(LLMConfig(
    enabled=True,
    endpoint="http://127.0.0.1:11434/v1",
    model="llama3.2",
    language="en",
))
result = client.complete("Suggest a three-act documentary edit structure.")
if result.ok:
    print(result.data)  # advisory text only
```

Remote providers require both an HTTPS endpoint and `allow_remote=True`.
Optional bearer credentials are read from the environment variable named by
`api_key_env` (default: `FILMTOOL_LLM_API_KEY`); credentials are never saved
in project files or logged. Do not put secrets in prompts or project metadata.

## Safety and capability boundaries

- Disabled by default; disabled requests return a `skipped` StageResult.
- Local loopback HTTP is allowed; remote HTTP is rejected.
- No implicit model download, telemetry, media upload, tool calling, or function
  execution.
- Only the explicit text prompt is sent. Filmtool does not automatically attach
  footage, transcripts, filenames, project files, or timelines.
- Model output is untrusted advisory text. It cannot directly mutate OTIO,
  execute commands, alter files, or trigger rendering.
- Provider failures and malformed responses return failed StageResults.
- Language preference does not imply translation or transcription.
- This initial adapter targets OpenAI-compatible chat-completions APIs; native
  provider-specific APIs and automatic edit-plan validation remain future work.

Install nothing extra for this adapter: it uses the Python standard library.
