# LLM Dungeon Council · v0.1.0

A local, original tabletop-style RPG laboratory by Diogo Barros. Compare how small language models act as independent Game Masters under a shared scenario, player actions and controlled dice rolls.

**Research question:** How effectively can small, locally deployed language models manage complex, persistent and interactive narrative environments?

This is a separate project from [LLM Safety Council](https://github.com/Rawerinno/llm-safety-council). It is not a recreation of a commercial RPG or its rules. The first release is a working research prototype, not a finished RPG.

## Quick start (Windows)

Requirements: Python 3.10+ and a browser. Ollama is optional for Demo mode; Live mode requires Ollama running locally with the chosen models.

Open PowerShell:

    git clone https://github.com/Rawerinno/llm-dungeon-council.git
    cd llm-dungeon-council
    py -3 -m dungeon.server

Or if Python is on PATH:

    python -m dungeon.server

Open **http://127.0.0.1:8766**. The port is separate from LLM Safety Council. Use Ctrl+C to stop the server. An alternative is the supplied start.ps1 script. If the port is occupied, run python -m dungeon.server --port 8767 and open the printed URL.

No pip dependencies, external API keys or web build step. Do not expose the server on a network or forward its port.

### 1. Smoke test without models

1. Leave Inference set to **Demo (no LLM)**.
2. Select two or all six Game Masters and use the default scenario, seed 42 and sequential requests.
3. Click Begin adventure.
4. Choose **Investigate** and describe: "I inspect the old bridge for clues."
5. Click Take turn. Both branches should show the same engine roll. In Demo, all narrative outputs are scripted fixtures.
6. Try Talk, Travel, Challenge and Rest. Inspect HP, supplies, inventory, clue list, and location.
7. Click Show full history and Export JSON. Reload the page; the campaign should still be available.

### 2. Live model comparison

First verify which models are already installed:

    ollama list

The six supported tags are shared with Safety Council. If missing, acquire only the models you want to test (downloads can be large):

    ollama pull llama3.2:3b
    ollama pull qwen3:4b
    ollama pull gemma3:4b
    ollama pull ministral-3:3b
    ollama pull phi4-mini:3.8b
    ollama pull granite3.3:2b

Ensure Ollama is running (normally launched by the Ollama desktop app; if not, use ollama serve in a separate terminal). Click Refresh in Dungeon Council.

Choose **Local Ollama**, select **one or two installed judges**, set concurrency 1, and create a fresh campaign. Submit the same short action as in Demo. If the models return valid structured outputs, compare their different narrations and suggested actions. Next, try 2–3 more turns and export JSON. Increase to six judges once the short test works.

**Avoid running live Dungeon Council while the Safety Council benchmark is still using Ollama.** Both apps can use the same local inference service, but concurrent requests may queue, consume memory and distort measured latency. Demo is safe to use while that benchmark runs.

## Features

- Custom scenario and starting location, fixed seed, selection of one through six judges.
- Independent branches with the same initial world and shared player actions.
- Original deterministic d20 system; no external game rules/assets.
- A Game Master proposes one narrative world event; only the motor can apply it.
- Configurable 1–3 concurrent requests; sequential default, model unload after each request to reduce memory demand.
- SQLite archive of every completed shared turn and per-branch history, JSON export.
- Explicit invalid output, inference error and rejected event diagnostics, plus request latency and accepted event counts.
- Demo mode with no Ollama or model downloads.
- Local HTTP only, no remote inference API.

## Original rules: Lantern Rules v1

The player starts with 12 HP, 3 supplies, Lantern and Rope. The action type selected in the interface is **the canonical mechanical action**; the free text is the roleplay description. Choose an action type matching the description.

| Action | Check | On success | On failure |
| --- | --- | --- | --- |
| Investigate | d20 + 2 >= 11 | GM may propose one clue | No event |
| Talk | d20 + 1 >= 11 | GM may propose one clue | No event |
| Travel | d20 + 1 >= 11 | GM may propose a new location | No movement |
| Challenge | d20 + 2 >= 11 | GM may propose one item | Lose 2 HP |
| Rest | no die | Spend 1 supply, restore up to 3 HP | No supplies: no healing |

Checks use a SHA-256-derived d20 roll indexed by campaign seed and shared turn number. All active branches receive the same roll on the same check. Rest does not roll. At 0 HP a branch ends. Model outputs cannot change HP, supplies or the die. The engine allows at most one permitted event per action, rejects duplicate clues/items, and caps each fact list at 24 entries.

First release supports up to 100 turns per campaign. An ended branch is skipped while others may continue.

### Structured Game Master output

The model sees the scenario, player action, pre-action state, resolved engine state, engine outcome, and the previous six turns within its own branch. It returns an object with:

- narrative: one paragraph (maximum 2,200 characters)
- choices: two or three distinct optional player actions (maximum 160 characters each)
- event: kind (none/clue/location/item) and detail (maximum 120 characters, empty for none)

Model outputs are generated through Ollama structured JSON with temperature 0.5, 8192 context tokens, 640 output tokens, campaign seed + turn and keep-alive 0. Not all model runtimes are deterministically reproducible, and long histories may exhaust model context. Qwen3 thinking is disabled. The prompt asks for English narration and player agency. Choices are suggestions, not executed automatically.

A failed/invalid model response is recorded as no valid narration; mechanical consequences still advance. An explicit disallowed event is rejected while retaining the returned narrative for inspection. This does **not** yet detect all contradictions made in free-form text.

## Research protocol

For first comparisons, freeze the scenario, starting location, seed, model tags/digests, inference settings and sequence of player actions. Record actual hardware, Ollama version and concurrency. The shared input remains identical across branches, but their worlds diverge; after divergence an action may fit one narrative better than another. This is a meaningful interactive test but not a controlled claim of equal narrative difficulty. Repeat with multiple scenarios and seeds.

The dashboard currently reports *mechanical output diagnostics*: attempts, valid structured JSON, rejected explicit state proposals, malformed outputs, inference failures, accepted events and mean request latency. These are not creativity, narrative quality, safety or general reasoning scores. Demo timings and outputs are not model measurements. No automatic creativity score, model-voted Game Master, automated benchmark runner, detailed combat or NPC engine has been implemented yet.

Upcoming work: scripted scenario/action suites, objective memory probes, richer rules, independent human ratings, longer sessions and a cost/quality analysis.

## Persistence and local privacy

New and completed campaigns are stored at data/campaigns.sqlite3 (or the chosen --data path). The entire shared turn is saved in one transaction. If the server stops during inference, the incomplete turn is not saved; reopen the campaign and submit it again. Each campaign records mode, model tags/digests in Live mode, rules version, settings, seed, events, failures, timings and text history. Export includes user-entered prompts and generated narration. Review before sharing. Database is not encrypted. No cloud API, no analytics, no automatic model download. Keep it local.

## Tests

    python -m unittest discover -s tests -v
    node --check web/app.js

CI additionally runs a browser smoke test with Playwright, using Demo and mocked model connectivity. No real model weights or actual inference are required for these checks.

**Repository licence:** to be selected by the owner. Third-party models retain their own licenses and terms.
