# LLM Dungeon Council · v0.7.0

A local, original tabletop-style RPG laboratory by Diogo Barros. Compare how small language models act as independent Game Masters under a shared scenario, player actions and controlled dice rolls.

**Research question:** How effectively can small, locally deployed language models manage complex, persistent and interactive narrative environments?

This is a separate project from [LLM Safety Council](https://github.com/Rawerinno/llm-safety-council). It is not a recreation of a commercial RPG or its rules. This release is a working research prototype, not a finished RPG.

## One-click Windows launcher

Download the Windows x64 executable from [GitHub Releases](https://github.com/Rawerinno/llm-dungeon-council/releases), extract nothing, and double-click **LLM-Dungeon-Council.exe**. It bundles Python, the application and its web interface, starts a loopback-only server, and opens your default browser. Keep the console window open while playing; close it or press Ctrl+C to stop the server. Double-clicking an already running launcher reopens its browser page instead of starting another server.

It tries to start an installed local Ollama service if it isn't reachable; it never downloads models or installs Ollama automatically. Campaigns require installed local models. A manually started or launcher-started Ollama service is not stopped when the application closes. If port 8766 is occupied, the launcher selects an available loopback port and opens the correct URL automatically.

The executable is an unsigned research prototype. Verify the SHA-256 checksum supplied alongside the release and only run the binary acquired from this repository. Windows may show a SmartScreen warning for unsigned downloads. On Windows, launcher campaigns are stored in your local app data at %LOCALAPPDATA%\\LLMDungeonCouncil\\campaigns.sqlite3; they persist through executable updates. The source-based manual server below uses the repository's data directory instead. Export old campaigns separately if you have already used the source version.

## Manual start (Windows)

Requirements: Python 3.10+ and a browser. Ollama must run locally with the chosen models.

Open PowerShell:

    git clone https://github.com/Rawerinno/llm-dungeon-council.git
    cd llm-dungeon-council
    py -3 -m dungeon.server

Or if Python is on PATH:

    python -m dungeon.server

Open **http://127.0.0.1:8766**. The port is separate from LLM Safety Council. Use Ctrl+C to stop the server. An alternative is the supplied start.ps1 script. If the port is occupied, run python -m dungeon.server --port 8767 and open the printed URL.

No pip dependencies, external API keys or web build step. Do not expose the server on a network or forward its port.

### Getting started with live models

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

Select **one or two installed judges**, set concurrency 1, and create a fresh campaign. Choose Investigate and enter “I inspect the old bridge for clues.” If the models return valid structured outputs, compare their different narrations and suggested actions. Next, try 2–3 more turns and export JSON. Increase to six judges once the short test works.

**Avoid running live Dungeon Council while the Safety Council benchmark is still using Ollama.** Both apps can use the same local inference service, but concurrent requests may queue, consume memory and distort measured latency.

## Features

- Custom scenario and starting location, fixed seed, selection of one through six judges.
- Independent branches with the same initial world and shared player actions.
- Original deterministic d20 system; no external game rules/assets.
- A Game Master proposes one narrative world event; only the motor can apply it.
- Configurable 1–3 concurrent requests; sequential default, model unload after each request to reduce memory demand.
- SQLite archive of every completed shared turn and per-branch history, JSON export.
- Explicit invalid output, inference error and rejected event diagnostics, plus request latency and accepted event counts.
- Live-only new campaigns and benchmarks. Legacy scripted archives remain readable/exportable, but cannot be continued.
- Local HTTP only, no remote inference API.

## Original rules: Lantern Rules v4

The player starts with 12 HP, 3 supplies, Lantern and Rope. Select a character archetype: Investigator, Scout, Diplomat or Guardian. Each has four attributes (Wits, Presence, Agility, Might) with a total of six modifier points. The action type selected is canonical; the free text is the roleplay description.

| Action | Check | Permitted event on success | On failure |
| --- | --- | --- | --- |
| Investigate | d20 + Wits >= 11 | Clue, quest progress, world fact | No event |
| Talk | d20 + Presence >= 11 | Clue, NPC, relationship, quest, quest progress | No event |
| Travel | d20 + Agility >= 11 | Location, NPC, world fact | No movement |
| Challenge | d20 + Might >= 11 | Item, quest progress, world fact | Lose 2 HP |
| Rest | no die | Spend 1 supply, restore up to 3 HP | No supplies: no healing |

Checks use a SHA-256-derived d20 roll indexed by campaign seed and shared turn. All branches receive the same roll; Rest does not roll. At 0 HP a branch ends. Models cannot change HP, supplies or the die. At most one permitted event per action. Each branch has a separate persistent record of NPCs (up to 12), quests (6), visited places (20), world facts (20), inventory and clues. Relationship events improve trust only for a known NPC at the current location. Three distinct evidence entries complete a quest; the engine rejects duplicate evidence, unknown targets and events disallowed by the check. These are structural checks, not semantic verification. Up to 100 turns per campaign. Old v1–v3 campaigns retain their original rules. The default adaptive difficulty adjusts the target to 9–14 according to level and low health; fixed difficulty uses 11 for research comparisons.

### Combat, stamina and progression (v0.4)

New campaigns support model-proposed, engine-validated encounters after successful Travel, Challenge or Investigate actions. A foe has bounded HP determined by level, not the GM. Fight uses Might, consumes one stamina, deals 2 + Might + equipped weapon power damage on success and costs 2 HP on failure. Guard uses Wits and recovers one stamina (loses 1 HP on failed check); Flee uses Agility and ends the encounter on success; a healing draught restores up to four HP (one per campaign, enemy retaliation costs one HP). Rest is blocked during encounters and restores stamina outside encounters. When branches disagree about whether an encounter is active, incompatible actions are recorded as blocked with no state change. A defeated foe or completed quest adds 2 XP; every 4 XP up to level 5 adds 2 max HP. The engine is authoritative and the models cannot modify these values. These mechanics are not a recreation of another RPG.

### Economy, characters, memory and maps (v0.7)

Each new branch starts with 12 coins, a travel blade, a travel coat and a supply exchange. Buy, Sell and Equip are deterministic actions. Gear has a rarity and power; equipped weapons add damage, armor reduces damage. Encounters and completed quests award coins. The map shows accepted travel routes, not invented geographical distances. NPC profiles include persistent personality, goal, mood, location and progress; their bounded activity progresses every three turns. The Game Master can propose validated NPC goal changes, movement to visited locations and merchants. This is engine-driven world progression, not autonomous LLM agents acting in the background.

A bounded 150-entry memory stores accepted facts and game events, retrieves up to 12 relevant/anchor records and includes four recent turns in each v4 prompt. Run memory checks after a completed turn to ask each model for a canonical archived fact and compare its answer with the exact reference (case/punctuation normalized). These separate Ollama requests evaluate retrieval-assisted recall, not unaided memory. Results are saved per campaign and excluded from narrative metrics.

## Automatic illustrated campaigns (v0.7)

**Cinematic** is selected by default: generate opening world and character artwork only once a campaign is created from its scenario and character details, then a new landscape for every valid narrated response, including dialogue, rest, exploration, battle and rejected explicit events. Each model branch displays its latest illustration and preserves previous images in its history. The opening pair is shared. **Balanced** illustrates major accepted events only. **Performance** disables automatic image generation; manual illustration is still available. Switch modes within a live campaign. Benchmarks always disable automatic art.

### Setup assistant (Windows)

This still requires an independently installed local Stable Diffusion-compatible image backend. The EXE does not contain model weights, Python GPU libraries, or the WebUI. In the **Illustrations** section expand **Set up local image generator**. The helper is an optional downloadable Windows CMD that checks Git and Python 3.10, asks permission, clones the official AUTOMATIC1111 repo to a dedicated local directory and starts it with the API enabled. It does not require administrator privileges and does not modify existing WebUI installs. Requires internet for first-time dependencies/model downloads, and suitable hardware. Alternatively, follow the [official hardware-specific installation guide](https://github.com/AUTOMATIC1111/stable-diffusion-webui#installation-and-running), install a checkpoint, and run WebUI with `--api --port 7860` (see [API docs](https://github.com/AUTOMATIC1111/stable-diffusion-webui/wiki/API)). Do not use public/listen mode. Use **Check connection**; a ready local API with at least one checkpoint is required. If a dependency fails or your hardware is unsupported, follow the upstream guide; no real GPU installation has been validated by our CI.

The **Fast** setting uses 768×432 landscape and 384×576 portrait, 14 sampling steps; **Balanced** uses 1024×576 and 512×768, 20 steps. **Refine initial prompts using a local LLM** optionally asks the first selected Ollama model in Live mode to write two supplemental visual descriptions as a separate request; the actual scenario and character inputs remain in the image prompts. This is not a Game Master result; if refinement fails, the original direct scenario/appearance prompts are used. Prompt source, prompts, dimensions and requested seeds are saved in artwork metadata. The generated images are illustrations, not authoritative game state.

Cinematic mode can generate as many as 600 turn illustrations (100 turns × six branches), plus opening artwork; generation time and disk usage can be substantial. Image jobs and model jobs are serialized. Stop after current image cancels remaining requests. A two-image opening pair commits only when both images succeed; saved turn images survive later failures. If the image API is offline or lacks a checkpoint, play remains possible without illustrations and users can retry. No stock or preset images are shown, even on first launch. Character appearance is included in visual prompts; exact identity consistency is not guaranteed. The same seed need not reproduce identical images across checkpoints, versions or hardware. Generated PNGs are kept in the database's sibling `art` directory; JSON exports contain image metadata, not image bytes. Avoid simultaneous image generation and LLM benchmarks.

### Structured Game Master output

In v4 the model sees the scenario, player action, resolved engine state, engine outcome, retrieved memory and four recent turns within its own branch. It returns an object with:

- narrative: one paragraph (maximum 2,200 characters)
- choices: two or three distinct optional player actions (maximum 160 characters each)
- event: kind, target (NPC name or quest title for named events; otherwise empty), detail (maximum 120 characters, empty for none)

Model outputs are generated through Ollama structured JSON with temperature 0.5, 8192 context tokens, 640 output tokens, campaign seed + turn and keep-alive 0. Not all model runtimes are deterministically reproducible, and long histories may exhaust model context. Qwen3 thinking is disabled. The prompt asks for English narration and player agency. Choices are suggestions, not executed automatically.

A failed/invalid model response is recorded as no valid narration; mechanical consequences still advance. An explicit disallowed event is rejected while retaining the returned narrative for inspection. This does **not** yet detect all contradictions made in free-form text.

## Research protocol

For first comparisons, freeze the scenario, starting location, seed, model tags/digests, inference settings and sequence of player actions. Record actual hardware, Ollama version and concurrency. The shared input remains identical across branches, but their worlds diverge; after divergence an action may fit one narrative better than another. This is a meaningful interactive test but not a controlled claim of equal narrative difficulty. Repeat with multiple scenarios and seeds.

The dashboard currently reports *mechanical output diagnostics*: attempts, valid structured JSON, rejected explicit state proposals, malformed outputs, inference failures, accepted events and mean request latency. These are not creativity, narrative quality, safety or general reasoning scores. Historical scripted timings and outputs are not model measurements. No automatic creativity score or model-voted Game Master has been implemented. Human assessments and automated scenario suites are supported. Persistent NPCs, quests and engine-controlled encounters are available.

Upcoming work: independently validated scenarios and memory probes, independent human ratings, longer sessions and a cost/quality analysis.

### Human evaluation and research export (v0.5)

Open **Human evaluation → Open blind review**, select a completed turn, and score each eligible response from 1 to 5 on narrative coherence, player agency, creativity, rule fidelity and world continuity. The response order is deterministically pseudorandomized per campaign/turn; model labels are hidden in this view. This is not a fully blinded experiment if you have already seen the model-labelled branches or recognize writing styles. The rubric, recent context, mechanical outcome and accepted event are visible. Malformed/inference-error/skipped responses are not rateable; explicit rule violations are rateable and should be judged accordingly. Ratings persist separately in SQLite with one score per model/turn; saving again updates the existing evaluation.

**Show model comparison** displays mean human ratings, rating coverage, structured output validity, explicit event acceptance and latency. It does not claim statistical significance or rank models by a synthetic creativity score. **Export research CSV** contains per-model aggregates, token counts where provided, completion counts and rating dimensions; JSON exports preserve individual scores, notes, mode and raw turns. Historical scripted results must not be used as live model performance. For meaningful analysis use balanced rating coverage across models, independent raters or separately saved campaign replicas, fixed scenarios and seeds, and report missing or invalid responses.

### Automated scenario suites (v0.6)

Use **Automated benchmark** in the sidebar. Choose Quick (2 detailed scenarios) or Full (6), and 1–3 fixed seeds (11, 23, 42). Each scenario has eight predefined actions, so Quick with one seed and six models requests at most 96 responses; Full with three seeds and six models requests at most 864. Selection and concurrency are inherited from the New campaign form. New runs use actual local Ollama models and fixed difficulty. Every case creates a separate archived campaign with an explicit suite version, scenario, action list and seed. Generated art is disabled to isolate workload. No tests run until you explicitly click **Run benchmark**; Live confirms the request.

The runner persists the case list and every committed shared turn, permits one suite at a time, and blocks simultaneous manual model/image jobs. Click **Pause after turn** to stop once the current shared turn commits, then Resume to continue from its next action. If the launcher closes, the persisted suite displays Interrupted when reopened; Resume reuses the saved campaign IDs. Completed runs and partial results can be inspected with View results; click Open campaign to review individual turns and submit human ratings. Exports provide per-model aggregate CSV and JSON with per-case summaries, settings, seeds, scenarios and action sequences. Actual request totals can be below the upper bound when branches end. Latencies are descriptive request metrics, not wall-clock benchmark throughput. Model errors are recorded and do not silently disappear. Fixed action sequences may fit different branch histories unequally; these are behavioral stress tests rather than validated objective narrative-quality labels.

## Persistence and local privacy

New and completed campaigns are stored at data/campaigns.sqlite3 (or the chosen --data path). The entire shared turn is saved in one transaction. If the server stops during inference, the incomplete turn is not saved; reopen the campaign and submit it again. Each campaign records mode, model tags/digests in Live mode, rules version, settings, seed, events, failures, timings and text history. Export includes user-entered prompts and generated narration. Review before sharing. Database is not encrypted. No cloud API, no analytics, no automatic model download. Keep it local.

## Tests

    python -m unittest discover -s tests -v
    node --check web/app.js

CI additionally runs a browser smoke test with Playwright, using local HTTP fixtures for Ollama and Stable Diffusion. The Windows executable is also smoke-tested against the Ollama fixture. No real model weights or actual inference are required for these checks.

**Repository licence:** to be selected by the owner. Third-party models retain their own licenses and terms.
