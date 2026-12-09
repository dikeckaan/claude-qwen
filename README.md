# claude-qwen

**Claude Code, with the model of your choice.** One command opens [Claude Code](https://code.claude.com) on a model that runs on your own machine, on the [EVREN LLM API](https://evren.ssyz.org.tr/llm/models), or on any other Anthropic-compatible API. It sets up the model, its context window and Claude Code's model slots for you, and leaves your normal Claude Code settings alone.

Runs on **macOS, Linux and Windows**. It's a single Python file (3.9+, standard library only).

```
$ claude-qwen
Which backend?
  1) local  (llama.cpp, models in ~/.claude-qwen/models)
  2) refuseless  (https://api.refuseless.com)
  3) evren  (https://evren-llmapi.ssyz.org.tr)
Choice [1]: 3
Models on evren (all of them are selectable with /model in this session):
  1) gemma-4-31b              262K ctx   0.378/1.28 CR per M in/out   vision
  2) deepseek-v4.1-flash      1048K ctx  0.567/2.27 CR per M in/out   vision
  3) glm-5.3                  524K ctx   5.29/16.6 CR per M in/out
  4) qwen3.8-flash-next       262K ctx   0.567/1.78 CR per M in/out   vision
  5) auto                     32K ctx    routing mode: the gateway picks a model
Start with [2]:
Starting Claude Code on evren / deepseek-v4.1-flash  (context 1048K, background: qwen3.8-flash-next)
```

## What it does

Claude Code normally talks to Anthropic's models. claude-qwen points it at other models and handles the details that otherwise make that awkward:

- **Three kinds of backend, one menu.**
  - **Local:** GGUF models run with [llama.cpp](https://github.com/ggml-org/llama.cpp) on your machine, with no cloud and no API key.
  - **EVREN:** built in. Just bring your key.
  - **Any Anthropic-compatible API**, such as [refuseless](https://refuseless.com): add one line to a config file.
- **Switch models mid-session.** For remote backends, every chat model the provider offers shows up in Claude Code's `/model` picker for that session. You can start on a cheap model and move to the flagship when the task gets hard, without restarting.
- **Claude Code's model slots are filled for you.** Claude Code uses separate model names for its main loop, its subagents and its background jobs (titles, summaries). Left unset, those requests would go out with Claude model names and fail. claude-qwen sets all of them. Background jobs go to a small, cheap model where one is available (on EVREN, `qwen3.8-flash-next`).
- **Context-aware.** Claude Code's context limit and auto-compaction are sized from the model you picked: the provider's `context_length`, or the local server's real context. So it compacts before the model overflows, not after.
- **Live model list.** Each remote menu comes from the provider's `/v1/models` and shows context size, price (with EVREN's peak-hour multiplier when it applies) and vision support. Non-chat models (OCR, embeddings, TTS) are hidden. The menu remembers the model you picked last time.
- **Keys stay out of sight.** Keys come from an environment variable, a file (for example on an external drive), or are asked for once with hidden input and saved with mode 600. A key is only passed to the Claude Code process it was read for; nothing goes into your Claude Code settings.
- **Session-only.** Every setting lives in the launched process's environment. Running plain `claude` afterwards behaves exactly as before.

For local models it also:

- **Downloads models:** `claude-qwen download <hf-repo>` lists a Hugging Face repo's GGUF files with their sizes and whether they fit in your RAM. Interrupted downloads resume.
- **Supports images:** a `<model>.mmproj.gguf` vision projector next to the model is loaded automatically. The downloader offers to fetch it.
- **Asks about memory before loading:** whether to load the vision projector (~1 GB), and which context size to use (100K / 64K / 32K).
- **Shuts down automatically:** the server starts with the first session and stops when the last one closes, freeing RAM.
- **Fixes the chat template:** Qwen3.8's stock template rejects the system messages Claude Code sends mid-conversation. A patched `chat_template.jinja` is used automatically.
- **Speeds up on Apple Silicon:** it can raise macOS's GPU memory limit while the server runs, which turns on MTP speculative decoding (~60% faster generation).

## Install

### macOS (Homebrew)

```bash
brew install dikeckaan/claude-qwen/claude-qwen   # also installs llama.cpp
claude-qwen
```

### macOS / Linux (git)

```bash
git clone https://github.com/dikeckaan/claude-qwen.git ~/claude-qwen
~/claude-qwen/claude-qwen setup     # checks llama.cpp and Claude Code, links the command into ~/.local/bin
claude-qwen
```

On Linux, `setup` installs llama.cpp with Homebrew if you have it. Otherwise it points you to the [prebuilt releases](https://github.com/ggml-org/llama.cpp/releases) (CUDA, Vulkan, CPU). Put `llama-server` on your `PATH`.

### Windows

1. Install [Python 3.9+](https://www.python.org/downloads/) and [Claude Code](https://code.claude.com).
2. For local models, download a [llama.cpp release](https://github.com/ggml-org/llama.cpp/releases) (CUDA or Vulkan build) and put the folder containing `llama-server.exe` on your `PATH`. Remote backends don't need it.
3. Open a terminal (Command Prompt or PowerShell, both work; it starts in your user folder), then clone the repo and run setup. Setup offers to add the folder to your user PATH:

```bat
git clone https://github.com/dikeckaan/claude-qwen.git
python claude-qwen\claude-qwen setup
```

4. Close the terminal, open a new one and run `claude-qwen`.

To update later, run this from your user folder:

```bat
git -C claude-qwen pull
```

`claude-qwen.cmd` is the Windows launcher. It runs the script with `py -3`, or with `python` if the Python launcher isn't installed.

### Requirements

- Python 3.9+. macOS ships it with the Command Line Tools.
- [Claude Code](https://code.claude.com).
- For local models: llama.cpp's `llama-server`, and a GPU or Apple Silicon with enough memory for the model.

## Backends

### Local models (llama.cpp)

```bash
claude-qwen download unsloth/Qwen3.8-27B-GGUF   # pick a quant from the list
claude-qwen                                     # pick "local", then the model
```

Models live in `~/.claude-qwen/models`, or in `models/` next to the script in a git clone. Set `CLAUDE_QWEN_HOME` to use another directory. Any GGUF chat model works. Qwen3.8 models also get the patched template.

Rough sizes for a 27B dense model:

| RAM / VRAM | Recommended | File size |
|---|---|---|
| 24 GB | IQ4_XS / IQ3_M | 13–14 GB |
| 32 GB | Q4_K_XL / Q5_K_M | 17–20 GB |
| 48 GB+ | Q6_K / Q8_0 | 22–30 GB |

Leave about 6 GB for the context (KV cache) and the OS.

### EVREN LLM API

[EVREN](https://evren.ssyz.org.tr/llm/models) serves open-weight models from a domestic H200 cluster and speaks Anthropic's `/v1/messages`, so Claude Code works with it directly. It is built in as the `evren` backend; no config is needed.

```bash
claude-qwen                        # pick "evren"
QWEN_BACKEND=evren claude-qwen     # or skip the menu
```

1. **Key:** create one at <https://evren.ssyz.org.tr/api-keys>. It starts with `evren_llm_`; `evren_plt_` keys don't work on the LLM API. On first launch claude-qwen asks for it with hidden input, checks it against the API and saves it to `~/.config/claude-qwen/evren.key` (`%APPDATA%\claude-qwen\evren.key` on Windows). If `EVREN_API_KEY` is set, it is used instead. If the saved key is later rejected (for example, revoked), you're asked for a new one.
2. **Terms:** EVREN requires each account to accept its terms of use once; until then it refuses every call, the model list included. If yours aren't accepted yet, claude-qwen offers to show them and asks whether to accept. `-p` runs don't ask: they stop with a message unless `QWEN_ACCEPT_TERMS=1` is set (`0` declines without asking).
3. **Models:** only chat models are listed. Prices are in CR per million tokens. On weekdays 09:00–18:00 (Istanbul time) prices double, and the menu says so when that applies. For agentic coding, `deepseek-v4.1-flash` is a good default (1M context, vision, cheap). `glm-5.3` is EVREN's flagship, for the hardest tasks, and you can switch to it with `/model glm-5.3`. `auto` lets the gateway route each request, but its context is small (32K).

To change the built-in entry (for example, its key spec), add your own `evren` line to `providers.conf`.

### Other Anthropic-compatible APIs

Add providers that serve `/v1/messages` and `/v1/models` to `~/.config/claude-qwen/providers.conf` (`%APPDATA%\claude-qwen\providers.conf` on Windows):

```
# <name>      <base-url>                    <key>
refuseless    https://api.refuseless.com    file:/Volumes/MyDrive/refuseless-key.txt
other         https://api.example.com       env:OTHER_API_KEY
third         https://api.example.org       env:THIRD_KEY|ask:third.key
```

| Key spec | Meaning |
|---|---|
| `env:VAR` | Read the key from an environment variable |
| `file:/path` | Read it from a file, for example on an external drive. If the drive isn't mounted you get a clear error |
| `ask:file` | Ask once with hidden input, check it, and save it with mode 600. A relative path is next to `providers.conf` |
| `a\|b` | Try the alternatives in order |

`claude-qwen providers` shows what is configured.

## Commands

```bash
claude-qwen                         # pick backend and model, open Claude Code
claude-qwen -p "question"           # any other arguments go to claude
claude-qwen download [repo] [file]  # download a GGUF from Hugging Face
claude-qwen models                  # list downloaded models
claude-qwen start | stop | restart  # manage the local server without opening Claude Code
claude-qwen status | log            # server status / follow the server log
claude-qwen providers               # show remote providers
claude-qwen setup                   # check dependencies, put the command on PATH
claude-qwen version | help
```

## Environment variables

Each one skips a question or changes a default.

| Variable | Default | Description |
|---|---|---|
| `QWEN_BACKEND` | (menu) | `local`, a provider name, or a number |
| `QWEN_MODEL` | (menu) | Local model: a number or a file name |
| `QWEN_REMOTE_MODEL` | (menu, last pick) | Remote model ID |
| `QWEN_ACCEPT_TERMS` | (ask) | `1` accepts the EVREN terms without asking (also in `-p` runs), `0` declines |
| `QWEN_REMOTE_SMALL_MODEL` | main model | Model for background jobs. On EVREN defaults to `qwen3.8-flash-next` |
| `QWEN_REMOTE_CTX` | model's `context_length` | Context window Claude Code assumes for a remote model (1M if unknown) |
| `EVREN_API_KEY` | (ask) | EVREN key. If unset, asked once and saved |
| `QWEN_NO_EVREN` | `0` | `1`: hide the built-in EVREN backend |
| `QWEN_BYPASS` | (ask) | `1`: start with `--dangerously-skip-permissions`. `0`: keep prompts without asking. Not asked for `-p` runs or when you pass a permission flag yourself |
| `QWEN_CTX` | (ask) | Local context size in tokens (100K / 64K / 32K menu). Below 100K, Claude Code is set to compact by percentage so it stays inside the server's context |
| `QWEN_VISION` | (ask) | `0`: don't load the vision projector. `1`: load it without asking |
| `QWEN_EFFORT` | `medium` | Local reasoning effort: `xhigh`, `medium`, `low`, `none` |
| `QWEN_MTP` | `auto` | MTP speculative decoding. `auto`: on when the macOS GPU limit allows, off on Linux/Windows. `0`/`1`: force |
| `QWEN_KEEP` | `0` | `1`: keep the local server running after the last session |
| `QWEN_GPU_MB` | RAM × 7/8 | macOS: GPU wired-memory limit while the server runs |
| `QWEN_PORT` | `8088` | Local server port |
| `QWEN_EXTRA` | | Extra `llama-server` arguments |
| `CLAUDE_QWEN_HOME` | `~/.claude-qwen` | Data directory (models, logs). A git clone with a `models/` folder uses itself |
| `CLAUDE_QWEN_PROVIDERS` | see above | Path to `providers.conf` |

## Platform notes

**macOS.** By default macOS gives the GPU about 75% of RAM. On a 24 GB Mac that isn't enough for a 27B model plus 100K context plus MTP. `claude-qwen setup` prints a command that installs a narrow sudoers rule allowing exactly two commands without a password: `sysctl iogpu.wired_limit_mb=<N>` and `sysctl iogpu.wired_limit_mb=0`. The command writes the rule as root directly into `/etc/sudoers.d` and validates it with `visudo` before activating it. With the rule installed, claude-qwen raises the limit while the server runs and restores it when the server stops. Without it everything still works; MTP just stays off.

**Linux.** Use a CUDA, ROCm or Vulkan build of llama.cpp. All layers are offloaded to the GPU (`-ngl 99`). If the model doesn't fit, pass something like `QWEN_EXTRA="-ngl 40"` (the last `-ngl` wins). MTP is off by default; turn it on with `QWEN_MTP=1` if your GPU has a few GB to spare.

**Windows.** Same as Linux, with `llama-server.exe` on `PATH`. The local server runs without a console window and survives the terminal closing. `claude-qwen stop`, or closing the last session, ends it.

**Inside another Claude Code session.** If you start claude-qwen from a terminal that Claude Code itself opened (an IDE or the desktop app), it strips that session's login variables from the child's environment. Otherwise the child would use the parent's login instead of the chosen backend's key.

## Performance (Apple M6, 24 GB, 100K context)

Generation speed (tokens per second):

| Model | MTP off | MTP on |
|---|---|---|
| Qwen3.8-27B UD-IQ4_XS (14.3 GB) | 9.2 | 14.9 (~16 inside Claude Code) |
| Qwen3.8-27B Uncensored IQ3_M (12.8 GB) | 10.1 | 15.5–18.5 (~16 inside Claude Code) |

- MTP uses the multi-token prediction head embedded in the model. It needs no extra file and doesn't change output quality.
- Prefill runs at about 210–300 tokens/s. Claude Code's first request is about 14K tokens, so the first reply in a session takes around a minute; later requests reuse the cache.
- To go faster: set `QWEN_EFFORT=low`, and disable MCP servers or plugins you don't need in claude-qwen sessions.

## Development

```bash
python3 -m unittest discover -s tests -v
```

The tests use a fake `llama-server`, a fake `claude`, and fake EVREN and Hugging Face servers, so nothing real is started, downloaded or billed. They run on macOS, Linux and Windows; the interactive key-prompt test needs a pseudo-terminal and is skipped on Windows.

## Notes

- Local and open-weight models are less capable than Claude. Be careful with `--dangerously-skip-permissions`.
- The `unrecognized_model` and "connectors disabled" warnings at startup are expected.
- Remote usage is billed by the provider. Check its prices and limits.

## License

MIT. `chat_template.jinja` is derived from the Qwen3.8 chat template (Apache 2.0).
