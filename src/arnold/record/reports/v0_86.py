"""0.86: a sense of time."""
from .. import draw
from . import Report

REPORT = Report(
    version="0.86",
    short="I have a sense of time. When you come back after hours or days, I know how long it was, and that “tomorrow” said back then is over by now. Ask when we last talked and I look it up. What I remember about you carries the day it was told, where that matters.",
    deep="Three things together make my sense of time, and none of them needs me to be awake in between: every message and every remembered fact has always been stored with its moment, I only never looked.\n"
         "First, the pause. When you come back to a conversation after three hours or more, the model gets one line beside your message: how long it was, on which day you last wrote, and that \u201ctoday\u201d or \u201ctomorrow\u201d from back then count from that day. It gets the line once, and it is told to speak of it only if it matters.\n"
         "Second, the question. \u201cWhen did we last talk?\u201d is answered from the records: the message before this one, and the end of the conversation before this one. My small mind is not asked, because it would guess.\n"
         "Third, the facts. A remembered fact that says \u201ctomorrow\u201d or \u201cnext month\u201d is handed over with the day it was told, and one older than sixty days with its month. The fact itself stays as you said it, on the Memory page and on the map.",
    before="I knew the date of today and, when asked, the time. My greeting knew how long I had been closed. But in the middle of a conversation nine days could pass between two lines and I took them for one evening, and an exam that was \u201ctomorrow\u201d stayed tomorrow for ever.",
    why="It was the third step of my first roadmap and is part of finishing the first phase: small to build, and noticed the first time somebody comes back after a weekend.",
    cost="One more line in some prompts. I still do not live through the time between our talks; I read it off the clock. A small model may mention the pause when nobody cares. Words such as \u201clately\u201d are not recognised.",
    checked="Tests with a fixed clock: ways to ask and look-alikes in two languages, pauses, broken dates, the prompt of a real chat session with a stand-in model. No real model has spoken about a pause yet.",
    files=("src/arnold/core/clock.py", "src/arnold/core/learn.py", "src/arnold/chat.py"),
    see=("next.time", "part.memory", "part.chat"),
    words="time sense pause how long since last talk yesterday tomorrow age of facts tempo há quanto tempo pausa ontem amanhã",
    draw=(
        draw.system("Where the time comes from", "Nothing ticks while I am closed; the moments are already written down.",
                    [("msgs", "Your messages", "Each with its moment.", "document", "kept"), ("mem", "What I remember", "Each with the day you told me.", "database", "kept"), ("now", "The clock", "Of this computer.", "clock", "kept"),
                     ("gap", "The pause", "Now minus your last message.", "queue", "worked"), ("age", "The age of a fact", "Does it say tomorrow? Is it old?", "filter", "worked"), ("mind", "The big mind", "Gets one line about it.", "brain", "said")],
                    [("msgs", "gap"), ("now", "gap"), ("mem", "age"), ("now", "age"), ("gap", "mind"), ("age", "mind")],
                    [("Back after nine days", [("msgs", "The last line", "You wrote: my exam is tomorrow."), ("now", "Today", "Nine days have passed on the clock."), ("gap", "Work it out", "So tomorrow was a week ago."), ("mind", "Say hello", "How did the exam go?")]),
                     ("An old fact", [("mem", "Remembered", "You told me in September where you live."), ("age", "Is it old?", "Three months: it gets its month."), ("mind", "Careful", "I may ask whether that is still so.")])],
                    [("kept", "Already stored"), ("worked", "Worked out"), ("said", "Used")]),
        draw.versus("Knowing the date, and a sense of time", "What I could say before, and what I can say now.", ["Before", "Now"], [("What day is it?", "I know", "I know"), ("How long since we spoke?", "Only in my greeting", "To the minute, from the records"), ("Your exam was \u201ctomorrow\u201d", "Still tomorrow", "Over since a week"), ("Where you live, told long ago", "As if told today", "Told in September"), ("What happened in between?", "Nothing I know of", "Nothing: I was not running")]),
        draw.graph("When a pause is mentioned", "Most messages never see any of this.", [("a", "Your message", "Any message.", "start"), ("b", "Do you ask how long?", "When did we last talk?", "decision"), ("c", "Three hours or more?", "Since your last line here.", "decision"), ("d", "The records", "Both pauses, with day and time."), ("e", "One line, once", "And only if it matters."), ("f", "Nothing", "The usual turn.", "end"), ("g", "Answer", "By the big mind.", "end")],
                   [("a", "b"), ("b", "d", "yes"), ("b", "c", "no"), ("c", "e", "yes"), ("c", "f", "no"), ("d", "g"), ("e", "g")]),
    ),
)
