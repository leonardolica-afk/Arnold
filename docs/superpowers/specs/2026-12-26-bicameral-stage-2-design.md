# The bicameral mind, stage 2: the Overview as a live node graph (design)

Date: 2026-12-26. Status: built in 0.52-0.55 (live route, memory node, links, presets). The owner asked for
model drop-downs in the Overview's nodes (done in 0.51) and said "continue the next phases". The owner has opted out of questions, so every call here is mine *(my call)*. The
owner can overturn any of them.

## Intent

This is the owner's canon for the stage after the Conversational Cortex. Their earlier words:
* the Overview becomes semi n8n-style;
* right-click adds nodes ("Remote thinking" for APIs, "Routing", databases of .md files);
* node outputs are wired to inputs;
* arrangements are saved as presets;
* memory is shown as a node.

Why: the owner wants to see, and later steer, where each answer comes from. Today the map shows only which
parts are running. It does not show what a turn used.

## Goals, in order *(my call)*

1. **0.52, live route.** Each turn's route is drawn on the Overview as it happens. Nodes light in the order
   they were used, and their links carry the flow. A strip says what each part did and for how long. The last
   route stays on the map until the next turn.
2. **0.53, the memory node.** The Hippocampus shows what reached the turn: the standing rules and the facts
   given to the model, and the facts learned after the turn. It lights in the route when either happens.
3. **0.54, links as connections.** Right-click a link to disconnect a part from the CORE, or to connect it
   again. Each link is a switch that already exists:
   * Visual Cortex: visuals on or off;
   * Auditory Cortex: speak replies;
   * Prefrontal Execution: the web search switch;
   * Hippocampus: learn as we talk, plus one new switch, "Give memories to the model" (0.54). Before it,
     memories always reached a local model, so a cut link would have changed nothing. A cut turns both off;
   * Conversational Cortex: on or off.

   A cut link is drawn as cut, and every other place that shows the switch agrees with it.
4. **0.55, presets.** Named arrangements: the node positions, the link states and the Cortex's model. "Save
   as preset…", load, delete. A built-in "Default" restores the shipped arrangement.

## Non-goals (these wait for the owner)

* Adding nodes by right-click: Remote thinking, Routing, .md databases.
* Free node-to-node wiring that invents new routes.
* A preset that switches the reasoning model. A 16 GB load from a menu click is too heavy to happen as a side
  effect.
* The second GPU.

## Rules

* The route is a record of what happened, built from the chat's own signals. It never guesses ahead. A part
  that was not used is not lit.
* A link changes nothing that the existing switches could not already change. The rules from stage 1 still
  hold:
  * one part decides the facts;
  * the Cortex never states facts;
  * remote models are used only with consent.
* Nothing on the page is sample data.
* With reduced motion there are no pulses: colours and step numbers carry the route.

## Approaches considered for the live route

* **A watcher outside the chat (chosen).** It is fed by the signals the chat already emits: the turn's user
  message, the request start, search, drawing, thinking done, learned memories, speech. Two small signals are
  added where nothing exists yet: `request_started`, and in 0.53 `recalled`. The chat's flow is untouched.
* **Steps written inside the chat's turn code.** This is precise, but it means edits in about ten places of the
  largest file, for a view.
* **Reading the finished message's record after the turn.** This is simple, but nothing would move while the
  turn runs, and "live" was the point.

## Design of 0.52

* `core/turn_route.py`:
  * `TurnRoute` is pure and testable. It holds steps: node, what, start, end, measured from the turn's start.
    Its methods are `begin`, `enter`, `leave`, `note`, `finish`, `order`, `active` and `summary`.
  * `RouteWatcher` (`services.route`) connects it to the chat and the speech director and emits `changed`.
* What lights:

  | node | step | from |
  |---|---|---|
  | Auditory | "heard" | a turn sent by voice |
  | Cortex | "small talk" | it answers alone |
  | Cortex | "opener" | a slow turn |
  | Prefrontal | "web search" | `searching` |
  | Visual | "drawing" | `visual_busy` |
  | CORE | "thinking", then "answering" | its request start, then `phase` |
  | Auditory | "speaking" | `speech_started` and `speech_finished` |
  | Hippocampus | "learned N" | `memory_learned` |

* The canvas:
  * Links of the route are drawn in the node's colour, brighter than the rest.
  * Pulses run faster on a link with an open step: toward the CORE for what feeds it, outward for what it
    drives.
  * A step number sits on each node used.
  * When the turn ends, the route stays drawn but dims, until the next turn.
* The strip, painted at the bottom of the canvas, reads either "Now: …" or "Last turn: …", with each part and
  its time.

## Left to the builder

The exact colours and timings of the pulses; how the strip shortens in a narrow window.
