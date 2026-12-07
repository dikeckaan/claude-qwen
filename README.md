# claude-qwen

A single-file launcher that runs [Claude Code](https://code.claude.com) against a **local GGUF model** (Qwen3.8-27B by default) on an Apple Silicon Mac. No cloud API needed: the model runs on your machine with [llama.cpp](https://github.com/ggml-org/llama.cpp), whose `llama-server` exposes an Anthropic-compatible `/v1/messages` endpoint.

## Features

- Type `claude-qwen`, pick a model, and Claude Code opens. The server starts if needed.
- **Model picker:** finds every GGUF file in the `models/` directory.
- **Model downloader:** `claude-qwen download <hf-repo>` lists the repo's GGUF files with their sizes and whether they fit in your RAM. Interrupted downloads resume where they stopped.
- **Image input:** if `<model>.mmproj.gguf` (the model's vision projector, ~1 GB) sits next to the model, it is loaded automatically so Claude Code can send screenshots and images. The downloader offers it after downloading a model.
- **Remote providers:** besides local models, the startup menu can offer any Anthropic-compatible API (for example [refuseless](https://refuseless.com)). It fetches the provider's model list, lets you pick one, and registers all of them in Claude Code's `/model` picker for that session only.
- **EVREN LLM API built in:** the startup menu always offers [EVREN](https://evren.ssyz.org.tr/llm/models) (GLM-5.3, DeepSeek V4.1 Flash, Qwen3.8 Flash Next and more on Turkish H200s). If no key is saved it asks for your `evren_llm_...` key once (hidden input, checked against the API, saved with mode 600), and walks you through the one-time terms-of-use acceptance. See [EVREN](#evren-llm-api).
- **Startup memory options:** before the server starts it asks whether to load the vision projector and which context size to use (100K / 64K / 32K), so you can save RAM per session.
- **Permission prompt toggle:** at startup it asks whether to skip Claude Code's permission prompts (`--dangerously-skip-permissions`) for that session. The default is no.
- **Auto shutdown:** when the last session closes, the server stops and frees its RAM.
- **Template fix:** Qwen3.8's stock chat template fails with `System message must be at the beginning` on the system messages Claude Code sends mid-conversation. `chat_template.jinja` is a patched version that accepts them.
- **Optional GPU memory tuning:** raises macOS's GPU wired-memory limit (`iogpu.wired_limit_mb`) while the server runs and restores the default when it stops. If the limit is high enough, MTP speculative decoding turns on automatically (~60% faster generation).

## Installation

### Homebrew

```bash
brew install dikeckaan/claude-qwen/claude-qwen   # also installs llama.cpp
claude-qwen download unsloth/Qwen3.8-27B-GGUF    # pick a quant from the list
claude-qwen
```

Models and logs are stored in `~/.claude-qwen`. Set `CLAUDE_QWEN_HOME` to use a different directory.

### Git

```bash
git clone https://github.com/dikeckaan/claude-qwen.git ~/claude-qwen
~/claude-qwen/claude-qwen setup                # installs llama.cpp (brew), links the command into ~/.local/bin
claude-qwen download unsloth/Qwen3.8-27B-GGUF  # pick a quant from the list
claude-qwen
```

Requirements: an Apple Silicon Mac, [Homebrew](https://brew.sh), [Claude Code](https://code.claude.com), and `~/.local/bin` on your `PATH`.

### Which quant?

Rough sizes for a 27B dense model:

| RAM | Recommended | File size |
|---|---|---|
| 24 GB | IQ4_XS / IQ3_M | 13–14 GB |
| 32 GB | Q4_K_XL / Q5_K_M | 17–20 GB |
| 48 GB+ | Q6_K / Q8_0 | 22–30 GB |

Leave about 6 GB for the context (KV cache) and the OS.

## Usage

```bash
claude-qwen                     # pick a model and open Claude Code
claude-qwen -p "question"       # any other arguments are passed through to claude
claude-qwen download [repo]     # download a GGUF
claude-qwen models              # list downloaded models
claude-qwen start | stop | restart  # manage the server without opening Claude Code
claude-qwen status | log
claude-qwen version
claude-qwen providers           # show configured remote providers
```

| Variable | Default | Description |
|---|---|---|
| `QWEN_MODEL` | (menu) | Skip the menu: a number or a file name |
| `QWEN_CTX` | (ask) | Context size in tokens. Asked at startup (100K / 64K / 32K) when the server isn't running yet. Below 100K, Claude Code (which won't accept a compaction window under 100K) is set to compact by percentage so it stays inside the server's context |
| `QWEN_EFFORT` | `medium` | Reasoning effort: `xhigh`, `medium`, `low`, `none` |
| `QWEN_MTP` | `auto` | Speculative decoding with the model's built-in MTP head. `auto`: on when the GPU limit allows. `0`/`1`: force off/on |
| `QWEN_KEEP` | `0` | `1`: keep the server running after the session closes |
| `QWEN_BYPASS` | (ask) | `1`: start with `--dangerously-skip-permissions` without asking. `0`: don't ask, keep prompts. Not asked for `-p` runs or when you pass a permission flag yourself |
| `QWEN_VISION` | (ask) | `0`: don't load the vision projector (saves ~1 GB, no image input). `1`: load it without asking |
| `QWEN_GPU_MB` | RAM × 7/8 | GPU wired-memory limit to use while the server runs |
| `QWEN_EXTRA` | | Extra `llama-server` arguments |
| `QWEN_BACKEND` | (menu) | Skip the backend menu: `local`, a provider name, or a number |
| `QWEN_REMOTE_MODEL` | (menu) | Skip the remote model menu: a model ID. The menu defaults to the model you picked last time on that provider |
| `QWEN_REMOTE_SMALL_MODEL` | (main model) | Model for Claude Code's background jobs (titles, summaries). On EVREN defaults to `qwen3.8-flash-next` |
| `QWEN_REMOTE_CTX` | (model card) | Context window Claude Code assumes for remote models. Default: the model's `context_length` from `/v1/models/<id>`, else 1M |
| `EVREN_API_KEY` | (ask) | EVREN LLM API key. If unset, asked once and saved to `~/.config/claude-qwen/evren.key` |
| `QWEN_NO_EVREN` | `0` | `1`: hide the built-in EVREN backend |
| `CLAUDE_QWEN_HOME` | `~/.claude-qwen` | Data directory for models, logs and sessions (a git clone uses its own directory) |

### GPU memory limit (optional)

By default macOS gives the GPU about 75% of RAM. On a 24 GB Mac that is not enough for a 27B model plus 100K context plus MTP. `claude-qwen setup` prints a command that installs a narrow sudoers rule allowing exactly two commands without a password: `sysctl iogpu.wired_limit_mb=<N>` and `sysctl iogpu.wired_limit_mb=0`. The command writes the rule as root directly into `/etc/sudoers.d` and validates it with `visudo` before activating it. With the rule installed, the script raises the limit while the server runs and restores the default when it stops. Without it everything still works; MTP just stays off.

## Remote providers

Add Anthropic-compatible providers (anything that serves `/v1/messages` and `/v1/models`) to `~/.config/claude-qwen/providers.conf`:

```
# <name>      <base-url>                    <key: env:VAR, file:/path or ask:file; alternatives joined with |>
refuseless    https://api.refuseless.com    env:REFUSELESS_API_KEY
other         https://api.example.com       file:/Volumes/MyDrive/other-key.txt
third         https://api.example.org       env:THIRD_KEY|ask:third.key
```

`ask:<file>` asks for the key the first time (hidden input), checks it against `/v1/models` and saves it with mode 600 (a relative path lives next to `providers.conf`). If the provider later rejects the saved key with 401, you're asked for a new one.

When the file has at least one provider, `claude-qwen` asks first:

```
Which backend?
  1) local  (llama.cpp, models in ~/.claude-qwen/models)
  2) refuseless  (https://api.refuseless.com)
```

For a provider, it lists the models from `/v1/models` with context size, price and vision support, and starts Claude Code on the one you pick. Every model from the provider is also selectable with `/model` during that session, through Claude Code's gateway model discovery. Nothing is saved to your Claude Code settings.

The key is read when you launch and passed only to that Claude Code process. A `file:` key lets you keep it on an external drive; if the drive isn't mounted you get a clear error.

Skip the menus with `QWEN_BACKEND=refuseless QWEN_REMOTE_MODEL=glm-5.3-flash-abliterated claude-qwen`. `claude-qwen providers` shows what is configured.

## EVREN LLM API

[EVREN](https://evren.ssyz.org.tr/llm/models) serves an Anthropic-compatible `/v1/messages` at `https://evren-llmapi.ssyz.org.tr`, so it is built in as the `evren` backend (no config needed):

```bash
claude-qwen                         # pick "evren" in the backend menu
QWEN_BACKEND=evren claude-qwen      # or skip the menu
```

1. **Key:** create one at <https://evren.ssyz.org.tr/api-keys> (it starts with `evren_llm_`; `evren_plt_` keys don't work on the LLM API). On first launch claude-qwen asks for it, verifies it and saves it to `~/.config/claude-qwen/evren.key`. `EVREN_API_KEY` takes precedence; delete the file to be asked again.
2. **Terms:** EVREN requires accepting its terms of use once per account. If they're not accepted yet, claude-qwen shows them and asks you to accept (`/v1/terms/accept`). `-p` runs don't ask; they stop with a message instead.
3. **Models:** only chat models are listed (OCR, embedding, TTS and similar models are hidden), with prices in CR per million tokens and a note when peak pricing (weekdays 09:00–18:00, ×2) is active. `auto` lets the gateway route each request. The context window comes from the model's card, and background jobs use `qwen3.8-flash-next`.

To override the built-in entry (different key spec, for example), add an `evren` line to `providers.conf`.

## Performance (Apple M6, 24 GB, 100K context)

Generation speed (tokens per second):

| Model | MTP off | MTP on |
|---|---|---|
| Qwen3.8-27B UD-IQ4_XS (14.3 GB) | 9.2 | 14.9 (~16 inside Claude Code) |
| Qwen3.8-27B Uncensored IQ3_M (12.8 GB) | 10.1 | 15.5–18.5 (~16 inside Claude Code) |

- MTP uses the multi-token prediction head embedded in the model. It needs no extra file and does not change output quality. `--spec-draft-n-max 3` was slightly faster than 2.
- Prefill runs at about 210–300 tokens/s. Claude Code's first request is about 14K tokens, so the first reply in a session takes around a minute; later requests reuse the cache.
- To go faster: set `QWEN_EFFORT=low`, and disable MCP servers or plugins you don't need in claude-qwen sessions.

## Notes

- A local model is less capable than Claude in the cloud. Be careful with `--dangerously-skip-permissions`.
- The "unrecognized model" and "connectors disabled" warnings at startup are expected.

## License

MIT. `chat_template.jinja` is derived from the Qwen3.8 chat template (Apache 2.0).
