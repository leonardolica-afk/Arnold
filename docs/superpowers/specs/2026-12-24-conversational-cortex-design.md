# The bicameral mind, stage 1: the Conversational Cortex (design)

Date: 2026-12-24. Status: the owner asked to start the implementation ("continue bugfixing and start the
implementation of the bicameral mind"), after declaring the stage canon. Calls marked *(my call)* are mine;
the owner can overturn any of them.

## Intent

The owner's idea, from Kahneman's *Thinking, Fast and Slow*: a small, fast model that "starts talking right
away", makes small talk, "knows it is dumb", buys time while the big model thinks, shares the context and runs
independently; the big model then gives the better reply. The core decides where each answer comes from.
Later stages add an n8n-style Overview (nodes, wiring, presets, a memory node, Remote thinking, Routing).

Why: Arnold feels slow. In the owner's conversations a song request waited 30 s for its first word and chart
turns took 40-50 s; most turns were small talk that a big model answered at big-model speed.

## Stage 1 goals

1. **A second local model, the Conversational Cortex**: a small chat model in its own llama-server, beside the
   reasoning model (the CORE). It never talks to the network.
2. **Small talk answered by the Cortex alone**: greetings, thanks, "how are you", acknowledgements,
   farewells and short reactions, in English and Portuguese. The big model is not called for them.
3. **Openers on slow turns**: when the big model will take a while (a web search, a visual drawn first, a
   model that thinks before answering), the Cortex says one short line at once, written and spoken, saying
   what Arnold is doing. The big model's reply follows in the same bubble.
4. **Visible**: the bubble shows the opener apart from the reply and says who answered; the Overview has a
   Conversational Cortex node (state, model, device, last route, time to first word, switches).
5. **Measured**: every turn records its route (who answered, why) and the time to the first word of the
   Cortex and of the big model.

## Rules (from the earlier discussion, not contested by the owner)

1. In each turn one part decides the facts: the big model. The Cortex only greets, acknowledges and says
   what is being done.
2. The Cortex never states a number or a name it was not given. A guard checks each opener; one that breaks
   the rule is replaced by a fixed line ("Let me look that up.").
3. The Cortex's words never feed the big model's facts or the memory: an opener is stored apart from the
   reply (`message["opener"]`), is never sent back to any model and never reaches the event log or learning.
   A small-talk reply is part of the conversation the user saw (the big model sees it as history, marked as
   Arnold's) but it is not learned from.
4. Remote models only with the owner's consent. The Cortex is local only in this stage.

## Non-goals (later stages)

The node editor, wiring and presets; the memory node; Remote thinking and Routing nodes; the Cortex
choosing routes itself; the Cortex talking more than one line during long waits; speculative decoding (the
Muse drafter); the second GPU.

## Anti-goals

The Cortex contradicting the big model or inventing facts; the Cortex slowing the big model (a GPU that
spills into shared memory makes the big model 5-10x slower, measured for System 1 on 2026-12-23); a gimmick
that chats before every quick answer.

## Approaches considered

* **A separate small model in its own server (chosen).** Independent and parallel, as the owner described;
  reuses `LlamaServer`. Costs about 1 GB of RAM and some CPU.
* **The big model with a second slot for openers.** No extra model, but it halves the big model's context,
  shares its compute, and openers wait behind its prompt processing. Not the "small fast model" asked for.
* **Fixed lines only, no model.** Instant and safe, but not conversation. Kept as the fallback when the
  guard rejects an opener or the Cortex is not ready.

For routing:

* **Rules (chosen for stage 1)**: deterministic, testable and free.
* The Cortex classifying each message costs time, and small models misroute.
* The Laya decision model is built for browser actions, not conversation.

## Design

### The Cortex runtime (`arnold/cortex/runtime.py`)

`CortexRuntime` owns a second `LlamaServer` (context 4096) and gives an `Endpoint` (kind "local").
* **Model** *(my call)*: the configured `cortex.model` (a registry key), or else the smallest downloaded chat
  model of at most 4 B parameters. Qwen2.5-1.5B-Instruct Q4_K_M is already on the owner's disk (1.1 GB), so
  nothing is downloaded.
* **Device** *(my call)*, the same rule as System 1:
  * the GPU only when it leaves 3 GB free beside the reasoning model;
  * otherwise the CPU (`--n-gpu-layers 0`), with up to 6 threads.
* **Start**: with Arnold when `cortex.enabled` *(my call: on by default; with no small model on disk the
  node says so and offers Discover)*. It can also be started, stopped or changed from the Overview node.

### Routing (`arnold/cortex/route.py`, pure)

`route(text, *, last_reply, planned, slow) -> Route(by, why, opener)`

* **"cortex"**, small talk the Cortex answers alone. All of these must hold:
  * the whole message is greetings, thanks, how-are-you, acknowledgements, farewells, reactions, "Arnold"
    and fillers (English and Portuguese, emoji and punctuation ignored);
  * at most 8 words;
  * not a yes or no;
  * Arnold's last reply did not end with a question;
  * the turn plans nothing else (no visual, search, picture, rule to learn or task).
* **"model" with an opener**, for a slow turn: it searches, draws first, or the local model thinks.
* **"model"**: everything else, as today.

### The opener guard (`arnold/cortex/guard.py`, pure)

* `clean(text, given)` returns the first one or two sentences, at most 25 words, with quotes and markdown
  stripped.
* It refuses an opener with any of: a digit, a URL, or a capitalized word (beyond the sentence start, "I"
  and "Arnold") that is not in the given text (the user's words and the action line).
* `fallback(action, portuguese)` gives the fixed lines.

### Prompts (`arnold/cortex/prompts.py`)

* **System prompt**: compact. It gives:
  * Arnold's name and humour setting;
  * the user's name and language when the profile allows it;
  * the standing rules (all of them, as the big model gets them);
  * the role: "You are the quick voice of Arnold's mind: warm, brief, a little playful. You never state
    facts, numbers, dates or names."
* **Small talk**: the last 6 messages and the user's message; one or two short sentences.
* **Opener**: only the user's message and the action line ("Arnold's main mind is searching the web for
  …", "… is drawing a line chart", "… is thinking it over"); one sentence of at most 15 words, without
  answering.

### The chat turn (`chat.py`)

After the plan, the search decision and the learning step:

* **"cortex"**: the assistant message is created with `by="cortex"` and
  `backend="Conversational Cortex · <model>"`. The request goes to the Cortex endpoint (thinking off,
  max_tokens 80). Streaming, the finish, stopping and errors work as for any reply. If the Cortex fails, the
  turn falls back to the big model.
* **Opener**: a second request to the Cortex starts together with the turn. Its text is held until it
  finishes, then guarded and stored in `assistant["opener"]`, with `message_updated` emitted. If the big
  model's first word comes first, the opener is dropped (it would only interrupt).
* **The route record**: `assistant["route"] = {"by", "why", "opener_ms", "first_word_ms"}`, also in the
  debug copy.
* **History**: `context_messages()` never includes `opener`. A Cortex reply is history like any reply, and
  `_remember` records it with `by="cortex"`; learning only reads user messages, as now.

### Voice (`voice/director.py`)

If a reply has an opener and none of its content has been spoken yet, the opener is spoken first, as its
own chunk. That chunk does not move the "heard" highlight of the reply text.

### The bubble (`ui/chat_page.py`)

* The opener is a muted italic line above the reply.
* The footer says "quick reply · Conversational Cortex" for a Cortex reply, or "opener by the Conversational
  Cortex · 0.7 s" for an opener.

### The Overview node (`ui/overview_page.py`)

**"Conversational Cortex"**, beside the CORE.
* State: Off / Loading / Ready / No model / Failed.
* Subtitle: model and device.
* Inspector:
  * Now: the last route and the first-word times;
  * Quick settings: Small talk alone, Openers;
  * Buttons: Load / Unload, Change model, Find small models.

### Settings (`ui/settings_page.py`)

A "Conversational Cortex" group: Enabled, Model, Device (auto / CPU / GPU), Small talk alone, Openers.

### Configuration defaults

* `cortex.enabled` True
* `cortex.model` ""
* `cortex.device` "auto"
* `cortex.small_talk` True
* `cortex.openers` True
* `cortex.ctx_size` 4096
* `cortex.threads` 6

## Testing

* Unit: routing (small talk in both languages; questions, yes or no, replies to a question and planned
  turns go to the model), the guard, the fallbacks, the prompts' contents and device choice.
* The chat with a fake server, end to end:
  * small talk goes to the Cortex endpoint and the big model gets no request;
  * a search turn gets an opener before the reply, and the opener never appears in the next request's
    messages or in memory;
  * a guarded opener falls back;
  * a Cortex failure falls back to the big model;
  * an opener arriving after the reply started is dropped.
* Voice: the opener is the first chunk spoken.
* UI: the bubble shows the opener line and footer; the Overview node and its switches.
* Real check (user-triggered budget, no download): the Cortex on the CPU beside the 27B, timing openers and
  small-talk replies on phrases from the owner's conversations.

## Left to the builder

Exact wording of the fixed lines and prompts; widget styling within the existing theme; the 4 B cap on the
automatic model choice.
