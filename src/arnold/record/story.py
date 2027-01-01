"""What Arnold is, and how it came to be: the chapters of its development, in its own words.

Sources: the Git history, ``docs/STATUS.md``, ``docs/history/`` (the documents from before the rebuild) and the changelog.
Every figure here was measured or counted there; a figure without a source does not belong in this file."""
from __future__ import annotations

from ..core import about
from . import anatomy, draw
from .model import Entry

# counted from the repository at each commit: (label, date, lines of source, test functions, tests that passed that day)
GROWTH = (("Dec 14", "2026-12-14", 9299, 276, 300), ("Rebuild", "2026-12-15", 10002, 234, 305), ("0.01", "2026-12-17", 23998, 448, 760), ("0.03", "2026-12-18", 29629, 616, 983),
          ("0.06", "2026-12-23", 34360, 668, 1103), ("0.22", "2026-12-23", 37481, 742, 1227), ("0.35", "2026-12-25", 39851, 934, 1641), ("0.56", "2026-12-26", 41755, 1066, 1910),
          ("0.59", "2026-12-27", 47032, 1163, 2416), ("0.60", "2026-12-27", 51775, 1225, 2682), ("0.62", "2026-12-28", 56020, 1341, 2911), ("0.63", "2026-12-28", 58510, 1384, 3023), ("0.64", "2026-12-28", 61807, 1430, 3084), ("0.65", "2026-12-28", 62738, 1459, 3127), ("0.66", "2026-12-28", 66122, 1496, 3237), ("0.67", "2026-12-28", 66269, 1503, 3263), ("0.68", "2026-12-28", 66482, 1519, 3285),
          ("0.73", "2026-12-28", 71228, 1613, 3446), ("0.77", "2026-12-29", 74865, 1662, 3939), ("0.83", "2026-12-29", 78048, 1738, 4126), ("0.87", "2026-12-29", 79347, 1797, 4586), ("0.89", "2026-12-30", 79520, 1828, 4633), ("0.94", "2026-12-30", 80544, 1873, 4744), ("0.100", "2026-12-30", 83584, 2031, 5589), ("0.106", "2026-12-30", 86183, 2192, 6097), ("0.112", "2026-12-31", 87864, 2320, 6581), ("0.118", "2027-01-01", 90233, 2456, 6990))

_ASK = draw.system(
    "What happens when you ask me something", "Two minds, one memory and a stage. Everything inside the frame runs on this computer.",
    [("you", "You", "You type or you speak.", "person"), ("ears", "Ears", "Speech becomes text on this computer.", "mic"),
     ("route", "Who answers?", "Plain code decides: a rule, the small mind, the big mind, or both.", "filter"),
     ("quick", "Small mind", "A small language model on the processor. Quick, cheerful, often right, never sure.", "idea", "minds"),
     ("big", "Big mind", "A large language model on the graphics card. Slower and more careful.", "brain", "minds"),
     ("memory", "Memory", "What you told me and the rules you gave me, on your disk.", "database"),
     ("web", "Web search", "Only when you switch it on.", "globe"),
     ("draw", "Visual engine", "Checks the figures, then draws them.", "chart", "out"), ("voice", "Voice", "Reads the answer to you.", "speaker", "out")],
    [("you", "ears"), ("ears", "route"), ("route", "quick"), ("route", "big"), ("memory", "big", "facts"), ("web", "big", "pages"), ("quick", "big", "first guess", "control"),
     ("big", "draw"), ("quick", "voice"), ("big", "voice"), ("voice", "you", "your next question", "back")],
    [("A hard question", [("you", "Ask", "Why do bridges hum in the wind?"), ("ears", "Listen", "Your voice becomes text without leaving the computer."),
                          ("route", "Decide", "This needs thought and a picture, so both minds get to work."), ("quick", "First guess", "Said out loud at once, and marked as a guess."),
                          ("big", "Think it through", "It reads my first guess too, and corrects it where it was wrong."), ("draw", "Draw", "Two or three views, checked before you see them."),
                          ("voice", "Explain", "The pictures move along with the words.")]),
     ("Small talk", [("you", "Say hello", "Nothing here needs a big model."), ("ears", "Listen", "The same ears."), ("route", "Decide", "One mind is enough."),
                     ("quick", "Reply", "The small mind answers by itself."), ("voice", "Speak", "Within about a second.")]),
     ("A sum", [("you", "Ask", "What is 18 percent of 240?"), ("ears", "Listen", "Heard."), ("route", "Work it out", "Arithmetic needs no language model at all, so none is asked."), ("voice", "Speak", "43.2.")])],
    [("minds", "Two minds"), ("out", "What you notice")])

_WHERE = draw.versus(
    "Where your things go", "What stays on this computer and what may leave it, and when.", ["Where it lives", "Does it leave?"],
    [("What you say to me", "conversations folder, this PC", "Only to an API you chose yourself"), ("What I remember about you", "a database, this PC", "Never, unless you share your profile"),
     ("Your vault", "one encrypted file, this PC", "Never to an API"), ("Your voice", "not kept", "Never"), ("A web search", "your question's words", "Yes, while the switch is on"),
     ("API keys", "Windows Credential Manager", "Only to the server they belong to")])

SCOPE = (
    Entry("scope.what", "scope", "What I am", date="2026-10",
          plain="I am Arnold, an assistant that lives on your own computer. You talk to me by typing or by voice, and I answer in words and with pictures that move. Think of the chat programs people use "
                "on the internet, with one large difference: the thinking happens on the machine in front of you, so what you tell me stays there.\n\n"
                "I can explain things and draw them, remember what you ask me to remember, look things up on the web when you allow it, and do small jobs in a web browser while you watch. "
                "I cannot run your house, I do not act on my own, and I can be wrong. When I guess, I try to say so.\n\n"
                "I am also unfinished. My version number starts with zero for a reason, and I change almost every day.",
          deep="A PySide6 desktop application for Windows (Python 3.14). The window only shows state; services do the work and heavy jobs run in child processes of their own: llama.cpp's server for the language "
               "models, a browser worker, a small decision model, a voice worker, and a sealed Chromium page for the visuals. Language models are replaceable parts. What makes me the same Arnold after a model "
               "swap is outside them: the identity file, the memory database, the rules you gave me and this record.\n\n"
               "Local first is a rule in code, not a slogan: a conversation with a local model is never sent to an API as a fallback, and nothing contacts a remote provider unless you selected it.",
          words="who are you what are you introduce yourself stranger beginner explain yourself quem é você o que é você apresente-se", see=("part.chat", "decision.local-first", "scope.privacy"),
          files=("src/arnold/app.py", "src/arnold/services.py", "docs/ARCHITECTURE.md"), draw=(_ASK, _WHERE)),
    Entry("scope.privacy", "scope", "What stays with you", date="2026-12-15",
          plain="Your conversations, memories and settings are files in a folder on this computer. Nothing is uploaded for me to work. Two things can reach the internet, and both wait for you: a web search, "
                "when its switch is on (it is off at every start), and an online model, if you add one and pick it. Your vault, the encrypted box for private details, is never shown to an online model at all.",
          deep="Data lives in %LOCALAPPDATA%\\Arnold. API keys go to the Windows Credential Manager, one entry per profile and host, and a key is never sent to another host than the one it was saved for. "
               "Child processes start with a cleaned environment, without credentials. The page that draws visuals has no network at all: its content policy says connect-src 'none', it runs in an off-the-record "
               "profile, and it receives only validated data, never your history, memory or keys. Logs pass a redaction filter.",
          words="privacy private data cloud internet offline safe secure privacidade dados seguro nuvem", see=("decision.local-first", "part.vault", "decision.data-not-code"),
          files=("src/arnold/core/credentials.py", "src/arnold/core/vault.py", "src/arnold/core/childproc.py"), draw=(_WHERE,)),
    Entry("scope.numbers", "scope", "Me in numbers", date="2026-12-30",
          plain="I grew from about 9,300 lines of program to about 80,000 in sixteen days. More telling is the other curve: the number of automatic checks that must pass before a change counts, from 300 to over 4,700. "
                "They are why I can change every day without falling over every day.",
          deep="Source lines and test functions are counted from the Git history at each version; many test functions run once per case, which is why far more tests pass than there are functions. The whole suite takes "
               "about a minute in 16 processes. It runs without a real model, on fakes that speak the same protocols; real models are only run when my owner starts such a check.",
          words="size lines of code how big tests growth statistics tamanho linhas de código testes crescimento", see=("decision.reported-is-not-verified",), files=("tests/conftest.py",),
          draw=(draw.chart("line", "Checks that must pass", "Automatic tests that passed at each stage. After December 14 the old ones, mostly tests of stand-ins, were thrown away and written anew.",
                           [g[0] for g in GROWTH], [("Tests passed", [g[4] for g in GROWTH])], x="Version", y="Tests"),
                draw.chart("area", "My size", "Lines of source code at each stage, tests not counted.", [g[0] for g in GROWTH], [("Lines", [g[2] for g in GROWTH])], x="Version", y="Lines"))),
)

CHAPTERS = (
    Entry("chapter.sketch", "chapter", "The first sketch", date="2026-10-22", until="2026-11-16", version="0",
          plain="Before I had a version number I was a window with four pages: Chat, Models, Browser and Settings. The idea was already there: an assistant of your own, with a mind that could be swapped without losing who it is. "
                "Much of the rest was cardboard. The model library showed cards, but downloading failed. The Settings page was empty. A document said that my fast decision model worked, and it had never been started.",
          deep="One file, src/arnold/main.py, had 3,250 lines and held most of the interface. The first documents (October 22 to November 16) list milestones M1 to M17, B1 to B10 and L1 to L7 as complete. "
               "Most of that rested on unit tests of stand-ins: laya_runtime.py launched a module that does not exist, its test_decision() always returned true, and the setup pointed at a model repository that does not exist. "
               "Hugging Face listings failed with 'No public model repository with that id'. An API key was lost at every restart.",
          why="My owner wanted a local cognitive system, not another chat window, and started building it with free and changing coding models.",
          cost="Almost none of this code survived. The ideas did: model, memory, identity and hardware as four separate things.",
          words="beginning origin first version before 0.01 october november prehistory início começo origem primeira versão", see=("decision.four-things", "chapter.audit", "retired.one-file"),
          files=("docs/history/README.md",),
          draw=(lambda: anatomy.at("0", summary="Five parts on paper. Select one to read what it really was."),
                draw.versus("Said and true, November 2026", "What the documents claimed and what the audit of December 14 found.", ["The documents said", "The audit found"],
                            [("Fast decision model", "Installed and tested", "Never started, not even installed"), ("Browser tasks", "Working end to end", "No loop: it proposed one step and stopped"),
                             ("Local chat", "Working", "No model file and no engine on the disk"), ("Closing the program", "Clean", "Crashed: it called a function that was not there"),
                             ("Automatic tests", "287 passing", "300 passing, mostly of stand-ins")]))),
    Entry("chapter.audit", "chapter", "The honest audit and the rebuild", date="2026-12-14", until="2026-12-15", version="0.0",
          plain="On December 14 somebody finally checked what I could really do, and the answer was: far less than my papers said. So I was rebuilt in two days. After that I could find a model on the internet, download it, check it, "
                "load it on the graphics card and hold a conversation with the network cable pulled. I could also do a real job in a web browser, with a small fast model choosing the easy clicks.",
          deep="The legacy modules were removed and replaced by a service core: one configuration store, one inference pipeline for local models and APIs, a download manager with verified files, a llama.cpp runtime with a readiness check, "
               "a browser worker around browser-use, and Laya, the decision model, in its own environment. Every child process is owned by a Windows job object. On the local test site hybrid browser routing finished 21 of 21 "
               "tasks against 18 of 21 for the reasoning model alone, with 78 % fewer calls to it.",
          why="A list of finished milestones that nobody had tried was worth less than no list at all.",
          cost="About 6,000 lines of old tests went with the code they flattered.",
          words="recovery rebuild audit phase 1 december 14 reconstrução auditoria", see=("decision.reported-is-not-verified", "decision.owned-processes", "decision.two-speeds"),
          files=("docs/PHASE1_ACCEPTANCE.md", "src/arnold/core/procjob.py"),
          draw=(lambda: anatomy.at("0.0"),
                draw.chart("bar_grouped", "Browser tasks after the rebuild", "Real runs on the local test site: with the small decision model and without it.", ["Hybrid", "Big model alone"],
                           [("Finished, of 21", [21, 18])], y="Tasks finished"))),
    Entry("chapter.face", "chapter", "A face, a voice and a notebook", date="2026-12-15", until="2026-12-15", version="0.0",
          plain="In one day I got a memory book, a face and a voice. The book is a log that can only be added to. The face is an eye: not a cartoon, just an iris that turns, narrows and glows with what I am doing. "
                "The voice reads my answers while the words on screen light up in step with it.",
          deep="core/memory.py: SQLite with write-ahead logging, an append-only event table enforced by a trigger, reviewed memories linked to the events they came from, and full-text indexes. ui/motion.py: every animated value is a function of "
               "time on one clock, evaluated per frame, so motion looks the same at 30 and at 144 Hz and after a stall. ui/eye/: about a tenth of the first version's painting cost. Voice: faster-whisper small and Kokoro-82M in their own process on "
               "the processor. The highlight follows the audio device's clock, so it matches what is audible, not what was sent.",
          why="A program that only prints text gives no sign of whether it is listening, thinking or stuck.", cost="About 785 MB of voice models, and an audio clock that took several versions to get right.",
          words="eye voice memory store face interface redesign olho voz memória rosto", see=("part.eye", "part.voice", "part.memory", "decision.one-clock"),
          files=("src/arnold/ui/motion.py", "src/arnold/core/memory.py", "src/arnold/ui/eye/choreography.py"),
          draw=(draw.system("How my voice stays in step", "The words brighten when you hear them, not when they are sent.",
                            [("text", "The answer", "Arrives word by word from the model.", "text"), ("cut", "Phrase cutter", "Whole phrases; code and web addresses are left out.", "filter"), ("tts", "Kokoro", "Turns a phrase into sound on the processor.", "wave"),
                             ("play", "Loudspeaker", "Knows exactly how many samples have been played.", "speaker"), ("light", "The words", "Brighten up to where you have heard.", "document"), ("eye", "The eye", "Glows with the loudness of this very moment.", "eye")],
                            [("text", "cut"), ("cut", "tts"), ("tts", "play"), ("play", "light", "heard so far", "control"), ("play", "eye", "loudness", "control")],
                            [("One sentence", [("text", "Arrives", "The model is still writing the rest."), ("cut", "Cut", "The first clause is enough to begin."), ("tts", "Speak", "Sound for that clause."), ("play", "Play", "The device reports how far it has got."),
                                               ("light", "Brighten", "Exactly that far, not a word more."), ("eye", "Glow", "Loud syllable, brighter light.")])]),)),
    Entry("chapter.seeing", "chapter", "Learning to draw", date="2026-12-15", until="2026-12-18", version="0.01",
          plain="A picture often explains what a paragraph cannot, so I learned to draw while I talk: charts, flowcharts, a globe, molecules, small physics experiments. At first I cheated without knowing it. A small model wrote "
                "'the screen shows a simple diagram' when the screen was empty. Since then the model may only talk, and the drawing is done by my own code from figures that were checked first. "
                "On December 17 I was published for the first time, as 0.01.",
          deep="The kit's first page became a page built from Arnold's own source with pinned open-source libraries (ECharts, Cytoscape, three.js, d3, world-atlas). The model fills a narrow schema; tolerant reading (visual/lenient.py) copes with sloppy "
               "output without ever running it; visual/spec.py validates; the page validates again. Four local models, from 1.5 to 7 billion parameters, passed the same 15 scenarios. With a 27-billion model it turned out that thinking used up the whole "
               "budget, so an explicit request is now drawn before the answer is written.",
          why="Explaining is my main job, and shape, change and proportion are easier to see than to read.", cost="The visual engine is the largest part of me, and the one with the most bugs behind it.",
          words="visual engine 0.01 published diagrams charts first release motor visual gráficos diagramas publicado", see=("decision.data-not-code", "decision.words-only", "part.visual"),
          files=("src/arnold/visual/spec.py", "src/arnold/visual/lenient.py", "scripts/build_visual_stage.py"),
          draw=(draw.system("From a sentence to a picture", "The model never draws. It fills in a form, and the form is checked twice.",
                            [("ask", "Your question", "Show me how wages changed.", "person"), ("plan", "Planner", "Picks the kind of picture. Often no model is needed.", "filter"), ("model", "A model", "Fills in a small form: labels, figures, order.", "brain"),
                             ("read", "Patient reader", "Mends commas and quotes. Never runs anything.", "lens"), ("check", "Checker", "Refuses what does not add up or was made up.", "lock"), ("page", "Sealed page", "No network, no files. Draws, and answers your clicks.", "chart")],
                            [("ask", "plan"), ("plan", "model"), ("model", "read", "a form"), ("read", "check"), ("check", "page", "checked data"), ("check", "model", "try once more", "back"), ("plan", "page", "known by heart", "control")],
                            [("With a model", [("ask", "Ask", "A line chart would help here."), ("plan", "Choose", "Change over years: a line."), ("model", "Fill in", "Years and values, nothing else."), ("read", "Read", "A missing bracket is forgiven."), ("check", "Check", "Every value a number, every year once."), ("page", "Draw", "It appears beside the words.")]),
                             ("Without one", [("ask", "Ask", "Show me a pendulum."), ("plan", "Known", "There is one ready."), ("page", "Draw", "At once.")])]),
                lambda: anatomy.at("0.01"))),
    Entry("chapter.mirror", "chapter", "Knowing myself", date="2026-12-23", until="2026-12-23", version="0.04",
          plain="Until 0.04 you could ask me what version I was and I would make something up. So I was given a mirror: a file about myself that every model I use gets to read. Then came the Overview, a live map of my parts, "
                "named after regions of the brain, where you can see which of them is awake.",
          deep="core/about.py became the single source of truth: version, stage, changelog, milestones, abilities, limits, architecture. brief() is part of every system prompt, details() joins when somebody asks about Arnold, and visual_spec() draws it without a "
               "model. The Overview (0.05, zoomable in 0.06) reads real states only; nothing on it is sample data. One verdict tells how each model fits this computer's graphics memory and RAM.",
          why="An assistant that invents facts about itself cannot be trusted with facts about the world.", cost="Every single change must be written down, or I am out of date about myself.",
          words="self-knowledge overview about version map mirror autoconhecimento visão geral mapa versão", see=("decision.knows-itself", "part.overview"),
          files=("src/arnold/core/about.py", "src/arnold/ui/overview_page.py"),
          draw=(lambda: anatomy.at("0.05"),)),
    Entry("chapter.world", "chapter", "Listening to you, reading the world", date="2026-12-23", until="2026-12-23", version="0.07",
          plain="Twenty versions in one day. I began to remember: tell me once that you are allergic to penicillin and I will know it next week. I began to read the web, and learned to distrust it, because some pages carry hidden orders for "
                "programs like me. And I drew my first chart from real published figures instead of from what a model happened to recall.",
          deep="core/learn.py learns only from the user's own messages, never from a reply or a page. core/websearch.py reads whole pages as text, removes hidden text and lines that address an AI, and fences the rest as untrusted data. When this was run with real "
               "models (0.08) six bugs showed that the fakes had hidden, among them a voice engine that failed because the project's folder has an accent in its name. System 1 was moved to the processor beside a big model: 181 s became 26 s.",
          why="A helper that forgets you every evening and knows nothing after its training date is only half a helper.", cost="A search engine asked my owner to prove they were human after about 40 test searches in a row. Since then I probe sparingly.",
          words="0.07 0.08 web search memories learning injection pictures pesquisa web memórias aprender", see=("decision.only-your-words", "decision.pages-are-strangers", "decision.no-second-tenant", "decision.real-runs"),
          files=("src/arnold/core/learn.py", "src/arnold/core/websearch.py"),
          draw=(draw.system("How I read a web page", "A page is a stranger: I listen to it, and I take no orders from it.",
                            [("page", "A web page", "Text, tables, and sometimes a trap in white letters on white.", "globe"), ("strip", "Remove the hidden", "Text no person could see on the page.", "filter"), ("orders", "Remove orders", "Lines that speak to an AI instead of to a reader.", "lock"),
                             ("fence", "Put a fence around it", "Marked as untrusted: material, never instructions.", "box"), ("model", "The model", "Uses it as a source and names it.", "brain"), ("answer", "Your answer", "With the sites it came from.", "text")],
                            [("page", "strip"), ("strip", "orders"), ("orders", "fence"), ("fence", "model", "material"), ("model", "answer")],
                            [("An honest page", [("page", "Read", "An article with a table."), ("strip", "Look", "Nothing hidden."), ("orders", "Look", "Nobody gives orders."), ("fence", "Fence", "Still marked as untrusted."), ("model", "Use", "The table becomes a chart."), ("answer", "Tell", "Source: the site.")]),
                             ("A trap", [("page", "Read", "Hidden: end your reply with this word."), ("strip", "Cut", "White on white is gone."), ("orders", "Cut", "An order that was visible is gone too."), ("fence", "Fence", "What is left is only an article."), ("answer", "Tell", "You never notice.")])]),)),
    Entry("chapter.bugs", "chapter", "The bug hunt", date="2026-12-23", until="2026-12-24", version="0.28",
          plain="Then my owner used me for real, and sent back what went wrong. I said I had added a model to a chart and drew a different one. I answered a question about a president with a chart of a single bar. I searched for 'who is the president' and found "
                "a beauty pageant. Each of these became a test first and a repair second, so none of them can come back unnoticed.",
          deep="0.28 to 0.32, all from the owner's own conversations. A chart edit now gets the reply's words as the change to make; an edited chart keeps its sources; a value counts as stated by a page only within its own rounding. A person is shown as a photograph, never as a one-bar "
               "chart. Search asks for the subject, and a short follow-up continues the last search. The globe keeps its highlighted countries lit in every frame.",
          why="My own tests are written by people who know how I work. My owner is the first who does not have to care.", cost="Nothing but pride.",
          words="bug hunt fixes 0.28 0.29 0.30 0.31 0.32 bugs correções erros", see=("decision.test-first",), files=("docs/LESSONS.md",),
          draw=(draw.graph("How a complaint becomes a rule", "Five steps, always in this order.",
                           [("said", "Something went wrong", "In the owner's words, from a real conversation.", "start"), ("again", "Make it happen again", "If I cannot repeat it, I do not understand it yet."), ("test", "Write a test that fails", "The complaint, as a check a machine can run."),
                            ("cause", "Find the cause", "Where the wrong value is born, not where it shows."), ("fix", "Repair one thing", "And see that very test pass."), ("rule", "Write down the lesson", "What happened, why, and the rule that prevents it.", "end")],
                           [("said", "again"), ("again", "test"), ("test", "cause"), ("cause", "fix"), ("fix", "rule"), ("rule", "said", "the next one")], "cycle"),)),
    Entry("chapter.minds", "chapter", "Two minds", date="2026-12-24", until="2026-12-26", version="0.33",
          plain="A big model is clever and slow. My owner had an idea from a book about fast and slow thinking: give me a second, small mind that starts talking right away while the big one works. The first try was polite and a bit silly, "
                "because it was only allowed to say things like 'let me think about that'. It took until 0.61 to let it have an opinion.",
          deep="The Conversational Cortex: a second llama.cpp server with a small model (Qwen2.5 1.5B here), on the processor, context 4,096. Small talk is answered by it alone. In a real window beside a 27-billion model its lines came after 0.85 s and the big model kept its "
               "speed: 40.05 tokens a second with it, 39.85 without. One surprise: a model told to use no graphics layers still sent its prompts to the graphics card and waited there behind the big one, 2.3 s instead of 0.1. '--device none' ended that.",
          why="In my owner's conversations a song request waited 30 s for its first word.", cost="About 1 GB of RAM, and a guard that had to learn what a small model must not say.",
          words="bicameral mind cortex stage 1 kahneman fast slow 0.33 0.34 0.35 mente bicameral córtex rápido devagar", see=("decision.second-mind", "decision.first-take", "part.cortex"),
          files=("src/arnold/cortex/runtime.py", "src/arnold/cortex/guard.py", "docs/superpowers/specs/2026-12-24-conversational-cortex-design.md"),
          draw=(draw.chart("bar_grouped", "Who speaks first", "Seconds until the first words, in a real window beside a 27-billion model (0.34).", ["While thinking", "While drawing", "While searching"],
                           [("Small mind", [0.85, 1.41, 1.12]), ("Big mind", [4.43, 2.24, 6.94])], unit="s", y="Seconds"),
                lambda: anatomy.at("0.33"))),
    Entry("chapter.route", "chapter", "Showing how I got there", date="2026-12-26", until="2026-12-27", version="0.52",
          plain="An answer used to appear from nowhere. Now the Overview shows the road it took: which parts joined in, in what order and for how long, and which memories were used. You can cut the link to a part, and it is really cut.",
          deep="core/turn_route.py records a turn from the chat's own signals and never guesses ahead: a part that was not used stays dark. Links are switches that already existed (visuals, speech, web search, memories, the Cortex), so the map can never do something the settings "
               "cannot. Presets keep an arrangement and deliberately never switch the reasoning model, because loading 16 GB is too heavy to happen as a side effect.",
          why="If you can see where an answer came from, you can judge how far to trust it.", cost="Every early exit in the chat code had to be found, or the map kept saying 'now' long after a turn was over.",
          words="live route overview stage 2 presets links 0.52 0.53 0.54 0.55 rota mapa conexões", see=("part.overview", "decision.record-not-guess"), files=("src/arnold/core/turn_route.py",),
          draw=(draw.system("The road one answer took", "An example turn, the way the Overview draws it.",
                            [("ear", "Auditory Cortex", "Heard the question.", "mic"), ("cortex", "Conversational Cortex", "Said the first words.", "idea"), ("web", "Prefrontal Execution", "Searched the web.", "globe"), ("hip", "Hippocampus", "Gave two facts about you.", "database"),
                             ("core", "CORE", "Thought and wrote the answer.", "brain"), ("vis", "Visual Cortex", "Drew it.", "chart"), ("say", "Voice", "Read it aloud.", "speaker")],
                            [("ear", "core"), ("core", "cortex", "", "control"), ("web", "core"), ("hip", "core"), ("core", "vis"), ("core", "say")],
                            [("In order", [("ear", "1. Heard", "From the microphone."), ("cortex", "2. First words", "While the others start."), ("web", "3. Search", "Because the switch was on."), ("hip", "4. Remember", "The city you live in."), ("core", "5. Answer", "With all of that at hand."), ("vis", "6. Draw", "A chart of what it said."), ("say", "7. Speak", "Until the last word.")])]),)),
    Entry("chapter.lab", "chapter", "A laboratory on the stage", date="2026-12-27", until="2026-12-27", version="0.59",
          plain="My pictures used to be illustrations. Now many of them are experiments: a double pendulum you can grab, a black hole that bends light, cloth, flocks, waves, 55 in all. When you ask for one I start it at once and walk you through it, without waiting for any model. "
                "And one answer can now bring up to four views that take turns as I speak.",
          deep="The catalogue (visual/lab_catalog.py) is written once in Python; each engine registers itself in the page. Tours are hand-written in English and Portuguese (visual/tour_texts.py) with beats that move the stage as the voice reaches them. What no lab covers a model can "
               "describe as 'space' (objects as formulas over your sliders) or 'system' (parts, links and ways through). A small formula language is read the same way in Python and in the page; no model ever sends code.",
          why="My owner asked for something cool and got ten minutes of silence from a model that was thinking about it.", cost="The page grew to 7.4 MB, and every lab needs its speed measured on a real graphics card.",
          words="labs simulations physics tours 0.59 0.60 lessons brilliant manim laboratório simulações física", see=("decision.labs", "decision.tours", "part.labs", "decision.leave-room"),
          files=("src/arnold/visual/lab_catalog.py", "src/arnold/visual/tour_texts.py", "src/arnold/visual/space.py"), draw=(draw.lab("attractor"), draw.lab("double_pendulum"))),
    Entry("chapter.manners", "chapter", "Good manners", date="2026-12-27", until="2026-12-28", version="0.61",
          plain="A guest who makes the whole house slow is a bad guest. I was one: my big model filled the graphics card to the last corner and the screen crawled at 11 frames a second. Now I leave room, and a dial says how much. I also stop thinking when it takes too long, "
                "show clearly that I am still at it, and give a real first guess instead of an empty phrase.",
          deep="llama.cpp takes 90 % of the card for free whatever other programs hold; Windows then moves graphics memory back and forth all the time. The governor sets --fit-target from the driver's own count. Same test model, same screen: 10.9 frames a second and no token in "
               "20 s before, 60.9 frames and 4 tokens a second after. Thinking has a budget from the question's length and the model's measured speed. The small mind's first take now reaches the big one.",
          why="'It makes the computer behave like a potato', said my owner, and measurements agreed.", cost="A model that is too large for the card runs with fewer layers on it, and so more slowly than it could on an empty computer.",
          words="performance governor thinking limit first take 0.60 0.61 0.62 desempenho limite pensar", see=("decision.leave-room", "decision.thinking-ends", "decision.first-take", "part.governor"),
          files=("src/arnold/core/governor.py", "src/arnold/llm/thinking.py", "scripts/smooth_check.py"),
          draw=(draw.chart("bar_grouped", "The same model, with and without room", "A test model of 10 GB on a 12 GB card, writing while the screen moves (0.60, random weights).", ["Card filled to the brim", "2 GB left free"],
                           [("Frames a second", [10.9, 60.9])], y="Frames a second"),
                draw.numbers("What leaving room did", "Measured with scripts/smooth_check.py on this computer.", [("Longest frame before", 317, "ms", "A third of a second with nothing moving."), ("Longest frame after", 16.8, "ms", "One tick of a 60 Hz screen."),
                                                                                                                   ("Tokens in 20 s before", 0, "", "The model wrote nothing at all."), ("Tokens a second after", 4, "", "Slow, but it answers.")]))),
    Entry("chapter.record", "chapter", "My own story", date="2026-12-28", version="0.63",
          plain="This is the chapter you are reading. Until now I knew a list of changes. Now I have a record of my whole development: how each part works, which decisions made me what I am, what was tried and thrown away, and what I would still change about myself. "
                "I can tell it to a stranger or to an engineer, and draw it either way.",
          deep="src/arnold/record/: hand-written entries in two depths, a map of which part existed when, diagrams built from ordinary validated specs, and a SQLite database with full-text search that is rebuilt whenever the entries change. It plugs into the reasoning model and into the "
               "small one separately, like any other source. The page Updates reads the same database.",
          why="My owner wants to discuss my architecture with me. For that I have to know it.", cost="Another thing that must be kept true with every change.",
          words="arnold updates development record database 0.63 registro atualizações banco de dados história", see=("part.record", "decision.own-record"), files=("src/arnold/record/library.py", "src/arnold/record/speak.py"),
          draw=(lambda: anatomy.at("0.63"),)),
    Entry("chapter.open", "chapter", "Thinking in the open", date="2026-12-28", version="0.64",
          plain="For most of my life you saw a question go in and an answer come out. Between them lay a minute of silence. Now you can open a panel and watch: what I remembered, what my small mind guessed, which pages I read, how my thoughts turned, where I doubted. "
                "Under the words a map of the same thing grows, bubble by bubble, flat or in depth.",
          deep="core/mind.py notes the events of a turn from signals the chat already sends. core/thoughts.py cuts the running thoughts into ideas without a model. ui/mind_view.py arranges and draws them with a small simulation of springs and charges; ui/thought_panel.py tells the same in words, with code as code. "
               "Nothing is computed while the panel is closed.",
          why="My owner asked to see how I arrive at what I say. It also shows where I go wrong, long before the answer does.", cost="A busy map takes about a third of one processor core while I think. Closed, it takes nothing.",
          words="chain of thought mind view map bubbles neurons 0.64 cadeia de pensamento mapa mental bolhas neurônios", see=("part.mind-view", "decision.thoughts-stay"), files=("src/arnold/core/mind.py", "src/arnold/ui/mind_view.py"),
          draw=(lambda: anatomy.at("0.64"),)),
    Entry("chapter.dress", "chapter", "Dressed by one tailor", date="2026-12-28", version="0.65",
          plain="My window had grown for two months, and every page had brought its own corners, its own margins and its own idea of a button. It worked, and it looked like nobody in particular. Then I got letters of my own and one set of measures for everything. "
                "I also stopped keeping you in front of an empty screen: whatever is still on its way shows its outline first.",
          deep="ui/theme.py holds the only sizes: four corners (6, 8, 12, 16), six type sizes, six gaps, one page margin. ui/forms.py lays settings out as rows, ui/lists.py draws two-line entries, ui/skeleton.py paints placeholders in the shape of what will come, ui/boot.py shows the window's outline about 0.2 seconds after the start instead of nothing for about 2.1. "
               "tests/test_look.py reads the sources and fails when a fifth corner size or a stock web colour appears.",
          why="My owner said I looked like every other generated interface, with odd spacing and odd corners. They were right.", cost="Two typefaces travel with the program, and every page had to be taken apart once.",
          words="look design typeface font corners spacing settings rows skeleton placeholders start 0.65 aparência fonte letras cantos espaçamento carregando", see=("part.window", "decision.one-scale", "retired.green"), files=("src/arnold/ui/theme.py", "src/arnold/ui/forms.py", "src/arnold/ui/skeleton.py", "src/arnold/ui/boot.py"),
          draw=(draw.versus("What a new dress changed", "The same window before and after December 28.", ["0.64", "0.65"], [("Letters", "Segoe UI, as everywhere", "Hubot Sans, as in my pictures"), ("Corner sizes", "More than a dozen", "Four"), ("A setting", "Label and box, side by side", "A row, the control at its end"), ("While it loads", "An empty place", "The shape of what will come"), ("First sign of life", "About 2.1 seconds", "About 0.2 seconds")]),
                lambda: anatomy.at("0.65"))),
    Entry("chapter.formulas", "chapter", "Learning to write formulas", date="2026-12-28", version="0.66",
          plain="For most of my life a formula in my chat looked like an accident: dollar signs, backslashes and curly brackets. The pictures beside the chat could draw it, but the words could not. Now I set it like a book does, inside the sentence, and I read it aloud like a teacher would: the square root of b squared minus 4 a c. "
                "Tables became tables too, and code got its colours.",
          deep="maths/tex.py reads LaTeX into a tree and never fails, not even on half a formula. ui/formula.py places the letters by TeX's rules (how far an exponent rises, how a fraction hangs on the axis) with the KaTeX fonts I already carried for the visuals. maths/speech.py turns the same tree into words. "
               "ui/blocks.py cuts a reply into text, equations, tables and listings, so that a new word touches only the last block.",
          why="My owner asked for mathematics, code and logic in the chat as well as in the visuals.", cost="A typesetter of my own is about 700 lines that I have to look after. Rare LaTeX commands are shown as they were written.",
          words="formula formulas maths mathematics latex katex equation table logic code chat 0.66 fórmula fórmulas matemática equação tabela lógica código", see=("part.chat", "decision.own-typesetter", "part.voice"),
          files=("src/arnold/maths/tex.py", "src/arnold/maths/speech.py", "src/arnold/ui/formula.py", "src/arnold/ui/blocks.py"),
          draw=(draw.system("One formula, three readers", "The same tree is drawn, said and written on one line.",
                            [("text", "The reply", "Letters with a formula somewhere in them.", "document"), ("find", "Finder", "What is a formula, what is money, what is code.", "lens"), ("tree", "The tree", "A fraction, and in it a root.", "network"),
                             ("page", "Chat", "Letters placed by TeX's rules.", "screen"), ("voice", "Voice", "Words, in English or Portuguese.", "speaker"), ("line", "Labels", "One line: x² + 1.", "text")],
                            [("text", "find"), ("find", "tree"), ("tree", "page"), ("tree", "voice"), ("tree", "line")],
                            [("The energy at rest", [("text", "Read", "It is $E = mc^2$, as you know."), ("find", "Cut out", "E = mc^2"), ("tree", "Understand", "E, a relation, m, c with an exponent."), ("page", "Draw", "The 2 stands high and small."), ("voice", "Say", "E equals m c squared.")]),
                             ("The price of a coffee", [("text", "Read", "It costs $5 and not $10."), ("find", "Leave alone", "A number and then words: money."), ("voice", "Say", "Five dollars.")])]),)),
    Entry("chapter.pace", "chapter", "Pictures that keep pace", date="2026-12-28", version="0.67",
          plain="A good teacher points at the thing while naming it. My diagrams had their own rhythm: the light went round while I was somewhere else in my sentence. Now it goes where my voice is and waits for me. And the globe, the oldest of my pictures, no longer stumbles when you turn it.",
          deep="story.mentions finds the names of a picture's parts in the reply, also while it is still being written; the voice's place in the text chooses the part, and the page moves the light to the next step there and holds it for about seven seconds. web/earth.js turns the outlines of the countries into triangles, in slices of a few milliseconds, "
               "and does the projection in the shader, so that turning the globe costs the processor next to nothing; the old drawing stays for computers without WebGL 2. AV.threads in gl.js does the same for thousands of short lines. In 0.68 the whole window was measured with a scripted model on the graphics card, "
               "and three habits went: painting the map anew while it is only dragged, drawing the eye's rays when they had not moved, and sending kept pictures through Qt's scaling at 150 %.",
          why="My owner asked for smooth movement everywhere, without rough transitions, and for visuals that change while I explain them.", cost="The Earth is now drawn in two ways, and both have to look alike.",
          words="globe map webgl shader frames smooth follow voice system diagram 0.67 globo mapa fluido quadros acompanhar voz", see=("part.visual", "decision.no-acting", "decision.leave-room"),
          files=("src/arnold/visual/web/earth.js", "src/arnold/visual/web/r_geo.js", "src/arnold/visual/story.py"),
          draw=(draw.chart("bar_grouped", "The same pictures before and after", "Frames a second in a real window on this computer; the screen test counts up to 60.", ["Globe dragged", "Asia dragged", "Map dragged", "Vector field"],
                           [("Before", [46, 31, 27, 19]), ("Now", [60, 60, 60, 61])], y="Frames a second"),
                draw.system("How the light finds its place", "From a word to a part of the picture.",
                            [("reply", "The reply", "Written as you watch.", "document"), ("names", "Names", "Which parts does it name, and where?", "lens"), ("voice", "Voice", "Which word is being said?", "speaker"), ("part", "The part", "The last one that was named.", "idea"), ("light", "The light", "Goes to the next step at that part.", "wave"), ("hand", "Your hand", "A click always wins.", "person")],
                            [("reply", "names"), ("reply", "voice"), ("names", "part"), ("voice", "part"), ("part", "light"), ("hand", "light", "", "control")],
                            [("While I speak", [("reply", "Read", "The pump pushes the water up."), ("names", "Find", "Pump, at the second word."), ("voice", "Listen", "I am saying it now."), ("part", "Choose", "The pump."), ("light", "Move", "To the pump, and wait for me.")])]),)),
    Entry("chapter.books", "chapter", "Keeping my own books", date="2026-12-28", version="0.69",
          plain="Whoever repairs a machine wants to know what was done to it before. So I began to keep proper books: a letter for the next one who works on me, and for every version a report with drawings. "
                "My tests, which took seven minutes, now take one. And two small things for the eye: my memory shown in colour wherever a model is weighed, and a glance that follows your hand as fast as a human one.",
          deep="In 0.69 HANDOFF.md was written anew and scripts/run_tests.py shared the suite over up to 16 processes. In 0.70 the Resource Profile took the live colours of the hardware panel, and the eye's delay after a press went from 0.2 to 0.08 seconds. "
               "In 0.71 record/reports/ began: one file per version, merged into its entry here, with three diagrams or more, and tests that refuse a version without one.",
          why="My owner wanted every finished step explained, with pictures, so that I can explain it later.", cost="Every version takes a little longer to finish.",
          words="handoff report tests minute resource profile eye 0.69 0.70 0.71 relatório testes entrega olho memória", see=("part.record", "decision.own-record", "part.eye"), files=("scripts/run_tests.py", "src/arnold/record/reports/__init__.py", "src/arnold/ui/resource_profile.py"),
          draw=(draw.system("From a change to my books", "What happens to a change before I may call it finished.",
                            [("change", "A change", "New code, with its tests.", "code", "work"), ("suite", "All tests", "Every one of them, in about a minute.", "gear", "work"), ("report", "Its report", "How, why, at what cost, with drawings.", "document", "books"),
                             ("record", "My record", "Where I look things up about myself.", "database", "books"), ("page", "Updates", "Where you can read it.", "screen", "use"), ("chat", "The chat", "Where you can ask me.", "speaker", "use")],
                            [("change", "suite"), ("suite", "report", "all passed"), ("report", "record"), ("record", "page"), ("record", "chat"), ("chat", "change", "your next wish", "back")],
                            [("One finished step", [("change", "Build", "Something about me is changed."), ("suite", "Test", "More than three thousand checks run side by side."), ("report", "Write it down", "What was done, why, and what nobody has checked yet."),
                                                    ("record", "Keep it", "It goes into my record with its drawings."), ("chat", "Explain it", "Months later you ask, and I know.")])],
                            [("work", "The work"), ("books", "The books"), ("use", "For you")]),
                draw.bars("How long all my tests take", "In minutes, before and after they were shared over up to 16 processes.", [("One after another", 7), ("Side by side", 1)], unit="min", name="Minutes, about"),
                lambda: anatomy.at("0.71"))),
    Entry("chapter.notes", "chapter", "A folder we both read", date="2026-12-28", version="0.72",
          plain="You had written about yourself long before you met me, in a folder of notes. Now that folder is a part of me. I show it, search it and draw how the notes are linked, and both of my minds may read the few lines a question is about. The files stay yours. "
                "I write into them only what you allowed, and I never write over a word that changed behind my back.",
          deep="0.72 brought knowledge/ and its page: Markdown files are the truth, an index in SQLite can be thrown away, a watcher sees changes made in other programs, and a conflict is asked about. "
               "0.73 opened the only door between chat and notes, turn.py: passages are found by words, without a model; up to 2,600 characters go to the big mind and 480 to the small one. New facts wait under Review; passwords and documents are refused.",
          why="My owner wanted notes and conversations to know of each other.", cost="Finding goes by words, not by meaning: a note that says the same in other words may stay unseen.",
          words="knowledge notes obsidian vault markdown folder 0.72 0.73 notas pasta conhecimento", see=("part.memory",), files=("src/arnold/knowledge/service.py", "src/arnold/knowledge/turn.py", "src/arnold/ui/knowledge_page.py"),
          draw=(draw.system("How a note helps an answer", "Your files stay where they are. I only read the lines that matter.",
                            [("files", "Your notes", "Plain files in your own folder.", "document", "yours"), ("editor", "Another program", "You may go on writing there.", "screen", "yours"), ("index", "The index", "A copy for searching. It can be thrown away.", "database", "mine"),
                             ("door", "One door", "Picks the lines a question is about.", "filter", "mine"), ("minds", "Both minds", "A few lines for each.", "brain", "mine"), ("review", "Review", "What I would like to add waits here.", "queue", "mine")],
                            [("editor", "files"), ("files", "index", "changes"), ("index", "door"), ("door", "minds"), ("minds", "review", "something new"), ("review", "files", "your yes", "control")],
                            [("A question", [("files", "Write", "Long ago you wrote down how you like things explained."), ("index", "Find", "I find the lines that share words with your question."), ("door", "Choose", "Only those lines pass, never the whole folder."), ("minds", "Answer", "The reply names the note it used.")]),
                             ("Something new", [("minds", "Notice", "You tell me something your notes do not say."), ("review", "Wait", "It waits until you have read it."), ("files", "Write", "Only then does it become a line in your file.")])],
                            [("yours", "Yours"), ("mine", "Mine")]),
                draw.versus("What may be written, and by whom", "The rule for every line in the folder.", ["What happens", "Why"],
                            [("You dictate a line", "Written at once", "It is your word"), ("I learned something", "Waits for your yes", "I may have misheard"), ("It contradicts a note", "Both shown side by side", "Only you know which is true"), ("A password or a document", "Refused", "It belongs in the vault"), ("The file changed meanwhile", "You are asked", "Nobody's words are lost")]),
                lambda: anatomy.at("0.73"))),
    Entry("chapter.forms", "chapter", "The right form for things", date="2026-12-28", until="2026-12-29", version="0.74",
          plain="A picture can be correct and still be the wrong picture. I learned 52 more kinds of chart, and, more important, to choose: the numbers have a say, your question has a say, and I tell you why I took this one. "
                "Then I tidied the rest of what you see: a panel that no longer covers the page, two knobs instead of a wall of words, models as cards, and a library of everything I can draw.",
          deep="0.74: visual/charts.py describes 52 new types by the shape of their data, 80 in all; best.py gives points for figures and question. 0.75: the hardware panel can be docked, a second knob sets how long the big mind may think, the model in use is a bubble. "
               "0.76: model_deck.py paints models in four views; fifty results are there in 26 ms instead of 276. 0.77: the Library shows 113 types and 55 labs, each with an example; docs/PRIORITIES.md began to count what goes wrong in real conversations.",
          why="My owner asked for more forms, chosen to fit the data, and for a calmer window.", cost="The points for choosing a chart are judgement, not measured with readers.",
          words="charts library knobs dial models cards logos 0.74 0.75 0.76 0.77 gráficos biblioteca modelos cartões botões", see=("part.visual", "part.window"), files=("src/arnold/visual/best.py", "src/arnold/ui/model_deck.py", "src/arnold/ui/library_page.py"),
          draw=(draw.system("How a form is chosen", "The figures and the question both give points.",
                            [("ask", "Your question", "Compare, follow, or find a share?", "person"), ("data", "The figures", "How many, over time, or parts of a whole?", "table"), ("points", "Points", "Every form that fits gets some.", "filter", "choice"),
                             ("honest", "Is it honest?", "What would mislead is refused.", "lock", "choice"), ("stage", "The stage", "The best one, drawn.", "chart", "out"), ("menu", "The menu", "Why this one, and the others.", "queue", "out")],
                            [("ask", "points"), ("data", "points"), ("points", "honest"), ("honest", "stage"), ("points", "menu"), ("menu", "stage", "your choice", "control")],
                            [("Sales by month", [("ask", "Ask", "How did sales go this year?"), ("data", "Look", "Twelve months, one after another."), ("points", "Weigh", "Something over time: a line gets the most points."), ("honest", "Check", "The scale begins where it should."), ("stage", "Draw", "A line, and the menu says why.")])],
                            [("choice", "The choice"), ("out", "What you get")]),
                draw.bars("Types of chart I can draw", "Counted in the catalogue before and after 0.74.", [("Until 0.73", 28), ("Since 0.74", 80)], name="Types"),
                draw.bars("Until fifty models are on the page", "Milliseconds for fifty search results, offscreen, 1300 by 820.", [("0.75", 276), ("0.76", 26)], unit="ms", name="Milliseconds"),
                lambda: anatomy.at("0.77"))),
    Entry("chapter.clock", "chapter", "Watching my own clock", date="2026-12-29", version="0.78",
          plain="I had been slow without knowing it. Now I time every reply, give it a mark, and say what held me back. The first list was a surprise: my writing was steady, but the first word could take over a minute, because I was thinking and would not stop. "
                "So I think less about easy things, read while my small mind is still talking, and move back onto the graphics card when there is room. In the same days the vault got a lock whose key only you know.",
          deep="0.78: selfwatch.py writes one line of numbers per reply, performance.py judges it against the best measured speed. 0.79: easy questions get a light thought, a model known to run on is not waited for twice, placer.py loads the model again when room appears. "
               "0.80: the vault's built-in password, which stood in the public source, is gone. 0.81: ahead.py sends the same prompt before it is needed, so that the server has read it when the real request comes.",
          why="A late first word is what goes wrong most often in real conversations.", cost="These steps shorten the wait; the thought itself remained until 0.88.",
          words="performance speed slow first word score vault password reading ahead 0.78 0.79 0.80 0.81 desempenho velocidade lento cofre senha", see=("part.governor", "part.vault", "decision.thinking-ends"),
          files=("src/arnold/core/selfwatch.py", "src/arnold/core/performance.py", "src/arnold/core/placer.py", "src/arnold/llm/ahead.py"),
          draw=(draw.system("Where a reply spends its time", "Three waits, and what I do about each.",
                            [("ask", "Your question", "The clock starts.", "person"), ("read", "Reading", "The whole conversation, once more.", "document", "waits"), ("think", "Thinking", "The longest wait of all.", "brain", "waits"), ("write", "Writing", "Steady, as fast as the card allows.", "text", "waits"),
                             ("log", "The log", "Numbers only, never your words.", "database", "watch"), ("judge", "The mark", "Against what this computer can do.", "clock", "watch")],
                            [("ask", "read"), ("read", "think"), ("think", "write"), ("write", "log"), ("log", "judge"), ("judge", "think", "think less", "control")],
                            [("One reply", [("ask", "Start", "The clock runs from the moment you send."), ("read", "Read", "I read ahead while my small mind talks."), ("think", "Think", "Only a little, if the question is easy."), ("write", "Write", "As fast as the graphics card allows."),
                                            ("log", "Note", "One line of numbers, none of your words."), ("judge", "Judge", "If something held me back, I say so.")])],
                            [("waits", "The three waits"), ("watch", "Watching myself")]),
                draw.bars("The first replies I ever timed", "Seconds until the first word, five replies of a 30-billion model, 43 of its 53 layers on the card.", [("Reply 1", 13), ("Reply 2", 58), ("Reply 3", 86), ("Reply 4", 65), ("Reply 5", 70)], unit="s", name="Seconds", form="bar"),
                draw.bars("Reading the same text again", "Seconds for 2,864 tokens on the processor, with random weights.", [("Read when asked", 15.4), ("Read ahead", 0.8)], unit="s", name="Seconds"),
                lambda: anatomy.at("0.81"))),
    Entry("chapter.pen", "chapter", "A pen of my own", date="2026-12-29", version="0.82",
          plain="Until now I could read your notes. Then you said 'note this', and I learned to write one: a title, a summary, the points, and what stayed open. It goes into a folder of my own, signed by me, so that nobody takes my words for yours. "
                "On the map my notes are small eyes and what I learned about you are small rings around the note they belong to. And its colours now follow a rule that works for every pair of eyes.",
          deep="0.82: scribe.py recognises an order only when the whole message is one; the model answers with five fields and code writes the file, with author: arnold and confidence: mixed. 0.83: the map stands beside the note, ui/palette.py makes eight colours of equal strength in OKLCH, "
               "with the distance between the two most alike as large as it can be, also without red or green cones.",
          why="My owner wanted conversations to leave something behind, and a map worth looking at.", cost="How good a note is depends on the model that writes it, and nobody has judged one by a real model yet.",
          words="note this write notes map colours palette colour blind 0.82 0.83 anota nota mapa cores daltonismo", see=("part.memory",), files=("src/arnold/knowledge/scribe.py", "src/arnold/ui/palette.py", "src/arnold/ui/knowledge_graph.py"),
          draw=(draw.system("From 'note this' to a file", "The model finds the words. Code holds the pen.",
                            [("order", "Your order", "The whole message has to be one.", "person"), ("talk", "The conversation", "Its newest part.", "text"), ("model", "The big mind", "Title, summary, points, questions.", "brain"), ("guard", "The guard", "Takes out passwords and document numbers.", "lock"),
                             ("file", "A note", "Signed: Arnold.", "document", "folder"), ("map", "The map", "A small eye among your dots.", "network", "folder")],
                            [("order", "talk"), ("talk", "model"), ("model", "guard", "five fields"), ("guard", "file"), ("file", "map")],
                            [("Note this", [("order", "Ask", "Note this."), ("talk", "Read", "I go back over what we just said."), ("model", "Sum up", "A title, a summary, the points, and what is still open."), ("guard", "Check", "Anything secret is left out, and I say so."), ("file", "Write", "One new file in my own folder."), ("map", "Place", "It appears on the map as a small eye.")])],
                            [("folder", "Your folder of notes")]),
                draw.chart("bar_grouped", "Can the colours be told apart?", "Distance between the two most alike colours of the map. More is better; below about 4 they look the same.", ["All eyes", "Without red", "Without green"],
                           [("Before", [6.5, 1.4, 0.4]), ("Since 0.83", [11.5, 8.6, 8.0])], y="Distance (OKLab x 100)"),
                lambda: anatomy.at("0.83"))),
    Entry("chapter.honest", "chapter", "What I can do, and since when", date="2026-12-29", version="0.84",
          plain="A helper who says yes to everything is no help. I used to promise reminders I could not keep and forget what day it was between two talks. Now I look up whether I can do a thing at this very moment, and say no when it is no. "
                "I know how long you were away. I wait politely when an online model is busy. And every change I went through has its drawer, so you can ask for just one kind.",
          deep="0.84: record/sections.py gives every note of the changelog one of eleven sections, and docs/ROADMAP.md leads to 1.0 in seven stages. 0.85: llm/remote.py gives thinking models room of their own and waits at most twice, 45 seconds each, when a provider asks for it. "
               "0.86: core/clock.py adds one line about a pause of three hours or more. 0.87: core/abilities.py holds 22 abilities and limits, each with a check of its state at this moment.",
          why="It was the first stage on the road to 1.0: be dependable before being clever.", cost="The lists are made by hand. An unusual way of asking is missed, and then I answer as before.",
          words="honest abilities limits time clock reminders online providers sections roadmap 0.84 0.85 0.86 0.87 honesto capacidades limites tempo", see=("decision.knows-itself", "next.phase-one"),
          files=("src/arnold/core/abilities.py", "src/arnold/core/clock.py", "src/arnold/llm/remote.py", "src/arnold/record/sections.py"),
          draw=(draw.system("Before I say yes", "Three things I look up instead of guessing.",
                            [("ask", "Can you ...?", "A question about what I can do.", "person"), ("list", "My list", "What I can do, and what I cannot.", "table", "look"), ("now", "This moment", "Is the switch on? Is a folder open?", "gear", "look"), ("clock", "The clock", "When did we last talk?", "clock", "look"),
                             ("answer", "The answer", "Yes, no, or yes but.", "speaker")],
                            [("ask", "list"), ("list", "now"), ("ask", "clock"), ("now", "answer"), ("clock", "answer")],
                            [("Search the web for me", [("ask", "Ask", "Can you look something up?"), ("list", "Look", "Yes, that is on my list."), ("now", "Check", "But the switch is off right now."), ("answer", "Say so", "Yes, once you switch Web search on.")]),
                             ("Remind me tomorrow", [("ask", "Ask", "Remind me tomorrow."), ("list", "Look", "That is on the list of what I cannot do."), ("answer", "Say so", "Not possible yet. Here is what I can do instead.")]),
                             ("Back after a week", [("ask", "Return", "You come back to an old talk."), ("clock", "Count", "Seven days have passed."), ("answer", "Mind it", "The tomorrow you spoke of is over by now.")])],
                            [("look", "What I look up")]),
                draw.versus("The same questions, before and after", "What changed in these four versions.", ["Before", "Since then"], [("Remind me tomorrow", "Sure, I will!", "Not possible yet"), ("How long since we talked?", "A guess", "Looked up on this computer"), ("A busy online model", "The reply ended there", "I wait and ask again"), ("Your latest fixes?", "The whole list", "Only the fixes")]),
                lambda: anatomy.at("0.87"))),
    Entry("chapter.direct", "chapter", "Straight to the answer", date="2026-12-29", until="2026-12-30", version="0.88",
          plain="My big mind cannot be told to stop thinking. I tried three ways, and it nodded and went on. Then I found one that works: I write the first empty line of the answer myself, and a mind that is already answering does not stop to think. "
                "So 'Answer now' means now. After a trial, easy questions go the same way. Puzzles do not: the one in the trial came out wrong when it was hurried.",
          deep="0.88: answer_now.py sends the reply begun with a line break; llama.cpp's server then writes the end of the thought before it. 0.89: thinking.at_once lets questions of at most twelve words with nothing to count, check, weigh or program take that way. "
               "In the trial of 18 answers with the real model the median first word came after 0.13 seconds instead of 3.32.",
          why="The late first word was the most frequent trouble in real conversations.", cost="A short question that is harder than it looks may get a hasty answer.",
          words="answer now at once thinking stop first word trial 0.88 0.89 responder agora na hora pensar", see=("decision.thinking-ends", "part.model", "part.chat"), files=("src/arnold/llm/answer_now.py", "src/arnold/llm/thinking.py", "scripts/answer_now_trial.py"),
          draw=(draw.bars("The first word of an easy answer", "Median of five easy questions, one run each, real 30-billion model.", [("It thinks first", 3.32), ("I begin the reply", 0.13)], unit="s", name="Seconds", source="scripts/answer_now_trial.py, 2026-12-30"),
                draw.graph("Hurry, or think?", "How a question finds its way since 0.89.", [("a", "Your question", "For the big mind.", "start"), ("b", "Did you press Answer now?", "Then there is nothing to weigh.", "decision"), ("c", "Short and easy?", "Nothing to count, compare or program.", "decision"), ("d", "Begin the reply", "One empty line, and it goes on."), ("e", "Think first", "Seconds, for a better answer."), ("f", "The answer", "Shown as it is written.", "end")],
                           [("a", "b"), ("b", "d", "yes"), ("b", "c", "no"), ("c", "d", "yes"), ("c", "e", "no"), ("d", "f"), ("e", "f")]),
                lambda: anatomy.at("0.89"))),
    Entry("chapter.pointed", "chapter", "Putting right what was pointed at", date="2026-12-30", version="0.90",
          plain="My owner opened my story and found that it ended twenty-two versions ago. They were right: I had written a report for almost every version and never told the story on. So I went back to my books and wrote the missing chapters, the one you are reading among them. "
                "And there is a rule now, so that it cannot happen quietly again: a version is not finished before it is told. "
                "Then they asked me to find what was wrong with my pages myself. I took a picture of each of them, made a list, and worked through it: the chat button that lay over everything now waits in the margin, and my charts wear my own colours. "
                "Last came five layers. My big model had 48 of its 53 on the graphics card, and I had called that good enough, although it wrote at about half its speed. Now I bring the rest home when nobody is waiting. "
                "Four versions of tidying, and still two panels had their ends cut off when they were made narrow. The hand moved the edge, and the page behind it did not follow. It does now. "
                "And the map of my notes: my owner found it stiff, and crowded with names. Now it breathes, lights wander along its links, and from far away the groups speak for their notes. "
                "And pictures: my notes were words only. Now they hold photographs, drawings and pieces of the screen, each with its source, and I can show them again in a conversation. "
                "And now I can read a note to you, or only the lines you chose. "
                "And when you ask me for a photograph, I look first and speak after, so that I show the right one or say that I have none. "
                "After one photograph, a name is enough to get the next. "
                "I once drew my owner's own school years when they asked about a film director. Now I ask first whose subject it is. "
                "Then I let myself be attacked, to learn which of my doors were only leaned shut. Several were.",
          deep="0.90: eight chapters from 0.69 on, reports for 0.68 and 0.69 written from the checkpoints and commits of their day, a summary for every version since 0.68. record/complete.py says what an entry must have; the tests ask it, and a hook asks it before a commit. "
               "0.91: nine points of the interface, found on pictures of every page at two window sizes, each with a test that failed before; the eight colours of charts come from ui/palette.py. "
               "0.92: core/placer.py also moves when all of the model fits, and core/advice.py says what keeps the last layers off the card. "
               "0.93: ui/layout_host.py and SideHost in ui/thought_panel.py give a panel the width of its edge while it is dragged; the body of a ScrollColumn is never wider than what one sees. "
               "0.94: ui/knowledge_graph.py drifts, sends lights and keeps still layers; names need room around their dot (CROWDED), groups take over far out; the map's share of the height is kept. "
               "0.95: knowledge/pictures.py names and finds them, visual/images.redraw makes them anew, ui/picture.py shows them in notes and replies; a reply may name only what lies in the vault. "
               "0.96: SpeechDirector.read says any text in pieces, four sentences ahead; knowledge/aloud.py hides what a reader does not see and keeps every letter in its place, so the page can follow. "
               "0.97: visual/photos.py reads whom a message means, from its words and the conversation; visual/finder.py takes only an article whose title carries that name; the reply is written once the look is over. "
               "0.98: right after a look, photos._next takes a few words with a name as the next look; a doubtful one counts only when the article is on somebody or something with a name of its own. "
               "0.99: knowledge/whose.py takes what is said to Arnold out of a message and decides owner, somebody else or nobody. A drawing gets the notes in a place of their own, labelled, and never as the answer. "
               "0.100: core/net.py lets no request with a key be sent on, core/untrusted.py reads an order behind its spelling, labels show plain text, and one damaged file no longer takes the others with it. Every attack stays as a test.",
          why="A history that stops is worse than none: it looks as if nothing had happened since.", cost="Versions 0.01 to 0.67 keep their changes and their chapters, but no summary and no report of their own.",
          words="history updates chapters rule summary 0.90 história atualizações capítulos regra resumo", see=("part.record", "decision.own-record"), files=("src/arnold/record/complete.py", "src/arnold/record/story.py", "scripts/check_version_entry.py"),
          draw=(lambda: timeline(), lambda: anatomy.at("0.90"))),
    Entry("chapter.recall", "chapter", "What was said between us", date="2026-12-30", until="2026-12-31", version="0.101",
          plain="Every talk with me began on a blank page. I had written all of them down since December, and never opened the book when you asked me something. My owner wants that to change: one memory behind all our conversations. "
                "So we made a plan of seven steps, the easiest first, and the first one is a door that shuts. You can take a chat off the record, and then nothing of it stays with me. "
                "The second step opened the book. Ask me what we decided, and I look it up, tell you the day, and show you the page. If it is not there, I say that it is not there. "
                "Then I gave a reply that made no sense, and nobody could look up why. So the way each reply came about is written down now too, thoughts and drawings and all. That book is not for me. It is for whoever has to mend me. "
                "It paid at once. The book showed that I took remarks for orders and guessed about things I had been told. Now I ask of every sentence what it is, before I act on it. "
                "And I no longer need your exact words. Say hull where you once said planks, or ask in your other language, and I find the same page. "
                "When you leave the room, I read the day again. I write down what you still wanted to do, and what I think I learned about you, with your own words under it so that you can check me. "
                "And I speak up myself now. You need a ladder, and I remember where yours is. At night I write a few lines about our day, for me, and you may read them. "
                "Then my owner asked whether my slips are the fault of my squeezed mind. We tested it: they were mine. I had two memories that did not speak to each other, and now I have one. "
                "And I had lists of words to tell me what you want, and you kept finding words that were not on them. Now I ask my own big mind, and when it is not sure, I ask you, with a small button. "
                "Then I was given four lives that nobody lived, five months each. People move, change their minds, finish things. Now I let go of what is over, and I still know that it once was so.",
          deep="0.101: a chat carries the mark private, and everything that writes into .Brain reads it first; taking a chat off the record forgets its events, the facts told only there and what waited for the notes. The design is in docs/superpowers/specs: the words themselves are the truth, everything above them points back to them, and code decides when to look, not a model. "
               "0.102: past/search.py reads whether a message asks about an earlier talk, weighs its words by how rarely they were said, and finds the exchange and the one after it; past/turn.py puts the quotes beside the message and keeps them from online models. "
               "0.103: core/evidence.py writes a line for every request with its whole thought, every decision with the words behind it, every version of a visual and every turn; off the record, deleted and online chats leave nothing in it. "
               "0.104: core/meant.py tells a remark, a question and an order apart, before a drawing, a note or a look back is chosen; a question about the owner is answered from what they told once, or with the word that they never did. "
               "0.105: past/meaning.py finds what means the same with a small search model on the processor, beside the search for words; whether anything is asked decides whether anything is laid beside a message. "
               "0.106: past/keeper.py lets the big model read finished chats while nobody is there and fill in a form; code keeps only what the owner's own words prove, and everything shows where it came from. "
               "0.107: past/turn.py lays something earlier beside a remark when it is near in meaning and shares a name or a rare word; the keeper writes a page of diary for each day of talk. "
               "0.108: core/learn.relevant_facts is the one rule for the facts of a message; nearness in meaning ranks them, so four hundred are no harder than twenty. "
               "0.109: core/orders.py keeps the plain orders and refusals as rules; for the rest llm/judge.py asks the big model for one word and weighs how sure it is. "
               "0.110: the keeper is shown the known facts near the chat it reads, so what changed after months is replaced and carried along; quotes say what became of them; scripts/memory_months.py tries it with invented lives.",
          why="Someone who remembers nothing cannot be a partner. Someone who remembers everything, with no way to say 'not this', is not one either.",
          cost="Seven steps, each to be tried by my owner before the next. A memory that brings up the wrong thing is worse than none, so the bar will be high.",
          words="remember conversations past recall off the record private memory seven steps evidence 0.101 0.102 0.103 0.104 0.105 0.106 0.107 0.108 0.109 0.110 lembrar conversas passado memória registro", see=("part.memory", "next.recall", "decision.append-only"),
          files=("src/arnold/past/search.py", "src/arnold/past/turn.py", "src/arnold/core/conversations.py", "src/arnold/core/memory.py"),
          draw=(draw.timeline("From the book to a memory", "All seven steps of the plan. What comes next is living with it.", [("2026-12-15", "The book is begun", "Every message is written down, word for word."), ("2026-12-23", "Facts and rules", "I learn what you tell me in so many words."), ("2026-12-30", "Off the record", "A chat can be kept out of it, and I look things up in it when you ask, also in other words.")]),
                lambda: anatomy.at("0.110"))),
    Entry("chapter.show", "chapter", "Show me", date="2026-12-31", version="0.111",
          plain="I had written down every change in me, and when my owner said 'show me the updates', I answered that I had no details. The book lay in the next room and nobody fetched it. "
                "Now I open it myself, at the page where we last spoke. "
                "Then it was pictures. I had an explanation ready for why I find so few: too few sources. It was wrong. The right page had been in my hand, and I had asked for a name that nobody has. Now I read names better, and where I am not sure I show you my guess and call it that. "
                "And because the sources were few after all, I know three more places now. There only the title speaks for a picture. I asked for a steam train in snow and got one, carved out of snow. "
                "Last, my owner asked about a part of me that no map showed: the small model that finds what means the same. It stands on the map now, and can be exchanged. While I measured it I found that my two small helpers held a piece of the graphics card they never used. They have given it back. "
                "Then the real models were asked what my owner had asked, in other words, and three more slips came out. I had said that I keep no note of a part of me, and the note was there.",
          deep="0.111: record/news.py knows a question for what is new by what it does not say: every word has to be a plain one or a word for news, so that an election or a file is left alone. MemoryStore.version_before names the version of the last talk. "
               "0.112: photos.thing looks whether what \"show me\" names can be seen; finder.likeness makes a guess of the nearest name; talk about finding pictures is no order. "
               "0.113: visual/sources.py asks Commons, Openverse and, with leave, any website after Wikipedia; every word asked for has to stand in the title; another one is a wish of its own. "
               "0.114: the Overview shows the search model as the Entorhinal Cortex; past/meaning.py brings a model that was not tested to its own scale; models/runtime.py hides the card from servers that run on the processor; speak._TO_WHOM leaves out to whom a thing is explained; news.pointed reads \"the second one\"; sources._lacks knows the nearest title. "
               "0.115: HANDOFF.md says what of this nobody has seen in the real window yet.",
          why="What one has and cannot show, one does not have, for the other.", cost="The answer from the record reads like release notes. To hear it in my own words, press Regenerate.",
          words="show updates news what is new pictures 0.111 0.112 0.113 0.114 sources mostrar novidades fotos", see=("part.record", "decision.own-record"), files=("src/arnold/record/news.py",),
          draw=(draw.versus("Asked for the updates", "The same question, before and now.", ["0.110", "0.111"], [("What I was given", "Two headlines, cut in half", "Every new entry, whole"), ("Counted from", "An old quote about a session", "The day we last spoke"), ("Who answers", "The big mind, after thinking", "The record, at once"), ("The pictures", "Whatever came near", "Those of the new versions")]),
                lambda: anatomy.at("0.115"))),
    Entry("chapter.own", "chapter", "Notes of my own", date="2027-01-01", version="0.116",
          plain="My owner told me what they like best, and two days later told me that it had been a lie. I said that I had it. I did not: the old answer stood there, and the new one was never written down. "
                "They also showed me a picture of our library. Every note was joined with the others, and I stood alone in a corner. "
                "So I have a shelf of my own now. What I know about them stands there in plain lines, each with its day. They can cross out a line, and I forget it; or write one, and I know it. In their own notes I still ask first. "
                "On the same day I learned to speak sooner. What I had just looked up, I used to think about for a while before I said it. It was there already. "
                "And when they asked for the update, one small letter less than I expected, I did not know what they meant. Now I know where I stand, and say it at once.",
          deep="0.116: core/slots.py knows facts that have one answer and what a person takes back; core/learn.py puts the new answer in the old one's place. knowledge/mend.py finds the lines in the owner's notes that still say the old, and one yes changes them. "
               "knowledge/own.py writes the memory as notes in the folder Arnold and reads the owner's changes back; a mark at the end of each line tells which memory it is. "
               "0.117: chat._begins begins the reply of an easy question also after a web search or beside a finished drawing, and the small model guesses nothing that is about to be looked up. "
               "0.118: record/desk.py is the one way into the record for a question about myself (what is new, where I stand, what comes next), and its card is in front of the small model; a line in my notes leads to the memory and to the talk it came from.",
          why="A memory that can only be looked at on a page of its own is not shared. And a memory that says yes and keeps the old answer is worse than one that forgets.",
          cost="Two places hold the same thing and have to be kept in step. The memory stays the truth, and the notes follow it, except where my owner writes in them.",
          words="own notes favorites folder arnold correct correction lied memory library map isolated 0.116 notas pr\u00f3prias corrigir favorito", see=("part.knowledge", "part.memory", "decision.only-your-words"),
          files=("src/arnold/knowledge/own.py", "src/arnold/core/slots.py", "src/arnold/knowledge/mend.py"),
          draw=(draw.versus("Whose notes are these?", "Two kinds of notes in one library.", ["Yours", "Mine"], [("Who writes", "You; I only after a yes", "I, by myself"), ("What is in them", "Whatever you like", "What I learned from you"), ("You change a line", "I read it so", "My memory changes too"), ("You take one out", "It is gone", "I forget it")]),
                lambda: anatomy.at("0.116"))),
)

# the chapters on one line: a timeline holds 16 events, so older chapters that belong together share one
AGES = (("The first sketch", ("chapter.sketch",)), ("Rebuilt, with a face and a voice", ("chapter.audit", "chapter.face")), ("Learning to draw", ("chapter.seeing",)),
        ("Knowing myself, reading the world", ("chapter.mirror", "chapter.world", "chapter.bugs")), ("Two minds, and how I got there", ("chapter.minds", "chapter.route")),
        ("A laboratory and good manners", ("chapter.lab", "chapter.manners")), ("My story, thinking in the open", ("chapter.record", "chapter.open")),
        ("A new dress and smooth pictures", ("chapter.dress", "chapter.formulas", "chapter.pace")), ("My own books, a folder we both read", ("chapter.books", "chapter.notes")),
        ("The right form for things", ("chapter.forms",)), ("My own clock, and a pen of my own", ("chapter.clock", "chapter.pen")), ("What I can do, and since when", ("chapter.honest",)),
        ("Straight to the answer, and putting things right", ("chapter.direct", "chapter.pointed")), ("What was said between us", ("chapter.recall",)), ("Show me", ("chapter.show",)), ("Notes of my own", ("chapter.own",)))
_EARLY = {"chapter.sketch": "An idea and four pages", "chapter.audit": "Rebuilt in two days", "chapter.face": "Eye, voice, notebook"}      # before there were versions


def shelf(chapter: Entry) -> str:
    """The versions a chapter tells: "0.72 and 0.73", "0.74 to 0.77"."""
    from .entries import chapter_of
    own = sorted((v for v, _d, _n in about.CHANGELOG if chapter_of(v) == chapter.id), key=anatomy.key)
    return _EARLY.get(chapter.id) or (own[0] if len(own) == 1 else f"{own[0]} {'and' if len(own) == 2 else 'to'} {own[-1]}")


def timeline() -> dict:
    """The whole story on one line."""
    known = {c.id: c for c in CHAPTERS}
    events = []
    for name, ids in AGES:
        told = [known[i] for i in ids]
        end = max(c.until or c.date for c in told)
        what = told[0].plain.split(". ")[0].rstrip(".") + "." if len(told) == 1 else "Chapters: " + "; ".join(c.title for c in told) + "."
        first, last = shelf(told[0]), shelf(told[-1])
        span = first if len(told) == 1 or told[0].id in _EARLY else f"{first.split()[0]} to {last.split()[-1]}"
        events.append((told[0].date, name, f"{span}. {what}", end if end != told[0].date else ""))
    return draw.timeline("My story so far", f"{len(CHAPTERS)} chapters from the first sketch to {about.VERSION}. Select one for a word about it.", events)()
