# LLM Dungeon Council · v2.0.0

A local, original tabletop-style RPG laboratory by Diogo Barros. Compare how small language models act as independent Game Masters under a shared scenario, player actions and controlled dice rolls.

## v2.0.0 — Duskbound Expedition

An original party-based tactical RPG mode, selected by default in New campaign. All six installed Ollama models cooperate in one canonical adventure: Story Director (Llama), Tactician (Qwen), Worldkeeper (Gemma), Companion Writer (Ministral), Quest Weaver (Phi), and Cinematic Designer (Granite). Five concise structured advisory calls feed one director response. Advice cannot change deterministic combat or resources; unavailable advisers are recorded and the director continues. Council reports can be expanded beneath the party panel. Minor grid steps, guard and in-combat healing resolve locally without model calls to keep combat responsive. Major actions, initiative, attacks and round resolution use the council. The original Fighter and legacy modes remain available.

- Three original shuffled opening adventures, a player Fighter and two autonomous allies: Mara Vale and Sable Flint.
- A tactical 8×5 battlefield, walls, 3 movement points, 1 action and 1 bonus action per round. Click green adjacent tiles to move, select hostile tiles to target, use Strike or Bow Shot (4-tile range and wall line of sight), Guard or Second Wind, then End round for ally and opponent turns. The seeded d20 still waits for the player's roll; narration is prepared in the background without revealing or committing the outcome.
- Defeat squads to earn XP and coins; level up to 5, gaining HP and eventually proficiency. Camp rests also recover companions. The expedition ends if the hero falls.
- Responsive obsidian/copper tactical UI, animated target highlights, HP and resource meters, combat log and reduced-motion support. Existing local illustration/backdrop workflow remains available.
- New mode requires six models; parallel adviser calls can be configured from 1–3. Actual latency depends on local model loading/hardware, and prepared narration may not finish before a very fast dice click. This is a grid-based prototype with original mechanics, not a reconstruction of another game or a complete 5E rules implementation. Coins are currently a progression counter, not a shop currency.

## v1.2.0 — Predictive dice resolution

Enabled buttons darken on hover with a short transition. In live manual-roll adventures, the GM starts narrating as soon as the D20 becomes available. Because the existing seeded engine already determines the exact roll and its consequences, the app prepares that outcome on a private copy rather than spending two model requests on success and failure guesses. The click still reveals the same die; no state, narration, or artwork is committed until the player rolls. If the draft finishes first, the GM-ready indicator appears; rolling early simply waits for any remaining inference. Cancelling discards the private draft and lets an already-running request finish before accepting another turn. No extra inference or image requests are added, and benchmarks retain their original automatic path. The archive separates player wait, draft latency, and remaining post-click processing time; measured speedup depends on hardware and how long the player waits.

## v1.1.0 — Living scenery

The adventure now uses the current locally generated world, action or outcome as a cinematic background, shared by the scene stage and the page. A different shot selected in the filmstrip immediately changes the backdrop; follow-latest remains the default. When only an older illustration is available, the existing turn/previous-scene label remains visible. The backdrop is decorative and intentionally uses cover; select **Artwork** to see complete native-aspect images in the existing inline gallery. Page backdrop can be disabled under Image settings without changing generation. No image is shown before a campaign has been opened; no stock images, extra image model requests or image downloads are added.

The responsive adventure now has a compact scene/title/turn/location stage, a symbol-led Fighter dashboard with portrait, HP, AC, initiative, proficiency, weapon mastery, resources and all six ability modifiers/scores. Quick actions use icons and labels, story and input sit together, and campaign details and GPU/RAM diagnostics expand on demand. Legacy campaigns, exports, manual D20 rolls, image modes, benchmark suites and all game mechanics are preserved.

## v1.0.0 — Fighter adventure (2024 rules)

New adventures default to a single Game Master and a **level-1 Fighter test** using the public, open-licensed **[SRD 5.2.1](https://www.dndbeyond.com/srd)** (2024 revised fifth-edition rules). An original starter scenario is selected randomly; shuffle or edit it before play. The game is independent, not an official Dungeons & Dragons product.

- Fixed Human Soldier build: STR 17, DEX 13, CON 15, INT 8, WIS 12, CHA 10; proficiency +2; STR/CON saves; Athletics, Intimidation, Perception, Survival and Insight. Defense fighting style; Tough and Savage Attacker. Chain mail and shield gives AC 19; greatsword loadout AC 17; 14 HP, one d10 Hit Die.
- Checks and saves use the selected ability, applicable proficiency and GM-assigned DC; advantage/disadvantage use two d20s. Natural 1/20 are special on attack rolls and death saves, not ordinary checks.
- One-opponent initiative and automatic opponent turns. Longsword (Sap), shortsword (Vex), greatsword (Graze). Critical hits double weapon damage dice; Savage Attacker uses the higher of two damage rolls. Second Wind: two uses, d10 + level, optional bonus action before attack; short rest restores one use, long rest restores all. Dodge, short/long rest, death saves, stabilization and recovery are engine-owned. Random seed and dice are recorded; the primary d20 still waits for your click.
- The GM selects the action, relevant skill, DC and contextual advantage, then narrates the fixed mechanical outcome. Manual controls are available for transparent testing. Cinematic images, concise narration, campaign deletion and saved data remain available.

**Scope:** This is a deliberately bounded implementation rather than all of the 2024 tabletop rules. Fixed character creation and loadouts, one original enemy stat block, abstract positioning, no tactical movement, opportunity attacks, reactions, full conditions, spells, leveling, Human Heroic Inspiration, crafting, coin economy or complete monster/NPC rules. The enemy does not attack unconscious characters. Rest assumes a safe uninterrupted period; the clock uses abstract exploration minutes. No automatic claim of full rules compliance. The original Lantern rules are still available for legacy campaigns and benchmark comparability; previous research results are not retroactively mixed with Fighter results.

This work includes material from the System Reference Document 5.2.1 (“SRD 5.2.1”) by Wizards of the Coast LLC, available at https://www.dndbeyond.com/srd. The SRD 5.2.1 is licensed under the Creative Commons Attribution 4.0 International License, available at https://creativecommons.org/licenses/by/4.0/legalcode.

**Illustrated continuity (v0.9.6):** Visual prompts now use compact canonical hero appearance, explicitly named NPC or encounter descriptions, and historical branch location/time anchors. Old turns are illustrated with their own saved state rather than present-day state; no extra inference or image downloads. This is text conditioning, not identity-locked image-to-image generation, so visual details can still vary. Inline previous/next controls and Follow latest make browsing the filmstrip easier. The story is placed before your next action, with detailed image monitoring below gameplay.

**Immersive storyboard (v0.9.5):** Adaptive Game Masters now plan up to six images, favouring 1–2 for quiet moments, 3–4 for exploration and encounters, and 4–6 for complex dramatic scenes. An explicit empty plan is still valid when nothing new is visible. The large in-panel artwork follows completed shots as they arrive; select a filmstrip thumbnail to keep your chosen shot displayed. All images are saved and accessible in turn history. No fullscreen dialogs or stock images. Existing adaptive campaigns receive the richer planning automatically; narration remains concise. More images may increase local generation time.

**Cinematic storytelling (v0.9.4):** New adventures default to GM-decided illustrations. The same structured narration response includes an ordered plan of zero to four distinct visual moments (short caption + description). Images are generated and saved sequentially, displayed as soon as each arrives, and archived by branch and turn. An explicit empty plan skips generation; invalid or missing plans fall back to one scene, while rejected game events are not illustrated. The previous one-image and two-image modes remain available under Image settings; existing campaigns retain their preferences. Short narration now targets 2–3 simple sentences, at most 38 displayed words, with 2–5-word suggestions. Full responses remain in the archive. No new image engine or model download is needed. Opening world/portrait generation remains atomic.

**Native-aspect artwork (v0.9.3):** Image frames now follow the decoded artwork's aspect ratio (using saved dimensions immediately when available) instead of forcing a square image into a wide box. Scene, action, GM response, character portrait and history/branch illustrations scale to the available width and viewport height without stretching, cropping or dark side bars. Existing generated images are reused unchanged.

**Click-to-roll (v0.9.2):** In interactive adventures, submit an action, then click the highlighted D20 when a check is required. Originally, the server waited without resolving or narrating the action until the click; v1.2 prepares the private draft while the die is waiting. The committed turn and artwork still wait for the click. The value comes from the same deterministic engine (campaign seed + turn); the animation and sound play on your click, not automatically. Rest, routine and other no-check actions proceed immediately. Cancel action restores the text without committing a turn; reloading the browser while the local server remains open preserves the pending roll. Closing the server discards uncommitted actions. Automated benchmarks retain automatic resolution and reproducibility. Human waiting time is logged separately from inference timing.

**Campaign management and dice feedback (v0.9.1):** Click × next to an unwanted saved standalone campaign and confirm permanent deletion. Its story, ratings, memory checks, and generated artwork are removed locally; other campaigns and benchmark results are protected. Wait for active model or image jobs before deleting. Existing JSON/CSV exports are not removed. The latest actual engine d20 roll has a short tumbling animation, result, modifier and difficulty, with an original procedural dice-rattle sound from the browser's Web Audio API. Sound can be muted (remembered locally); reduced-motion preferences skip the animation. No animation or sound replays on loading a saved campaign, and routine actions without a roll do not show a dice result.

**Free-form actions (v0.9.0):** Type any action in a single-player live adventure. The selected model makes a separate structured intent classification; original deterministic game rules decide outcomes, with no dice for harmless routine actions. Invalid classifications do not commit a turn. Advanced controls allow explicit action types. New campaigns default to short, plain-English narration (2–3 short sentences) and brief optional suggestions; v0.9.4 tightened these limits to 38 displayed words and 5 words per suggestion. Detailed mode and full archived responses remain available. Existing campaign and benchmark settings are preserved.

**Interface (v0.9.0):** New campaign, Adventure and Research are separate views. New story campaigns choose one Game Master; existing multi-model campaigns and multi-model benchmarks remain supported. Advanced settings, world details and queue entries are expandable. The single-player view shows the most recent action and GM response in resolution-aware, aspect-ratio-preserving frames, without pop-ups or full-image links.

**Research question:** How effectively can small, locally deployed language models manage complex, persistent and interactive narrative environments?

This is a separate project from [LLM Safety Council](https://github.com/Rawerinno/llm-safety-council). The original adventure and game interface use an open-licensed 5E-compatible rules subset in Fighter mode. This release is a working research prototype, not a finished RPG.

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
- Deterministic d20 resolution; legacy original rules and the open-licensed Fighter subset; no copied commercial assets.
- A Game Master proposes one narrative world event; only the motor can apply it.
- Configurable 1–3 concurrent requests; sequential default, model unload after each request to reduce memory demand.
- SQLite archive of every completed shared turn and per-branch history, JSON export.
- Explicit invalid output, inference error and rejected event diagnostics, plus request latency and accepted event counts.
- Live-only new campaigns and benchmarks. Legacy scripted archives remain readable/exportable, but cannot be continued.
- Local HTTP only, no remote inference API.

## Legacy rules: Lantern Rules v4 (research and archived adventures)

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

## Optimized illustrated campaigns (v0.8)

The default engine is **Intel OpenVINO** with Turbo quality (512×512, 4 denoising steps). Ultra Fast uses 384×384 and 2 steps, Cinematic uses 640×640 and 8 steps. All are experimental profiles for the official Intel-converted [LCM DreamShaper v7 FP16 model](https://huggingface.co/OpenVINO/LCM_Dreamshaper_v7-fp16-ov), not actual SD-Turbo weights. Few-step LCM is selected because the OpenVINO IR is published by Intel. Image quality and performance on specific integrated GPUs are not yet measured. Existing Stable Diffusion WebUI remains supported on port 7860 with its original Fast (14 steps) and Balanced (20 steps) profiles, not low-step LCM settings. Earlier campaigns retain their image settings; use Campaign image settings to migrate.

### Intel Windows setup (recommended for Iris Xe)

1. Select **Intel OpenVINO** in Illustrations, expand **Set up local image generator**, and download **Intel-Image-Setup.cmd**.
2. Run the helper and approve its installation. It uses Python 3.10 from the Windows Python Launcher, creates a separate venv under `%LOCALAPPDATA%\LLMDungeonCouncil\image-intel`, installs OpenVINO GenAI and downloads the named public model from Hugging Face. Several GB of download and disk storage are needed. It never removes the existing WebUI and does not install CUDA/PyTorch. The helper does not need admin rights.
3. Keep the helper console open. When it prints the API address on port 7861, click **Check connection**, which shows the chosen device. GPU is selected if OpenVINO reports it available; if initial GPU compilation fails the service falls back to CPU. First image includes model compilation, later calls keep the pipeline loaded. CPU fallback may be slow. The individual device must be tested on actual hardware.
4. After the first installation, the EXE attempts to start the installed service at launch, without ever installing dependencies or downloading models automatically. If it does not start, launch the helper again or inspect `image-intel\service.log`. There is no need to run the old WebUI simultaneously. An already-running companion is reused. `--no-image` prevents auto-start for controlled benchmarks.

### Live image monitor (v0.8.1)

Under the scene illustration controls, the live monitor shows the active image, completed images, the current denoising step and percentage, elapsed time, estimated **remaining denoising time**, and the current/next queued images. Compilation and final decoding are separate phases with no invented completion percentage or ETA; estimates will vary by hardware and warm-up. Intel image generation uses actual GenAI callbacks. The Windows GPU metric is the busiest GPU engine attributed to the image service process, not total GPU utilization; RAM is system-wide used/total. Counters unavailable on a particular Windows configuration are shown as unavailable. Legacy WebUI reports its own sampling progress and ETA if available; GPU/RAM are not provided by its API.

**Upgrade from v0.8.0:** close the old Intel setup console (and the old Dungeon Council), then start the new EXE. The launcher updates only the dedicated companion Python script, keeping the installed venv and weights. If an old companion is still running, close it and restart the EXE; alternatively run the updated Intel setup helper (the model-ready marker prevents redownloading weights). Existing campaigns are unaffected. Step telemetry is verified with HTTP and browser fixtures; actual GPU performance/counter availability must be tested on Windows hardware.

Legacy WebUI users can select **Existing Stable Diffusion WebUI**, launch their existing service with `--api --port 7860`, and select a checkpoint. The legacy setup helper fixes the old origin check and uses a compatible CLIP build constraint and the maintainer's [replacement Stable Diffusion repository](https://github.com/AUTOMATIC1111/stable-diffusion-webui/discussions/17212). It is mainly for NVIDIA hardware. Both image engines bind only to loopback. No image prompt is transmitted to an external inference service.

### Image scheduling and latency

**Cinematic** renders an opening world and character pair, then illustrates valid narrated turns. New campaigns default to **GM decides (0–6)**: the selected model returns an ordered, bounded plan as part of its narration. Distinct frames are saved and displayed progressively. Select the previous pair mode for an intended-action image (before resolution) and a narrated-outcome image, or GM response only to reduce generation time. By default only the focused Game Master (first selected if viewing all) automatically gets illustrations. Choose All Game Masters to illustrate all branches. Each branch retains its own scenes, without borrowing images from unrelated narratives. Scene reuse is off by default and does not override an explicit GM image plan. In legacy modes, when enabled, it skips automatic generation for routine/rest/talk/investigate with no accepted event or active encounter when a matching location illustration already exists; this is a heuristic, not visual equivalence. Prior illustrations are explicitly labelled, and missing turns can be illustrated manually. **Balanced** limits images to major accepted events. **Performance** disables automatic images. No images are generated or displayed before creating a campaign.

With background generation enabled, manual turns in the same campaign can continue while artwork is generated. The currently running image finishes; paired and GM-decided images retain background turns in order (within the 600-image cap); legacy single-scene mode coalesces queued turns to the latest batch. Older missing images remain manually illustratable. Initial optional Ollama prompt refinement blocks turns for that opening job. Background work can compete with Ollama for RAM/CPU/GPU, so disable it or use Performance for meaningful timing comparisons. Automated benchmarks never generate artwork and cannot run while an image job is active. The image duration is recorded separately from Game Master latency. Stop after current image cancels remaining requests. Opening artwork is committed as a pair; previous images survive failed generation. Saved PNGs and metadata are local, with no stock images. Consistent character identity and reproducibility across models/hardware are not guaranteed.

### Structured Game Master output

In v4 the model sees the scenario, player action, resolved engine state, engine outcome, retrieved memory and four recent turns within its own branch. It returns an object with:

- narrative: one paragraph (maximum 2,200 characters)
- choices: two or three distinct optional player actions (maximum 160 characters each)
- event: kind, target (NPC name or quest title for named events; otherwise empty), detail (maximum 120 characters, empty for none)

Model outputs are generated through Ollama structured JSON with temperature 0.5, 8192 context tokens, 480/640 output tokens (short/detailed), or 1536/1792 when requesting an adaptive image plan, campaign seed + turn and keep-alive 0. Not all model runtimes are deterministically reproducible, and long histories may exhaust model context. Qwen3 thinking is disabled. The prompt asks for English narration and player agency. Choices are suggestions, not executed automatically.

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

