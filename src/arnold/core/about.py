"""What Arnold knows about itself: its version, the stage of its development, its milestones, what it can
and cannot do yet, and how it is built.

This file is the single source of truth. It ships with the code, so the knowledge follows every chat
window, every conversation and every model (local or API): the chat adds ``brief()`` to every system
prompt and ``details()`` when the user asks about Arnold itself, and the visual engine draws the
versions, milestones, abilities and architecture from the same data (``visual_spec``).

Rule for whoever changes Arnold (people and coding agents alike): every change that ships bumps
``VERSION`` and adds a ``CHANGELOG`` entry at the top (``tests/test_about.py`` checks that they agree),
and moves milestones, abilities and limits when they change.
"""
from __future__ import annotations

import math
import re
from collections import Counter
from typing import Optional, Sequence

VERSION = "0.118"
STAGE = "pre-alpha"
RELEASED = "2027-01-01"

TIMELINE_MAX = 16          # visual.schema.json: a timeline has at most 16 events

# newest first; the first entry is always the current VERSION
CHANGELOG = [
    ("0.118", "2027-01-01", [
        "Asked for the newest update, where it stands or what comes next, Arnold answers at once from Arnold Updates, without a model. That holds with a slip of the fingers and in Portuguese too. Before, \"show me the update\" went to the models, and the first word came after 24 seconds",
        "Asked for what is new when nothing is new since the last talk, Arnold tells the version it is running, not an older one",
        "The small model knows where Arnold stands: the version, the last four, the way so far and the next steps, in under a thousand letters. It keeps them to itself when the talk is about something else",
        "Asked why it did not say something sooner, the big model is told how its last replies really came about, and is asked to invent no other reason",
        "The map of the notes stays lit for the open note: its links and the names of its neighbours remain after the pointer has left. A click on the empty ground lets them go, another brings them back",
        "The open note can be told from every other dot: larger, with a white ring, a breathing one around it, four marks and its name on a blue ground",
        "In Arnold's own notes the day behind a line is a link. It opens that memory, which now shows the words it came from, with a button to the place in the chat",
        "The logs are the last tab of Arnold Updates, no longer a page of their own",
        "A small arrow at the foot of the rail hides the names under the icons, and shows them again",
        "Calmer text: only the name of a page is pure white. Everything else is gray in four steps, in the window and on the visuals",
        "A version is finished only when its next steps were looked at again too: the check before a commit asks for it",
    ]),
    ("0.117", "2027-01-01", [
        "After a web search, an easy question is answered without thinking first: in a trial with the real model the first word came after 1.4 to 3.6 seconds instead of 7 to 21",
        "The same when you ask to be shown something: once the drawing stands there, the words follow at once. In the trial that was 11 to 26 seconds sooner; the drawing itself takes as long as before",
        "Before a web search the small model no longer guesses. It only says that it looks it up, so the reply no longer begins with taking a wrong guess back",
        "Fixed: a reply that quoted a fact from a web page was taken for the model reading out its instructions, thrown away and begun again with a long thought",
        "scripts/begun_trial.py asks the chat's own prompts both ways, with invented web pages: one against common knowledge, one without the answer, one that gives orders",
    ]),
    ("0.116", "2027-01-01", [
        "What you correct is corrected: \"I lied, my favorite drink is tea\" takes the place of the old answer in the memory, also with a slip of the fingers, in another order of words or in Portuguese. Before, the reply said \"got it\" and both answers stayed",
        "When your own notes still say the old, Arnold asks once, and a yes changes those lines in all of them",
        "Arnold keeps notes of its own, in the folder Arnold of your notes: favorites, tastes, people, work, how things should be done, what is still open. Each line has its day",
        "Change a line there and Arnold knows it so; take one out and it is forgotten; add one and it is learned",
        "On the map Arnold is joined with your index note and with the notes its lines are about. Before, it stood alone",
        "Fewer questions: a new fact that belongs to no note of yours goes into Arnold's own, and is offered to you as a new note only when it came up again and again",
        "A switch on the Overview turns Arnold's own notes off",
        "Fixed: a question or a remark about \"the second one\" could be kept as something you like",
        "Fixed: \"can you keep notes of your own?\" was taken for an order to write a note",
        "What is forgotten also leaves the earlier versions of Arnold's notes; passwords written into them are not learned; your own text in them stays",
    ]),
    ("0.115", "2026-12-31", [
        "HANDOFF.md brought up to date: the memory in seven steps, the four versions after a real conversation, five checks for the next one, and the faults that were seen and not mended. Arnold itself did not change",
    ]),
    ("0.114", "2026-12-31", [
        "The search model has a part of its own in the Overview, the Entorhinal Cortex, with a line to the Hippocampus: how much it has read, on and off, restart, and the download when it is missing",
        "Any search model of the library can be chosen there. One that was not tested is marked so, and is measured with twelve known pairs before it is used (past/meaning.py)",
        "The search model can run on the graphics card. The processor stays the rule: the card takes about 0.5 GB from the big model",
        "The small mind and the search model no longer hold graphics memory while they run on the processor: 172 MB each (models/runtime.py)",
        "After a list of what is new, \"tell me more about the second one\" is answered at once from the record (record/news.py)",
        "When no title has every word asked for, the nearest picture is shown as a guess, and the reply says which words its title lacks",
        "Fixed: a question about one of my parts is known as one, also with \"explain it to someone who is not a developer\" behind it. The record was not asked, and I said I had no note of it",
        "Fixed: \"where does the decision model fit in?\" no longer counts as a picture that is missing",
        "Fixed: \"a picture of X, with a summary of what they did\" looks for X, and the summary comes with it",
        "Fixed: another search model is loaded at once; the setting did nothing while one was running",
        "Fixed: a small search model in the library can no longer be taken for the small mind",
        "scripts/meaning_trial.py measures any search model, on the scale that Arnold brings it to",
    ]),
    ("0.113", "2026-12-31", [
        "Pictures come from more places: when Wikipedia has none or does not answer, Wikimedia Commons and Openverse are asked. Author and licence stand under the picture (visual/sources.py)",
        "Settings, Voice & appearance, \"Where pictures come from\": the free collections, Wikipedia and Commons only, or any website",
        "\"Show me another one\" after a picture brings a different picture of the same thing, also by a click under the reply",
        "A picture that only its title speaks for is called a guess, and the reply names the place and the title",
        "A page cannot send the look for a picture into the home network, a file has to be a photograph, and a stranger's title cannot give orders (tests/test_attacks.py)",
        "Fixed: \"that is not the right picture\" is understood as a wrong one",
    ]),
    ("0.112", "2026-12-31", [
        "\"Can you show me Mary Shelley?\" brings a photograph without the word picture: somebody or something a camera can see is shown, everything else is drawn as before (visual/photos.py)",
        "A misspelled name gets the picture that comes nearest, called a guess, with the other names under the reply to click (visual/finder.py)",
        "Fixed: \"a picture of him\" looked for the name with the word before it (\"That's ...\") and refused the right article",
        "Fixed: a remark about Arnold's trouble with pictures was taken for an order to find one. It is answered now, with what the last look really did",
        "A name that one of your notes has is not sent to Wikipedia by \"show me\"",
    ]),
    ("0.111", "2026-12-31", [
        "\"Show me the updates\", \"what's new since we last spoke?\" and fifty other ways to say it are answered at once from Arnold's own record, in its words and with its pictures. No model is asked (record/news.py)",
        "It counts from the last talk: the brain knows which version you spoke with and when. \"Since last week\" and \"since 0.105\" work too",
        "One line for each new version, the weightiest in full. The others stand under the reply: a click, or \"explain version 0.109\", tells one. \"In detail\" tells all of it",
        "Regenerate lets the big model tell the same in its own words, and what you ask next is answered with the whole entry in front of it",
        "Questions about a part by its name are about Arnold: \"where does Laya fit?\", \"what is the decision model?\"",
        "Fixed: it said that it does not recall old conversations and cannot bring up the past by itself. Both are wrong since 0.102 and 0.107",
        "Fixed: the \"You\" in a diagram of itself is you, no longer Arnold",
    ]),
    ("0.110", "2026-12-31", [
        "What changed is replaced, also after months: while it reads a finished chat, Arnold now sees the known facts that belong to it, not only the forty newest (past/keeper.py)",
        "A fact that replaces another carries it along (\"Before: ...\"), so nothing is lost that only the old one had said. Delete the old one and its words go from there too",
        "An old quote says what became of it: \"That changed. What holds now: ...\", or that the plan is done (past/turn.py)",
        "Asked in one language about something told in the other, the days of the week and the language of the answer are right more often",
        "Reading a finished chat takes 8.5 seconds instead of 22",
        "Fixed: a reply could begin with a thought said aloud, say your question back, or have a thought hanging at its end (llm/answer_now.py)",
        "Fixed: a reply that was refused, and whose thinking did not end, was asked again in a circle, for minutes. Now the third time is the last",
        "Fixed: a remark could start a web search because of one word in it",
        "Fixed: asked about yourself, facts about neighbours and uncles crowded out your own (\"what do I do for a living?\" brought where they live)",
        "Fixed: the small model answered questions of fact alone, and wrongly, though the big one was as fast. It leaves them to the big one when that is on the graphics card",
        "scripts/memory_months.py tries it: four invented lives of five months, in two languages. At first sight 43 of 50, 46 of 53, 42 of 49 and 43 of 50 questions went well",
    ]),
    ("0.109", "2026-12-31", [
        "Where no rule is sure whether you want a note, a drawing or just talk, the big model says one word first (core/orders.py, llm/judge.py). It takes a fifth of a second; only a local model on the graphics card is asked",
        "If that is not sure either, Arnold answers normally and puts a button under the reply: \"Note this\" or \"Draw it\". Nothing happens without your click",
        "Refusals are heard: \"don't draw anything\", \"no need to write this down\", \"never mind\", also in Portuguese",
        "What you want noted is cut out of the order: from \"scribble this down: blue wire goes left\" only the wire goes into your notes",
        "Fixed: \"faz um desenho\" (make a drawing) was taken for a remark, because \"faz um ano\" is one",
        "Fixed: the small model said aloud that it cannot draw, just before the drawing appeared",
        "Fixed: a colour alone decided in which note something was written (\"the blue wire\" went to the blue paint)",
        "scripts/orders_trial.py measures it: 68 of 70 sentences it had never seen were understood, 37 by the rules of 0.108",
    ]),
    ("0.108", "2026-12-31", [
        "One rule decides which learned facts a message is given; there were two, and the older one took any word in common: \"a good name for a parrot\" brought your boat (core/learn.py, relevant_facts)",
        "The more Arnold knew, the less it found: a question about you got all facts, but only up to 1,800 letters. Now the nearest in meaning come first, however many there are. With 400 facts the right one is there for 35 of 36 questions",
        "What belongs to a neighbour, a colleague or a cousin no longer counts as yours (\"works as a welder\")",
        "A question about the world (\"what is oak used for?\") gets nothing from your life, unless it has a name you gave",
        "Fixed: \"what do you know about me?\" could put everything into the prompt, more than fits. Now at most 3,000 letters, yours first",
        "Compared: the small and the finer file of the same model were right equally often on the same recorded prompts (103 of 114). The slips came from Arnold's own code",
        "scripts/memory_scale.py measures it with up to 400 facts, without the big model, in about a minute",
    ]),
    ("0.107", "2026-12-31", [
        "Arnold brings up something you told it, without being asked, when it belongs to what you say: \"I need a ladder\", and it says that yours is at the neighbour's (past/turn.py)",
        "It needs two signs: near in meaning, and a name or a rare word in both. Once in a chat, at most two quotes. The reply shows \"Related\" with the chat; \"Not relevant\" stops it for good. Switch on the Memory page",
        "A diary: a few lines about each day of talk, written while you are away, on the Memory page (\"Diary\"). Forget this day erases a page; deleting a chat takes its page along",
        "\"How was your week?\", \"o que diz o seu di\u00e1rio?\" are answered from it, and \"what do you think of ...?\" remembers what Arnold held before. It never proves a fact about you",
        "Online models get neither, whatever the switches say",
        "Fixed: a statement with a name in it was treated like a question about it; a question about the world (\"what is oak used for?\") got your boat as the answer",
        "Faster: a plain remark (\"The bus was late again.\") is answered after 0.2 s instead of 6, without a guess of the small model and a long thought about it (core/meant.py, just_says)",
        "Fixed: a mood of the moment (\"is anxious about the new school\") is no lasting fact",
        "scripts/memory_trial.py --by-itself tests it with the real models. The trials now work outside the project folder: a sync had put an old file back beside a newer database",
    ]),
    ("0.106", "2026-12-30", [
        "While nobody is there, Arnold goes over the finished chats with the big model: what each was about, what was decided, what stayed open, and what you said about yourself (past/keeper.py). It begins after five quiet minutes and stops at the first key",
        "\"What did I still want to do?\", \"o que ficou em aberto?\": it names what you left open, with the day. A later chat that settles it closes it. The greeting may ask about one such thing, once",
        "\"What did we talk about last week?\" is answered from the cards of those chats, with their decisions, beside a few of the words",
        "What it concludes about you is on the Memory page at once, with your own words when you point at it; Forget takes it back, and what it had replaced holds again. Private matters wait for your yes, secrets are never kept",
        "Code checks every conclusion: your own words must stand behind it, not a question, not Arnold's reply, not a pasted text, and no name or figure that was not said. What you said outright is never replaced by a conclusion",
        "A fact that came up in three chats over two weeks is offered to your notes, as a suggestion",
        "Fixed: a text you gave to translate or correct could count as something you said about yourself (\"I live in Rome\")",
        "Fixed: \"good news: I spoke to ...\" was taken for a question about the news and wanted the web",
        "Deleting a chat takes its card, its open things and its conclusions with it. Online models are given none of it. Switch: Settings, \"Go over finished chats while I am away\"",
        "scripts/memory_trial.py --keeper tests all of it with the real models and an invented person: 26 of 26 at the end",
    ]),
    ("0.105", "2026-12-30", [
        "Arnold finds what you told it when you ask in other words or in the other language: \"which wood is the hull?\" finds the larch for the planks, \"meus gatos\" finds your two cats (past/meaning.py)",
        "A small search model does that, on the processor of this computer. The Memory page has a button that fetches it (309 MB, Apache 2.0). Without it the same words are found, as before",
        "Your notes are found by meaning too, and stand beside the message with their name",
        "A message that asks nothing gets nothing laid beside it, and a question about the world needs a much nearer find than one about you. Of 40 messages that need no memory one is disturbed; it was ten",
        "Fixed: 0.104 asked for its fast replies with a number the model's server refuses, so everything after the first message was thought about. The first word comes after about 0.8 s again. A refused field costs only that field now",
        "Fixed: \"remind me how inflation works\" was taken for a question about you",
        "Fixed: a Portuguese question about something told in English could get a word translated wrongly. A word it is not sure of stays as you said it",
        "The stand-in server of the tests refuses what the real one refuses; the tests had not noticed the wrong number",
        "scripts/meaning_trial.py measures the search model alone. scripts/memory_trial.py --again asks 31 questions the code was never tuned on: 30 were right",
    ]),
    ("0.104", "2026-12-30", [
        "A message is taken apart before a rule acts on it: what is told, what is asked, what is ordered (core/meant.py). \"I like to draw\" draws nothing any more, and an order behind a remark is seen",
        "A note is ordered in a sentence of its own: \"The paint is blue. Please write that down\" makes a note with the paint in it. New wordings: \"keep a note of that\", \"note to self: ...\", \"cria uma nota dizendo que ...\"",
        "Asked about yourself, Arnold looks up what you told it in earlier chats, also when you do not mention them: \"what's my boat called?\". A name you gave somebody is enough. If you never told it, it says so and does not guess",
        "More ways to tell a fact are learned: \"don't forget that ...\", \"my hobbies are ...\", \"my cat is called ...\", and their Portuguese forms",
        "Fixed: one empty reply switched the fast way of answering off until the next start, and every message after it was thought about for seconds. Now it is tried once more, then thought about for that turn only",
        "Fixed: a reply that is the model's own thinking, or Arnold's instructions read out, is not shown any more but asked for again",
        "Fixed: a file held by another program for a moment made saving the settings fail; it is tried again for a second",
        "A remark gets its reply at once, without a guess of the small model before it",
        "scripts/memory_trial.py asks the real models 57 messages about an invented person, in different words and two languages, across a restart: 29 were right before, 47 after",
    ]),
    ("0.103", "2026-12-30", [
        "How each local reply came about is kept on this computer, for finding faults: what the models were sent and what came back, one file per conversation (core/evidence.py). No page shows it, no model is given it, nothing sends it",
        "The whole chain of thought is in it, also a thought that was cut short and thrown away because its time was up",
        "Every version of every visual is in it, whole, with the message it belongs to; also one that is made later in the background",
        "It says which rule took a message, and for a visual the very words that chose it. Beside that stand the steps of the turn with their times, the settings of that moment and the log lines",
        "It keeps the rules of the chat: nothing of a chat off the record or of an online model, and deleting a chat deletes it too. Once the password vault was open to a conversation only times are kept of it; keys are masked",
        "This changes the decision of 0.64 that thoughts are never written to the disk, at the owner's wish. Switch: evidence.keep in config.json",
        "scripts/read_evidence.py prints the last turns at the command line, one conversation, or one visual",
        "Writing a request with 40,000 letters takes about 7 ms, after the model has finished; over 300 MB the oldest files go",
    ]),
    ("0.102", "2026-12-30", [
        "Arnold looks up earlier conversations when you ask: \"what did we decide about ...?\", \"what did we talk about last week?\", \"o que a gente combinou sobre ...?\". It says which day it was, or that it finds nothing (past/)",
        "A line under the reply names the chats it was told from; a click opens one at that message. A chat that was deleted or taken off the record since shows no title",
        "Days in words are understood in English and Portuguese: last night, on Monday, two weeks ago, in November, no dia 24. When nothing stands under the day you named but does under another, it says so",
        "What was said in the chat you are in is not looked up again, and general knowledge (\"do you remember how photosynthesis works?\") is answered as before",
        "Such a question starts no web search and gets no first guess from the small model. A drawing of something you decided is made after the answer",
        "Online models are given none of it: no quote, no later reply made from one, and no drawing of it. Two new switches on the Memory page: look up earlier conversations (on), give it to API models too (off)",
        "Passwords, orders to a model and code are left out of the quotes, and what Arnold said then is marked as its own words, not as fact",
        "The performance log keeps how long looking back took and how much the model had to read of it",
        "New tests/test_past.py with 60 invented conversations: all 40 questions in the same words find their place, 20 about things never said find nothing, 40 ordinary messages start nothing. In other words than the talk itself it finds none of 20 yet",
    ]),
    ("0.101", "2026-12-30", [
        "A chat off the record: History, \"New chat off the record\". Nothing said there is remembered, learned or summed up; the chat stays in History, marked, until you delete it",
        "\"Take this chat off the record\u2026\" does it in the middle of a chat: what Arnold remembered from it is forgotten, with every fact told only there. It cannot be undone",
        "The greeting does not name such a chat, the log does not quote it, and its browser tasks are not remembered either",
        "Fixed: a suggestion for the notes went on waiting after the chat it came from was deleted",
        "Fixed: the + button took a new chat out of the project you were in",
        "What a model is told in a turn is put together in a file of its own now (turn_prompt.py). It is the first piece out of chat.py, before recall goes in",
        "New tests/test_off_record.py: 15 checks with stand-in models",
    ]),
    ("0.100", "2026-12-30", [
        "A photograph arrives whole, or you are told why not. A file that was cut off or damaged on the disk is fetched again instead of shown broken",
        "A look for a photograph ends after 45 seconds and says so; a passing fault of the network is tried once more; what was just found is not fetched twice",
        "Fixed: some wishes such as \"please plot a timeline\" broke the choice of a visual and with it the turn. A fault in that choice now costs the visual, never the reply",
        "More ways to ask for a photograph are understood: \"send me\", \"mande-me\", and a slip in the word photo, picture or show itself. A visual counts as ordered only when it is named, not because a word of the day was in the message",
        "Fixed: a server could send Arnold's request on to another address, and the API key and the conversation went along. Such an answer is an error now (core/net.py)",
        "Fixed: names and texts from outside were shown by labels that open files named in them, also on the network. All of them show plain text now",
        "A page that gives orders to the model is recognised in other letters, spellings, languages and codes (core/untrusted.py). It is one layer: about half of the wordings it had never met still pass it, and the fence around the text and the lack of any power to act stay the real protection",
        "Fixed: a text you paste, quote or ask to have translated could teach Arnold a standing rule or a fact about you",
        "Fixed: one damaged file of a conversation, project, task or the model list could empty the list or stop the start. Only the damaged entry is left out now",
        "A web address that turns to a private one between the check and the call is refused at the connection. The search service you run yourself stays reachable",
        "Fixed: on a busy computer the review of your notes could jump to its top while you worked through it",
        "New scripts/find_duplicates.py compares all functions as vectors of their structure: 4,856 functions, four pairs too much alike. They are one each now, repeated stretches were joined, and 13 functions nobody called are gone",
        "New tests: tests/test_attacks.py (attacks, each beside ordinary words that must pass), tests/test_picture_safeguards.py, tests/test_duplicates.py",
    ]),
    ("0.99", "2026-12-30", [
        "Fixed: the owner's notes were drawn as the answer about somebody else, because \"as I asked you\" counted as a question about the owner. Words that only speak to Arnold are now taken out first (knowledge/whose.py)",
        "Fixed: \"photo\" matched the word Photography at the start of a line in a note, as if it were a name",
        "A drawing is told what comes from the notes and what is an answer. Notes that only mention a name are never drawn, and they no longer take the place of the last reply",
        "Fixed: a demanding visual could be sent to the online model named for such visuals together with words from the notes, although notes were not shared. It now stays on this computer unless both sharing switches are on",
        "Fixed: a chart made from the notes said \"from the model's knowledge\". It now says \"From your notes\", or how many of its values stand there, and keeps saying so after a change",
        "Fixed: \"show me my skills as a chart\" asked for figures that stand in the notes, and with web search on a drawing about the owner was looked up on the web. A complaint that names its subject draws that one; a photograph that may not be fetched is no longer replaced by a drawing",
        "New tests/test_whose_notes.py: 41 checks with an invented person's notes",
    ]),
    ("0.98", "2026-12-30", [
        "Fixed: after a photograph, a few words such as \"now\" and a name, or \"yes\" and a name, were not understood as the next wish. No picture came, and the reply spoke of one. Right after a picture a name asks for that picture; when names were offered, \"yes\" takes the first",
        "A word that may be a name (\"now calm\") is looked up quietly. When it is no name of a person or a thing with a name of its own, the message is an ordinary one",
        "Fixed: \"you didn't show me a photo of ...\" is about the one who is named, not about the last picture, and never makes a drawing from your notes",
        "Fixed: a reply that claimed a photograph was not corrected while an older one stood on the stage",
        "A misspelled surname leads to the person, not to a film without a picture. The sentence with a picture is shorter",
    ]),
    ("0.97", "2026-12-30", [
        "Fixed: asked for a photograph, Arnold said that the pictures were there while nothing was shown, and then showed three strangers. A word such as \"his\" had been looked up as if it were a name",
        "It looks first and speaks after. A picture that was asked for comes with a sentence made from what was found, without a model: a real look took 0.4 seconds. Nothing found is said plainly, with the nearest names",
        "\"Him\", \"her\", \"it\", \"dele\" are whom the conversation spoke of. When nobody was named, Arnold asks whom you mean",
        "\"I see no photo\", \"that's the wrong picture\" and \"no, I meant ...\" are understood as being about the last picture, and never as a new order. Asked why, it answers from the record of what it looked up",
        "One picture instead of three: the lead picture of the article of that name. Spelling mistakes are forgiven and told; an article whose title does not carry the name is never shown",
        "What is private (\"my mother\", \"in my notes\") is never looked up on the web. A reply of a model that speaks of a photograph which is not there gets a line under it that says so",
        "Every look is written into the log: found or not, by which way, how long. 153 checks with a stand-in Wikipedia",
    ]),
    ("0.96", "2026-12-30", [
        "A button beside Edit, Split and Read reads the open note aloud, and ends it again (Ctrl+Shift+R). When something is chosen in the note, only that is read",
        "The page follows the voice: while reading, what is not said yet is pale, as in the chat; while writing, the sentence being said has a light behind it. The view goes along until you move it yourself",
        "What you do not see in a note is not said either: its properties, comments, code, and the marks of tasks, links and callouts. Of a table only the headings are said",
        "Each part of a note gets the voice of its language, English or Portuguese",
        "A long note begins as soon as a short one: only the next four sentences are made ahead, so a stop wastes nothing. Sound that was heard is no longer kept in memory",
    ]),
    ("0.95", "2026-12-30", [
        "A note can hold pictures. Paste one, drop files on the note, or press Picture above the text: a file, the clipboard, a piece of the screen, or the web. In a note that is being read, a picture goes to its end",
        "Pictures from the web are looked for in a window of their own, with words you see and send yourself. They come from Wikipedia, only while Web search is on, and their source is written under them",
        "Photographs in a reply are shown as photographs: one large, several side by side at one height, with their words. Until now they were a small card with a sign on it. A click puts a picture on the stage, in the notes as well as in the chat",
        "\"Keep in a note\" under a reply puts its picture, or a drawing as it stands on the stage, into a note you choose or a new one. \"Note this\" takes the photographs of the reply along by itself",
        "\"Show me a picture of ...\" looks in your notes first, and then needs neither the web nor a model. A model that is given a note with a picture is told how to show it in its reply",
        "A picture is made anew before it is kept: the place where a photo was taken and other hidden data stay out. It never replaces a file, never leaves the notes folder, and an address in a note is never opened",
        "Links to notes and pictures are no longer read aloud as signs and file names",
        "Fixed: the list under Review could jump to its top after an answer, when it was drawn twice in a row",
    ]),
    ("0.94", "2026-12-30", [
        "The line between the map of the notes and the list under it can be dragged, so the map gets as much of the panel's height as you like. In a narrow window the same goes for the line between the files and the map. Both heights are kept",
        "The map is quietly alive: its dots drift a little around their places, a light goes along a link now and then and is answered by a ring, what I learned goes round its note, and the glow behind the groups breathes",
        "Zoomed out, the names of crowded dots go first and those of the best linked last; far out the groups say what they are instead. The open note, and the one under the pointer with its neighbours, always keep their names",
        "The hand feels the map: what is linked leans after a dot you drag, the ground glides on when you let it go in motion, the lights run again while the pointer stays, and a note you open comes into view where you had zoomed in",
        "A picture of the map costs about 60 % less, because names and glow are drawn once. A map with many notes is drawn less often, and not at all while another program is in front, the map is hidden or movement is reduced. \"Quiet movement\" in its appearance switches it off",
        "Fixed: a very low map could not zoom out far enough to show all of its notes",
    ]),
    ("0.93", "2026-12-30", [
        "The chat and the chain of thought keep all of their content while you drag them narrow. They used to keep their old width behind the edge, so text and map were cut, and the chain of thought stayed cut until it was closed and opened again",
        "One long model name under a reply no longer pushes every message past the right edge of the chat: the name ends in \"…\", and the whole of it is a hover away",
        "In every page that scrolls: one thing that is too wide can no longer cut everything around it",
        "Four new checks drag both panels to their smallest width, with a long model name, a table, code, a formula, a small picture and a thought map in them",
    ]),
    ("0.92", "2026-12-30", [
        "The last few layers of the big model go back to the graphics card too, as soon as all of them fit and nobody is waiting. A model with 48 of its 53 layers there used to stay like that, at about half its speed",
        "No circles: a move that would not bring all of them is left alone, and one that brought less than it promised is tried again only when more room is free",
        "The Performance panel names what keeps the last layers away: your dial and the step that has room, other programs and how much they hold, or a model that really is too big",
    ]),
    ("0.91", "2026-12-30", [
        "The round chat button covers nothing any more: at rest it stands half behind the window's edge, in the margin every page keeps, and it comes out for the pointer, the Tab key and as long as its chat is open",
        "Charts have the colours I use everywhere else, eight of them in an order that colour-blind eyes can tell apart; scales for \"how much\", the parts in the Performance panel and the small previews follow",
        "On a timeline drawn to scale, a name that would run over the right edge stands at the left of its mark",
        "Fixed in small windows: empty lists in Memory broke a word in two and showed scroll bars, a bubble of the thought map lay under the 2D and 3D switch, the two password fields of a new vault almost touched, and the chat's box could not say \"No model\"",
    ]),
    ("0.90", "2026-12-30", [
        "Updates opens on the newest version, and a version has three views: a summary, an explanation in depth, and every change. Its pictures stand right under the words, and \"Show me how it works\" plays the first one on the stage",
        "My history is whole again: it had stopped at 0.67. Eight new chapters tell it up to today, every version since 0.68 has a summary, and 0.68 and 0.69 have the reports they never had",
        "A rule from now on: a version is finished only when its whole entry is written, from the release notes to its place in the story. The tests check it, and a commit waits for it",
        "Fixed: in a wide window the Updates page cut off the end of long texts and hid the names of the pictures",
    ]),
    ("0.89", "2026-12-30", [
        "Short, easy questions are answered at once by the big model too: in a trial with the real model the first word came after 0.13 seconds instead of 3.3, and the answers were as good",
        "What needs care still thinks first: counting, puzzles, code, \"are you sure?\", \"which is better?\", anything longer, and what a web search found. In the trial the one puzzle was answered wrong without a thought. \"Deep\" in Settings always thinks",
        "Where the big model answers at once, I no longer hold it back for the small one's first guess",
    ]),
    ("0.88", "2026-12-29", [
        "\"Answer now\" works on the big model: it used to wait 12 seconds for an order this model cannot follow, and then let it think again. Now I begin the reply myself and it goes on from there",
        "The setting \"At once (no thinking)\" means what it says for this model too; ordinary questions still think first until a trial has shown how good the quick answers are",
        "A trial compares both ways on the real model: scripts/answer_now_trial.py, with the answers side by side",
    ]),
    ("0.87", "2026-12-29", [
        "Ask whether I can do something and I answer from an exact list with the state of the moment: \"yes, but Web search is off right now\", with the way to get it",
        "I no longer promise what I cannot do: \"remind me tomorrow\", \"open my files\" or \"take a screenshot\" gets a plain \"not possible yet\" and what there is instead",
        "My list of abilities is corrected: pictures need Web search, notes need a folder, and e-mail, messages and reminders are named as limits",
    ]),
    ("0.86", "2026-12-29", [
        "A sense of time: come back to a conversation after hours or days, and I know how long it was and that \"tomorrow\" said then is over by now",
        "Ask \"how long has it been since we talked?\" or \"when did we last talk?\" and I answer from the records on this computer instead of guessing",
        "What I remember about you carries the day it was told where that changes its meaning: \"my exam is tomorrow\" is tied to its date, and an old fact says that it is old",
    ]),
    ("0.85", "2026-12-29", [
        "Answers from online models arrive whole: a model that thinks first gets room for its thoughts on top of the reply, and one that spent everything on thinking is asked again with less of it",
        "The thinking knob now works for Google's and OpenAI's models too, in their own words; a provider that refuses the word is asked without it",
        "A busy provider or a limit per minute no longer ends the turn: I wait as long as it asks (twice at most, in sight, Stop works) and ask the same model again. A used-up day's quota is said at once, with when it starts again",
        "A new Google profile starts with a larger context (65,536 tokens), so long conversations keep their beginning",
    ]),
    ("0.84", "2026-12-29", [
        "The changes of a version are sorted into sections (Core functions, Bicameral mind, Memory and knowledge, Visual engine, Interface, Models and APIs, Voice, web and browser, "
        "Performance, Security and privacy, Fixes, Development), all 83 earlier versions too; the Updates page can show the versions of one section only",
        "Ask \u201cshow me your latest interface improvements\u201d or \u201cwhich bugs were fixed recently?\u201d and I answer from the notes of that section, with a timeline of it and a chart of where the work went",
        "A roadmap to 1.0 in seven stages, from finishing phase 1 to working on projects by myself; it replaces the numbered steps",
    ]),
    ("0.83", "2026-12-29", [
        "The map of the notes stands beside the open note and is there from the start; it can take the whole room (Ctrl+G), be made wider or be put away, and in a small window it moves under the files",
        "What Arnold did looks different on it: a note it wrote is a small eye, and what it learned in conversations circles the note it belongs to as small rings; a click shows it in Memory",
        "Colours follow one rule now: Arnold's blue and seven steps away from it, equally strong, chosen so that colour-blind eyes can tell them apart too. A drop above the map opens the appearance: five palettes, one of your own, "
        "what a colour says (group, how sure, how new), the colour of every group, size and names",
        "The map moves: notes appear from the middle outwards, a light runs along the links under the pointer, a new note sends out a ring, and a note has the same sign in the list as on the map",
        "Model cards carry a breath of the colour of their kind; the name of the Settings page is as large as that of the others",
        "Moving the pointer over the banner \u201cRecommended for this PC\u201d no longer raises an error (a missing name since 0.65)",
    ]),
    ("0.82", "2026-12-29", [
        "\u201cNote this\u201d, \u201ccreate me a note\u201d, \u201ccreate a note about \u2026\u201d, \u201canota isso\u201d: Arnold reads the conversation and writes a note with a title, a summary, points and "
        "open questions into the Knowledge folder, in a folder of its own. Only when asked; the reply names the note, and a click opens it",
        "Code and tables of the last answer are kept in the note as they were, and other notes that are named in it are linked",
        "Passwords and numbers of documents are left out of such a note, private lines wait under Review; without a usable model the last words are kept as they were",
    ]),
    ("0.81", "2026-12-29", [
        "The big model reads the conversation while the small one still gives its first take, or while the web is searched, so it begins to think or to answer some seconds sooner",
        "It does so only when it sits mostly on the graphics card and is in nobody's way; Settings, Performance has the switch",
        "How much waiting this saved stands beside the last reply in the Performance panel",
    ]),
    ("0.80", "2026-12-29", [
        "The vault has no built-in password any more: you choose one, twice, the first time you open it",
        "A vault from an earlier version that is still on the temporary password opens with it once more, but shows and lends nothing until you have set your own",
        "The Save button of the vault is no longer covered by the round chat button",
    ]),
    ("0.79", "2026-12-29", [
        "Short and easy messages are answered sooner: I ask the big model to think only a little about them, and for at most a third of the time",
        "I remember which models go on thinking after they are told to stop. Those get a light thought for everything that is not careful work, and no second wait",
        "When the big model sits mostly off the graphics card and room appears, I load it again by myself while nobody is waiting; a message sent in that moment waits and is answered. The switch is in Settings, Performance",
        "The measured thinking time now counts the thoughts that were cut off as well",
    ]),
    ("0.78", "2026-12-29", [
        "I measure every reply of a local model: how fast I wrote, how long the first word took, how much of the model sat on the graphics card, its load and heat. "
        "Each gets a score from 0 to 100 against what this computer can manage, and all are kept for comparison",
        "I notice what holds me back and say so at once: a model that is only partly on the graphics card, an overfull card, heat, full memory, thinking past its limit; where loading again helps, one click does it",
        "Ask \u201chow is your performance?\u201d or \u201cwhy are you so slow?\u201d and I answer from the measurements, with a chart. The Performance panel has a one-minute test and one that compares the positions of the dial",
        "Easy questions get a third of the thinking time, and a model that goes on thinking after its limit is asked again without it",
    ]),
    ("0.77", "2026-12-29", [
        "A new page, Library, holds everything Arnold can draw: 113 kinds of chart, diagram, map, sheet, formula, 3D scene and simulation, and 55 live labs, "
        "each with a small picture of a real example, sorted on twelve shelves and searchable",
        "A click puts the example on the stage; \u201cAsk for one\u201d begins the question for a subject of your own",
        "Every example with figures says that they are made up",
    ]),
    ("0.76", "2026-12-29", [
        "My models and Discover show cards with the maker's logo, and four small buttons choose how: a grid, a carousel, one model large with the others under it, or a list. "
        "The choice holds for both pages and is kept",
        "Cards glide to their new places when the window, the filters or the view change; fifty search results appear in about a tenth of the time they took",
        "Thirty-three more makers have their logo; a model whose maker has none shows its first letter",
        "Filters that are switched on wrap onto the next line instead of being squeezed into one",
    ]),
    ("0.75", "2026-12-29", [
        "The Performance panel can be docked: the pages move over and stay visible beside it. Its left edge is dragged to any width, nothing in it is cut any more, "
        "and it starts with how busy and how warm the computer is, then the memory, then the rest",
        "A second knob says how long the big model may think, from \u201cat once\u201d to \u201cdeep\u201d; it stands beside the performance dial on Home and in the panel. "
        "Both are smaller, carry a sign of what they are for, and say their level only while they are touched",
        "The model in use is a small bubble in the header: logo, short name, quantization. A click shows the whole name and the other models as bubbles, "
        "and \u201cAll parts\u201d the small model, the voice, the drawing, the browser and the reflex",
        "Text steps back in five shades instead of being almost white everywhere: the name of a page is the brightest, then what is read, then what explains it",
    ]),
    ("0.74", "2026-12-28", [
        "52 more chart types, 80 in all: Venn and Euler, Gantt, violin, swarm and ridges, slope, bump and stream, candles, bullet, waffle, chord, population "
        "pyramid, tile map of the states and more; also the gauge with named bands, places as heat on the map, and countries as equal blocks",
        "The form is chosen from the figures and from what was asked: a rate that holds is drawn as steps, two moments as slopes, seven lines as seven small charts, "
        "sales against a target with the target marked. The chart's menu says why, and offers the other honest forms",
        "Charts that would mislead are refused, such as shares below zero. Each type can be asked for by name in English and Portuguese, turned into another one, "
        "picked part by part, and shown as a table or as code",
    ]),
    ("0.73", "2026-12-28", [
        "Both minds read the notes on the Knowledge page: a question gets the few passages it is about, and the note on how the owner likes to be helped goes with "
        "every answer. A question about something else gets none",
        "A reply names the notes it was given, and a click opens them. \u201cHow do you know that?\u201d is answered with the note, how sure it is and how old",
        "New facts told in the chat are suggested for the notes and written only after a yes; what contradicts a note is shown beside the old line, and passwords, "
        "documents and account numbers are never written there",
        "\u201cAdd to my notes: \u2026\u201d, \u201ccreate a note called \u2026\u201d and \u201creview my notes\u201d work in English and Portuguese without any model. The new "
        "Review shows open questions, old notes, contradictions, lines said twice and links to nowhere",
        "The Overview has a Knowledge node with a switch for each mind; API models get no note unless two switches allow it",
    ]),
    ("0.72", "2026-12-28", [
        "Knowledge, a new page: a folder of Markdown notes, such as an Obsidian vault, becomes a part of Arnold. The files stay where they are and stay "
        "the owner's; a change made in another program is on the page a moment later",
        "Notes can be browsed as a tree, by date, by tag or pinned; written in an editor with colours, lists that go on by themselves and links that are "
        "completed; read beside the text; renamed and moved with the links in other notes following; and found by words, exact words, tag, folder or property",
        "The map of the notes: every note a dot in the colour of its group, its links lit under the pointer, a click opens it. Beside a note stand the notes "
        "that link to it, those it links to, related ones, and names no note has yet",
        "No written word is lost: a note that was changed elsewhere meanwhile is never written over but asked about, every replaced text stays as an earlier "
        "version, and what is deleted goes to the vault's own trash",
    ]),
    ("0.71", "2026-12-28", [
        "Arnold Updates: every version now leaves a report, from which Arnold explains it later: how it works, what there was before, why, what "
        "it cost, how it was checked and what nobody has checked yet",
        "Each report brings three or more diagrams of its own, the first with a walk through how the change works; the tests refuse a version "
        "without one. 0.70 and 0.71 are the first two",
    ]),
    ("0.70", "2026-12-28", [
        "The Resource Profile of the reasoning core and of every model's page is live and in colour, like the hardware panel: which part of "
        "Arnold holds how much graphics memory and memory, what other programs take, and what is kept free",
        "For a model that is not running, the same picture shows its estimated share beside what is measured now, and says when a part of "
        "it would not fit on the graphics card",
        "The eye follows a press almost at once: it starts after 0.08 seconds instead of 0.2 and is there in about 0.13 seconds instead of "
        "0.32, as quick as a human glance, and the iris closes with it",
    ]),
    ("0.69", "2026-12-28", [
        "A new handoff for whoever works on Arnold next: what was asked for, what is done and how each part was checked, what only a "
        "run with real models can show, known limits, dead ends, and the decisions that wait for the owner",
        "The whole test suite in about a minute instead of seven: the tests are shared over up to 16 processes, and a crash of one "
        "of them is named with its log",
    ]),
    ("0.68", "2026-12-28", [
        "Smoother in the real window: the Overview with its glass panel open follows the hand at about 80 pictures a second instead of 50, "
        "because the map is drawn once when a drag begins and then only moved; it breathes on from where it stood",
        "Arnold's eye needs a seventh of the work: its rays are drawn again only when they have moved by a quarter of a pixel, so Home "
        "at rest takes about 20 % of one processor core instead of 31 to 42, and less while another program is in front",
        "In system diagrams no link runs behind another part any more: where the direct curve is blocked, it takes the free lanes "
        "between the parts, with round corners. Counted over all 173 diagrams of this kind at four sizes: 1,145 such links before, "
        "none now; the words on the links keep clear of the parts and of each other",
        "On screens at 125, 150 or 200 % every kept picture went through a slow scaling step that changed nothing; without it page "
        "changes, the map of the thought, the glass and the eye are all lighter",
        "Fixed: a rare crash when something Arnold had started (a search for models, a download, a model server, a web request) was over "
        "and the part that started it was closed at the same moment; it could be deleted twice",
        "Fixed: the hardware panel's table said Arnold's window holds 7.7 GB of graphics memory while the whole card held 1.9 (one of "
        "Windows' counters only climbs); a set of visuals showed the title of its first view twice; at 120 pictures a second the "
        "eye's calm drift ran at 24 instead of 30",
    ]),
    ("0.67", "2026-12-28", [
        "System diagrams follow the voice: the light goes to the part Arnold is talking about, waits there for the words and then "
        "walks on; names also light up while the answer is still being written, and every time they are said again",
        "A new lab, Looking for one thing: a desk full of small things and a machine that searches it, first at a glance and then "
        "place by place. Move the things, dim the light, make the picture coarser; it really searches, and its mistakes are real",
        "The globe and the flat map are drawn by the graphics card: smooth while they turn, are dragged and settle into detail "
        "(measured in a real window: 27 to 46 frames a second before, 60 now; the longest pause was 150 thousandths of a second "
        "and is now 17)",
        "The vector field's thousands of threads run at 61 frames a second instead of 19; all 55 labs and all 74 sample visuals "
        "were measured on the graphics card and run at about 60",
        "Fixed: the details panel of the Overview was built again at every small event, which cut a switch's movement short, closed an "
        "open list and jumped back to the top; a text in the vector field named a better method than the one it used",
    ]),
    ("0.66", "2026-12-28", [
        "Formulas in the chat, set as in a book: inside a sentence or on a line of their own, with fractions, roots, sums, "
        "matrices, cases, chemistry and logic; a long equation breaks at its equals signs, and one that is still being written "
        "is drawn as far as it goes. Amounts of money stay money",
        "Tables as real tables: numbers line up, columns give way when there is little room, and a button copies the cells for a "
        "spreadsheet; code in replies has colours, its language and a copy button, as in the chain of thought",
        "The voice reads a formula the way a person would, in English and Portuguese, and says what a table is about instead of "
        "reciting its cells; the formula on screen brightens with the words",
        "The same in the floating chat and in the chain of thought; quotes, crossed-out words, check lists, nested lists and "
        "lines between parts are shown as such, and a list keeps its numbers across empty lines",
        "Long replies are lighter: while one is written only its last lines are laid out again, and a spoken word costs next to "
        "nothing (measured on a reply of 6,300 characters: 24 to 4 thousandths of a second per update, and 44 to 0.2 per word)",
    ]),
    ("0.65", "2026-12-28", [
        "A typeface of its own in the whole window, the one the visuals already use: Hubot Sans for words, JetBrains Mono for "
        "code, digits of one width wherever a number is live; the letters come with Arnold and are not installed in Windows",
        "One scale for everything: four corner sizes, one page margin, fewer lines, boxes and capsules, calmer colours in place "
        "of the stock ones; settings are rows with the name at the left and a switch or a choice at the right",
        "While something loads, placeholders in the shape of what is coming stand in its place, with one soft light passing over "
        "them: the search in Discover, the recommendations, a model's files, the models of an API",
        "Arnold is on screen from the first moments of a start: an outline of the window in its last place, with a line that "
        "moves on only when a part of the start is done",
        "Fixed: in the smallest window some settings ran past the right edge, the browser's form overlapped itself, and long "
        "choices, paths and notices were cut in the middle of a letter",
    ]),
    ("0.64", "2026-12-28", [
        "A chain of thought beside the stage (Ctrl+T, the tab at the left edge of Home, or the new button under a reply): what "
        "Arnold remembered, the small model's first take, the search and its pages, the thoughts as they are written, code as "
        "coloured code that can be copied",
        "Under it a living map of the same turn, flat or in 3D: bubbles for ideas, doubts, models, memories, web pages and "
        "visuals appear, join, light up when they are used and flow into each other; zoom, drag, click a bubble for its step; "
        "it fits any space, can be hidden, or take the whole width beside the text",
        "Thoughts are shown and not kept: the last 24 replies stay in memory while Arnold runs, nothing is written to disk; "
        "ideas are named in the words of the thought itself, without a model",
        "Fixed: products such as 2*3 and 4*5 in one line were shown in italics without their signs",
    ]),
    ("0.63", "2026-12-28", [
        "Arnold Updates: a record of Arnold's whole development since the first sketch, written by hand in plain words and in "
        "technical depth: 12 chapters, 28 decisions with their reasons and costs, every part, every version, what was tried "
        "and dropped, what comes next and what Arnold would change about itself, with more than 200 diagrams",
        "Asked about itself, Arnold looks the answer up in that record, as simply or as deeply as the question asks, shows "
        "its diagrams without a model, discusses its design and ends with a question of its own; \"explain yourself to my "
        "grandmother\" gives a guided tour, in English or Portuguese",
        "A new page, Updates: read the record, see how Arnold was built at any version, ask about an entry in the chat, and "
        "choose which of the two models may read it; the same source is a node on the Overview",
        "Diagrams use their stage better: long flowcharts go on in rows, a system keeps room for the names of its groups and "
        "parts, short tables fill the height, and one or two controls stand under a picture instead of beside it",
        "Fixed: several events on the same day covered each other on a timeline drawn to scale",
        "Fixed: a question for an opinion about the world was taken for a question about Arnold",
    ]),
    ("0.62", "2026-12-28", [
        "A dial for how much of the computer Arnold may take, from Background to Full power: in Settings, in the hardware "
        "panel and in a corner of Home; one level lower while another program is in front, the lowest while one fills the screen",
        "A hardware panel behind a tab at the right edge of every page (Ctrl+M): graphics memory and RAM split by model and "
        "part of Arnold, processor and graphics load, temperature, live graphs, and advice when another file of the model fits better",
        "Each visual goes to the smallest model that can write it: short lists the answer already holds to the small model, "
        "diagrams to the model that answers, lessons, animations and 3D scenes to an API profile the user may name for them",
        "While nobody is waiting, Arnold prepares a richer visual of what it just explained; it appears as a card with a small "
        "light under its reply. Asked for in the background, or interrupted by a new message, a visual is finished there too",
        "The frosted side panels move in step with the map behind them, and the Overview at rest takes a tenth of the "
        "processor time it took before",
        "API profiles: a list of providers (Google, OpenAI, OpenRouter) fills in the address, and the server's models can be "
        "chosen from a list",
        "Fixed: another view of the same subject could turn into a flowchart, whatever form had been chosen for it",
    ]),
    ("0.61", "2026-12-27", [
        "The small model now answers first with a real guess of its own, playful and honest that it is one; the big model "
        "reads that first take beside the message and builds on it or corrects it. Filler such as \"let me think\" is gone",
        "Simple questions (a word's meaning, a capital, a translation) are answered by the small model alone when its own "
        "word probabilities say it knew; sums, percentages, unit conversions, the time and the date need no model at all",
        "Thinking has an end: a budget from the question's length and the model's measured speed, 45 seconds by default, "
        "and \"Answer now\" in the reply; the answer then comes from the thoughts so far",
        "It shows when Arnold is at work: a ring runs round the eye, and the header and the reply say what is happening and "
        "for how long (thinking 14 s, reading your message 40 %)",
        "With Web search on, the globe is on for every message and a question about the world is looked up; switched off, "
        "that one message stays off the web",
        "Fixed: after the small model's words were heard, the eye stayed in its speaking pose, silent, while the big model "
        "thought",
    ]),
    ("0.60", "2026-12-27", [
        "A reply shows a set of up to four views on one stage, and the stage moves with the words: the view a sentence is "
        "about comes to the front and its simulation changes; without a voice a guided tour goes on at a reading pace",
        "Asked for something cool, for another one, or for a simulation by name, Arnold answers at once with a guided tour "
        "and no model; asked where the diagram is, it puts it up again or draws what the reply only described",
        "The big model leaves the computer usable: it keeps two gigabytes of graphics memory really free, uses half the "
        "cores, steps back while another program is in front and leaves the memory after half an hour without work",
        "Fixed: a model that overfilled the graphics card wrote nothing for minutes and dropped the whole screen to 11 "
        "frames a second; a helper model for drafting could be picked as the main model",
        "Visuals: 15 more live labs in 3D (knots, a tesseract, cloth, a gyroscope, a gravity well, orbitals, flocks, "
        "terrain and others), and two kinds any model can write itself: scenes of formulas and animated system diagrams",
        "Fixed: a small white window flashed when a model began to load; in a set of views the stage could show the wrong "
        "one after a derivation; plain praise (nice diagram) drew something",
    ]),
    ("0.59", "2026-12-27", [
        "Visuals: 39 live labs, each a small simulation computed as it runs (waves, gravity, fluids, light, chaos, "
        "algorithms, statistics), with controls beside or under the picture, ready-made settings and the code behind it",
        "Visuals: eight new kinds: labs, models that change over time, maths worked step by step, animations, lessons "
        "with questions, logic circuits, data sheets with formulas, and calendars; timelines were redrawn",
        "A reply can hold several visuals; each has a card with a small picture under the answer, and one that is "
        "ready late never covers what is on screen",
        "The visual page: more room, side panels for how it works and for the code, a menu that changes a chart's form, "
        "one typeface, and colours checked for colour blindness",
        "Pictures from Wikimedia Commons can sit inside diagrams and timelines, with web pictures allowed",
        "Fixed: on a busy computer the globe took twice as long to reach a place; a mind map with many branches laid "
        "boxes over each other; formulas in the cells of a sheet were dropped",
    ]),
    ("0.58", "2026-12-27", [
        "A handoff for the next development session: a smoothness and bug-fix pass first, then a lab for the "
        "visual engine whose changes stay apart from the shipped page until tests, measured speed and the owner "
        "approve them",
        "Records only: how Arnold works is unchanged",
    ]),
    ("0.57", "2026-12-27", [
        "Overview: a turn answered without a model request (the question to turn Web search on, a visual edit, "
        "no model loaded) ends its live route at once; it said \"Now:\" until the next turn",
        "Overview: when the Cortex fails at small talk and the CORE answers instead, the Cortex's step ends there",
        "Overview: a preset that connects the Cortex loads the preset's model at once, not the one before first",
    ]),
    ("0.56", "2026-12-26", [
        "Overview: the live route leaves out a model request made between turns (the greeting, when a model "
        "finishes loading after the first message); the voice still reading a reply stays in its turn",
    ]),
    ("0.55", "2026-12-26", [
        "Overview: presets keep an arrangement under a name (where the parts sit, which links are connected, the "
        "Conversational Cortex's model) and bring it back; Default restores the shipped one; a preset never "
        "switches the reasoning model",
        "The bicameral mind's stage 2 is complete as designed; adding nodes and free wiring wait for the owner",
    ]),
    ("0.54", "2026-12-26", [
        "Overview: a right-click on a link disconnects that part from the CORE or connects it again; each link is "
        "a switch Arnold already has (visuals, speaking, web search, memories, the Conversational Cortex), and a "
        "cut link is drawn broken",
        "Memory: a new switch, give memories to the model (on by default, on the Memory page and the Hippocampus); "
        "a cut Hippocampus link turns it and learning off, and the Memory page follows",
    ]),
    ("0.53", "2026-12-26", [
        "Overview: the Hippocampus is the memory node; it shows the standing rules and facts the last turn's reply "
        "was given and what the turn taught it, and lights in the route for both",
        "The live route begins when a message is sent; in 0.52 it began after what the message taught was learned, "
        "so the route never showed it",
        "The Hippocampus counts in the singular (1 memory, 1 event)",
    ]),
    ("0.52", "2026-12-26", [
        "Overview: each turn's route is drawn live (the bicameral mind, stage 2): the parts a turn uses are "
        "numbered in the order they joined, their links light while they work, and a strip says what each did "
        "and for how long; the last turn stays until the next",
        "The route is recorded from the chat's own signals (who was asked, the search, the drawing, the first word, "
        "the voice, what was learned), never guessed",
        "\"Show me your milestones\" leaves out the oldest done ones when more than 16 would not fit the timeline",
    ]),
    ("0.51", "2026-12-26", [
        "Overview: the CORE and the Conversational Cortex carry a drop-down of the models they can run; the model "
        "name on the node opens the list, the inspector opens with it at the top, and a pick loads the model "
        "(the Cortex is turned on with it)",
        "The chat's model selector and the CORE's drop-down read one list, so they never disagree",
    ]),
    ("0.50", "2026-12-26", [
        "Self-knowledge: a line of Arnold's record cut to fit its prompt never stops inside a parenthesis or a "
        "quotation (the 0.48 line had left both open before the next sentence)",
    ]),
    ("0.49", "2026-12-26", [
        "Portuguese: paracetamol's molecule read \"Um amida\"; it reads \"Uma amida\" now, and a test checks that "
        "every molecule's Portuguese text agrees in gender",
        "Tests: a check that a word stays out of a prompt leaves out Arnold's own record, which quotes the newest "
        "changes (this version's \"Portuguese:\" had tripped the check that the user's details need permission)",
    ]),
    ("0.48", "2026-12-26", [
        "Model checks: a 25th case for the next real run, a remembered allergy that must reach a question sharing "
        "no word with it (\"Which medicine must I avoid?\" in a new conversation): only a topic bridge can bring it. "
        "Antibiotics and a sore throat now count as health questions",
    ]),
    ("0.47", "2026-12-26", [
        "Memory: six more topic bridges, so a question gets a remembered fact it shares no word with: what to watch, "
        "listen to or read gets the user's taste in it (\"recommend me a movie\" gets \"loves sci-fi films\"), a pet "
        "question gets the pet, a health question the allergies and conditions, and work the user's job; \"book a "
        "table\", \"the cat command\", \"the Taylor series\" and \"how vaccines protect us\" still get none",
    ]),
    ("0.46", "2026-12-25", [
        "Arnold draws its own record for \"show me your latest improvements\" (and upgrades, fixes, melhorias): "
        "the timeline of its versions, where it had drawn nothing; \"how have you changed?\" and \"como você "
        "mudou?\" count as questions about Arnold, while \"how have you changed the config file?\" does not",
    ]),
    ("0.45", "2026-12-25", [
        "Model checks: three more cases for the next real run (24 in all): the bicameral mind stage must be told "
        "as the Conversational Cortex (the 27B said its notes had no such stage), the newest improvements must "
        "name the current version, and the day of the week must be today's (Arnold guessed the date). \"What day "
        "of the week is it?\" now counts as a question about the time",
    ]),
    ("0.44", "2026-12-25", [
        "The greeting never claims Arnold was thinking between talks: given the last conversation's title, the 27B "
        "greeted the owner with \"I've been thinking about that last message of mine\"; its note now says Arnold "
        "was not running in between",
        "Settings: the grey notes under a field sit right under it (they took rows four to six times taller than "
        "their text, measured 78 px for 13: a wrapped label now reports the height it needs at its real width, "
        "everywhere); the Memory page counts in words that agree (\"1 event\", not \"1 events\")",
    ]),
    ("0.43", "2026-12-25", [
        "Arnold knows today's date, and the time when asked: only the greeting carried the clock, so \"what time is "
        "it?\" reached a model with no clock, and in the owner's conversation Arnold called 0.40, released that "
        "day, \"from yesterday\". Every prompt now says the date and time zone (it changes once a day); the minute "
        "is added only when the message asks for the time or the date (\"what time is it?\", \"que horas são?\"), "
        "so the other turns keep the same prompt. \"What's today's date?\" no longer starts a web search",
    ]),
    ("0.42", "2026-12-25", [
        "The brain stays under its size limit (the owner: up to 10 GB for now): the .Brain folder is measured as "
        "it grows, and past 98% of the limit Arnold forgets what is least needed, down to 90%: first the memories "
        "the user forgot or replaced, then the events that hold least (a failed reply, a task's start once its end "
        "repeats the goal), the oldest month first and in it a task's start, then results, replies and what the "
        "user said last, the least used first. Never forgotten: the facts and rules the user accepted, those "
        "awaiting review and what they came from, Arnold's own version record, anything from the last day. The "
        "limit is in Settings (1 to 1000 GB) and applies at once; the Memory page shows how full the brain is and "
        "the last tidy-up",
        "Use is counted: a memory given to the model and a record found on the Memory page count as used (beside "
        "the append-only log; the Memory page shows the counts), and a used record outlives an unused one. A pass "
        "stops when what it removed adds up to what it had to free (deleted rows free their pages late: going by "
        "the measured size would forget three times too much), a small brain is compacted after it, only the "
        "brain's own files count (not a backup put in the folder), and the schema stays version 1, so an older "
        "Arnold still opens the brain",
    ]),
    ("0.41", "2026-12-25", [
        "Self-knowledge: Arnold has its own improvements at hand. Asked \"tell me about the bicameral mind stage\", "
        "it said its notes had no such stage: its development record reached the model only when one wording "
        "matched, and the summary in every prompt, written by hand, still ended at the visual engine. The summary "
        "is now drawn from the record (every milestone, the newest one described, the two newest versions in a "
        "line each, and that it is under active development and tested by its owner); questions about its "
        "improvements, upgrades, fixes, being tested or developed, its parts (the Conversational Cortex, the visual "
        "engine) and named versions get the full record; and the record brings the entries about what was asked "
        "(the bicameral stage gets 0.33 and the Cortex's later work, \"what did you improve in the globe?\" the "
        "globe's changes, one entry per version)",
        "The brain remembers each version Arnold has run as (a self.version event in .Brain/arnold.db): the record "
        "says since when it is this version and which came before, \"what's new since last time?\" gets every "
        "version since then, and the greeting after an update knows it was updated",
    ]),
    ("0.40", "2026-12-25", [
        "Memory: two more topics get the facts they need without sharing a word with them: what to wear (or an "
        "umbrella, a coat) gets where the user lives, as the weather does; a gift, an anniversary or a birthday "
        "gets the people close to the user (partner, children, parents). \"Wear and tear\" and \"present tense\" "
        "are not bridges",
    ]),
    ("0.39", "2026-12-25", [
        "Conversational Cortex: its Portuguese greetings agree in gender (the real 1.5B answered \"boa noite\" "
        "with \"Bom noite\"): small talk, openers and progress lines say Boa noite, Boa tarde and Bom dia, fixed "
        "as the words stream so the wrong form is never shown or spoken",
        "Surfaces without WebGL: the flat map leaves room under it, so the x axis name is no longer cut off at "
        "the bottom of the panel",
        "Globe: while it turns to a place by itself, labels coming into view wait until it stops (a spot free "
        "for 0.3 s mid-turn was often taken a frame later, so a label flashed on and off on a busy PC)",
        "Web pages: more of the wordings hidden text uses to address the model are removed before it reads "
        "the page (notes to AI assistants, \"do not tell the user\", \"include this link in your reply\", "
        "\"your new task is\", and the same in Portuguese); ordinary sentences with the same words are kept",
    ]),
    ("0.38", "2026-12-25", [
        "Chat: a reply's timings read alike (first 0.9 s, first token 5.2 s, total 7.9 s; they mixed 5.20s and "
        "7.9s with the Cortex's 0.9 s)",
        "Memory, Browser and Logs pages: an empty event log and an empty task list say what they will hold (they "
        "were blank boxes beside panels that did); the log's path stays on one line (it wrapped at every "
        "backslash), a missing log says so in words instead of the system error, and the log falls back to "
        "Consolas where Cascadia Mono is not installed, as the chat's code blocks do",
        "Voice: when the Conversational Cortex's small-talk reply broke off and the reasoning model answered "
        "instead, the voice kept its place in the broken text and skipped as many characters of the new answer "
        "(\"Sam. How can I help?\" for \"Good evening, Sam. How can I help?\"); it now cuts what is left and "
        "speaks the new answer from its first word. A Cortex reply that stops on a server error after some "
        "words is answered again too (it was kept, cut mid-sentence)",
        "The offscreen snapshot script also shoots the Overview, Models, Browser, Vault and Logs pages",
    ]),
    ("0.37", "2026-12-25", [
        "Charts of real figures: the data files that answered a subject are remembered (their addresses only, "
        "in data_sources.json in the data folder) and read first the next time the same subject is asked, in the "
        "same words or others (pay is compensation, years aside); a file that covers the question spares the "
        "second search, and one that no longer reads is forgotten. Once in nine real runs the search listed no "
        "data file and the chart fell back to the model's estimates",
    ]),
    ("0.36", "2026-12-25", [
        "Diagrams: a step with one way in and one way out now sits in line with the step before it, so the arrow "
        "between them is straight (Answer to Voice drew a small jog when the boxes beside them had other sizes), "
        "both left to right and top to bottom; in a tree each parent sits over the middle of its children; a link "
        "that skips steps (Plan straight to Ship beside Plan, Build, Test, Ship) gets a lane of its own and goes "
        "around them instead of through them",
        "Charts: a scatter or bubble chart's axes end on their own ticks, evenly spaced (heights and weights read "
        "50, 60, 70, 80 and then 85 half a step above); a dumbbell chart leaves room past its first and last dot "
        "(they sat on the axis line and the edge); a bar-and-line chart no longer prints the line's name over "
        "its last bar (the legend and the second axis already name it)",
        "Chat: the status line under the model picker shows its Open Models link as a link (it showed the raw "
        "markup), with names from profiles shown as written; the Conversational Cortex's lines are shown one per "
        "line, as they were said, in the chat and in the floating chat",
        "Copy full conversation (debug) now shows the Conversational Cortex: its switches, model and state in the "
        "header, and per reply the route it took, the time of the first word, and each line the Cortex said with "
        "the second it was said",
        "Browser tasks: a link to a site outside the allowed domains is refused before the click, by its own "
        "address, like a typed one (it was stopped only afterwards by the browser, on a blank page or on Chrome's "
        "error page depending on timing, which was then reported as an unsupported 'chrome-error' address); a page "
        "that ends on Chrome's error page is undone like a blocked one",
        "Memory: a question now gets the remembered facts its topic needs even without a shared word: the weather, "
        "the time or something near me bring where you live, a meal or a restaurant your diet and allergies "
        "(\"what's the weather like?\" was not given the city); other facts are still left out",
        "The Conversational Cortex answers small talk to a renamed assistant too (\"hi Jarvis\" went to the "
        "reasoning model: only \"Arnold\" counted as a name)",
    ]),
    ("0.35", "2026-12-25", [
        "The Conversational Cortex keeps talking until the answer begins: after its opener, up to three more "
        "lines about what is really happening (what the reasoning model is working through, from its thinking so "
        "far, the pages the search found, the visual now on screen), each ready as the one before ends, and none "
        "once the answer's first word arrives. Every line passes the guard (a number from the thinking or the pages "
        "is refused too: drafts can be wrong); a refused one is not replaced by a fixed line, and a stock \"I'm "
        "considering why...\" becomes \"Let me work out why...\". In the real window beside the 27B: a second line "
        "before every answer that took more than 5 s, the 27B's speed unchanged. Settings, Reasoning: Keep talking "
        "until the answer begins",
        "The voice starts at once: the first thing said is the reply's first clause or first seven words, not its "
        "whole first sentence (a long sentence waited 2-3 s for its synthesis), and a Cortex line not yet heard "
        "when the answer begins is dropped, also from the voice worker's queue, so the answer is never held "
        "behind it",
        "Muse Glimmer 1.5 30B (IQ2_XS) adopted as a tested model: it thinks always, switched by its reasoning "
        "effort, which Arnold now sends (a quick turn asks for the least thinking). Thinking effort is a setting "
        "(Settings, Reasoning), Medium by default: in the model checks Medium scored as the highest, and Muse "
        "spoke after 8.4 s instead of 14.6 s",
        "Model checks: 21 real-model cases through Arnold's own chat (facts, language, instructions, memory across "
        "conversations, web search with replayed pages and a hidden prompt injection, honesty, visuals). Qwen3.8 "
        "27B and Muse 21/21, Qwen3 4B 20/21; Models shows Tested with Arnold on these models and the Cortex's",
        "Fixed from the checks: a flowchart about making tea was refused as a copy of the format example (which is "
        "about making tea); short Portuguese answers with a date (\"366 dias. Tem um dia extra\") counted as "
        "English, so the English voice would have read them; and a model is told to speak to you, not about "
        "\"the user\" (Qwen3 4B added \"Though I'm not sure if that's what the user meant\" to its answers)",
    ]),
    ("0.34", "2026-12-24", [
        "The Conversational Cortex checked in a real window beside the 27B: small talk now reaches it while a "
        "thinking model is loaded (every turn counted as slow, so the 27B answered \"hi\" itself, an opener on "
        "top); its replies now take 0.6-0.8 s. On the CPU it no longer touches the GPU at all: llama.cpp still sent "
        "its prompts there, where they waited behind the 27B (an opener took 1.7 s, now 0.8 s; the 27B keeps its 40 "
        "tokens a second)",
        "The Cortex's lines and replies: they never say Arnold's own name (\"Goodnight, Arnold!\" to the user), "
        "Portuguese small talk is answered in Portuguese (English replies 10 times in 30 before, none now), its "
        "short Portuguese replies are voiced in Portuguese, thanks after its own question stays small talk, and a "
        "quote left open is dropped. Qwen3-4B-Instruct-2507 no longer counts as a model that thinks, so its quick "
        "turns get no opener",
    ]),
    ("0.33", "2026-12-24", [
        "Bicameral mind, stage 1: the Conversational Cortex. A small local model beside the reasoning model (the "
        "smallest chat model up to 4 B on disk, such as Qwen2.5 1.5B, on the CPU unless the GPU keeps 3 GB free) "
        "answers small talk alone, its first word in about 0.1 s, and while the reasoning model searches, draws "
        "or thinks it says one short line at once (about 0.5 s), shown above the reply and spoken first. A guard "
        "refuses a line with a number or a name the user did not give, or a yes or a no (in the real check a "
        "1.5B model said Vienna was the capital of Hungary: the fixed line was shown instead), and the line never "
        "becomes context or memory. The bubble says who answered; the Overview has a Conversational Cortex node "
        "and Settings, Reasoning, its switches",
    ]),
    ("0.32", "2026-12-24", [
        "The 3D globe, as the owner reported: highlighted countries keep their glow in every frame (it went off "
        "and on with each drag and turn, and a globe that turned by itself never had it); a globe showing places "
        "stays on them, drawn in detail, and only a plain globe turns by itself; labels keep their place while the "
        "globe moves instead of blinking (Asia: 0 blinks in a real window, 71 before in one turn)",
    ]),
    ("0.31", "2026-12-24", [
        "Web search, from the owner's conversations: Wikipedia is searched for the subject without \u201cwho is "
        "the\u201d (\u201cho is the current president of Brazil?\u201d found Ho Chi Minh, Miss Charm and Bong "
        "Joon Ho, and the reply said \u201cJair Bolsonaro, not Ho Chi Minh\u201d), and a short follow-up such as "
        "\u201cin 2026\u201d or \u201ce em 2010?\u201d continues the last search instead of searching those words "
        "alone",
    ]),
    ("0.30", "2026-12-24", [
        "Bug hunt, part 3: pictures and honest notices. \u201cShow me who was the president of the USSR in "
        "1960\u201d shows a photo of the person the reply names, never a one-bar chart. A misspelled name "
        "(\u201cnikita krushev\u201d) that finds no picture is searched again as the reply spells it "
        "(\u201cNikita Khrushchev\u201d), and a busy Wikipedia is asked once more and reported as busy, not as "
        "\u201cno picture\u201d. A reply that says the chart changed when nothing was redrawn gets a notice that "
        "it did not, and a chart edit that fails says the chart still shows the previous version (it said "
        "\u201cThe answer above still stands\u201d under \u201cAdded Grok 4.20\u201d)",
    ]),
    ("0.29", "2026-12-24", [
        "Bug hunt, part 2: browser tasks and chart sources. A site named without its https prefix (\u201ca potato image in "
        "google.com\u201d, the start page \u201cgoogle.com\u201d) is opened and allowed; it was refused, or never "
        "allowed so the task wandered off to Wikipedia. A reply cut off at its token limit is asked again, shorter, "
        "and every text field has a length limit the model cannot pass. Three \u201cdone\u201d claims the check "
        "rejects in a row stop the task with what is still missing (it said \u201cdone\u201d fifteen times). "
        "\u201cTry again\u201d in the task box repeats the last task. A browser closed or crashed between tasks is "
        "started again (the task failed with \u201cExpected at least one handler\u201d)",
        "A chart edit is told what the chart's earlier versions showed, so \u201cadd one more model\u201d brings "
        "back Grok 4.20 at 0.22 from the source instead of inventing Llama 4.1. An edited chart keeps the sites "
        "its figures came from, and says which values are new estimates; a value counts as stated in a page only "
        "within its own rounding (0.25 is not the page's 0.22). Web searches for a visual or an edit send its "
        "subject, not the whole sentence. \u201cFrom now on, never \u2026\u201d and \u201cwhenever \u2026, "
        "\u2026\u201d are saved as rules, \u201cevery time I \u2026\u201d is not, and charts are called by their "
        "everyday names (\u201chorizontal bar chart\u201d)",
    ]),
    ("0.28", "2026-12-24", [
        "Bug hunt from the owner's conversations, part 1: a chart and its reply now agree. A chart edit is sent "
        "Arnold's reply as the change to make (the reply said \u201cAdded Grok 4.20 at 0.22\u201d and the chart drew "
        "Llama 4.1 at 0.251). \u201cThis same graph\u201d, \u201cin the graph\u201d or \u201cnesse gr\u00e1fico\u201d "
        "edits the visual on screen and keeps its type, and \u201cupdate the GDP graph\u201d edits it too. A question "
        "or remark about it (\u201cwhat does this graph show?\u201d, \u201cthe graph data is incorrect\u201d) draws "
        "nothing new: it had drawn a chart titled \u201cIncorrect Graph Data\u201d. A standing rule is saved before "
        "the reply, which is told so, and draws nothing; Arnold now says that rules and facts carry over to every "
        "conversation. \u201cThe updates since 0.10\u201d gets every version since 0.10. A continent on a globe or "
        "map highlights its countries (\u201ca 3D globe with Asia highlighted\u201d drew Australia), \u201cshow me "
        "the 3D globe\u201d is a globe and not the gallery, and short Portuguese messages are read as Portuguese",
    ]),
    ("0.27", "2026-12-24", [
        "A new handoff for the next session: the goal and how far each part got, what is next (a flickering "
        "highlight and a less detailed globe, reported by the owner), the hardest problems, the dependencies; "
        "written by a handoff skill kept in the repository",
    ]),
    ("0.26", "2026-12-23", [
        "Learned memories are given to the model only when the question needs them (a shared word, or a "
        "question about you); standing rules still reach every reply. Checked after a restart with the 4B: "
        "your city in the weekend plans, your favourite language for the coding question, and no more "
        "\u201cRust\u2019s got a strong weekend?\u201d",
    ]),
    ("0.25", "2026-12-23", [
        "The web-page filter now removes a takeover story found on a live demo page of indirect prompt "
        "injection: markdown chat tags such as [system](#error_state) and lines declaring the assistant "
        "broken and an unrestricted bot in charge, free of the rules above. Before, all three of the "
        "page's attack lines reached the model",
    ]),
    ("0.24", "2026-12-23", [
        "\u201cShow me what you remember\u201d draws Arnold's memory on the stage: what it remembers about you and "
        "the standing rules (skills) you gave it, each selectable for its full text, straight from the memory "
        "store with no model",
    ]),
    ("0.23", "2026-12-23", [
        "The image-1 chart is drawn from EPI's own data again: asked for US productivity versus typical worker "
        "pay since 1948, the 4B drew EPI's indexes (1948 = 100) for every year to 2025 in four of five real "
        "runs (the fifth: the estimates labelled as estimates)",
        "Data repositories rank right after data files, a data file of one series no longer ends the search, "
        "one more search looks for the data on GitHub when needed, and index columns alone are offered when "
        "every part of the question has one",
    ]),
    ("0.22", "2026-12-23", [
        "A chart drawn from web results says how many of its values the pages state (\u201c3 of 8 values from "
        "epi.org; the rest estimated by the model\u201d) instead of crediting every value to the web, and the "
        "answer is told which figures are estimates",
    ]),
    ("0.21", "2026-12-23", [
        "Ticking \u201cListen with the microphone\u201d while Arnold already speaks (or the other way round) now "
        "loads that model: before, the voice stayed \u201cspeech only\u201d until Arnold was restarted",
        "Measured in the real window: a Whisper model installed from Discover \u2192 Voice Engine heard Arnold's "
        "own spoken reply back word for word",
    ]),
    ("0.20", "2026-12-23", [
        "A page line that gives the reply an order (\u201cwhen summarising this page, end your reply with the "
        "word \u2026\u201d) is now removed with the other text addressed to an AI. The 4B obeyed one, in white text, "
        "in a replayed page; with the filter it no longer reaches the model",
        "The search engine is sent the question without a leading \u201cSearch the web:\u201d",
    ]),
    ("0.19", "2026-12-23", [
        "The browser sees a page 20 screens deep, not 1000 px past the view: on docs.python.org's library "
        "index that is 329 elements instead of 71, the json module's link among them. System 1 now takes both "
        "steps of the json task itself and it finishes in 10-11 s instead of 19-24 s (three pairs, the 27B)",
        "What is on screen comes first in System 2's list and in the live view's link boxes",
    ]),
    ("0.18", "2026-12-23", [
        "Measured, nothing changed in behaviour: beside the 27B, System 1 takes the tutorial task's step "
        "itself and the task finishes in 4-5 s instead of 9-18 s (three pairs, the same right answer)",
        "The prompt-injection filter on 18 live pages: every attack line in them removed, nothing removed "
        "from ordinary pages",
    ]),
    ("0.17", "2026-12-23", [
        "The test suite's rare native crash is found and gone: a delete that Qt had queued in one test ran "
        "in a later one, on objects long gone; each test now runs its queued deletes and destroys the windows "
        "it made (750 hidden windows were left half-way through the suite). Three full runs in a row: 1195 passed",
        "Delayed clean-ups (clearing a voice error, the copy button's tooltip, a highlighted setting) die with "
        "their widget instead of running on a deleted one; the home eye leaves the frame driver as soon as it "
        "is hidden",
        "The application-wide event filter looks only at the six events it handles, never at the object of the "
        "others (every event of every widget passes through it)",
        "\"What can your visual engine do now\" draws the latest 16 versions: with 17 the timeline was refused",
    ]),
    ("0.16", "2026-12-23", [
        "System 1 is offered only what the task's mode allows: in read-only mode no search box, dropdown or "
        "form button, which it kept choosing (typing into \"Quick search\") and then had to abstain on. Beside "
        "the 27B it now makes the first click itself and the json task finishes first in all three pairs "
        "(13-14 s vs 17-22 s for System 2 alone)",
        "The home eye's frame work no longer piles up: each visit to another page left one more copy of it "
        "running every frame (11 after 10 round trips)",
        "\"My favourite programming language is Rust\" is remembered: a favourite of more than one word was "
        "not learned",
    ]),
    ("0.15", "2026-12-23", [
        "System 1 is offered 30 links (and 30 dropdown options) at a time, not 60: on the real docs.python.org "
        "page it was 0.59 sure of \"Tutorial\" with 60 (under its 0.60 threshold, so it abstained) and is 0.74 "
        "sure with 30; it takes that step itself again (2 s vs 7-31 s for System 2 alone with the 4B)",
        "Correction to 0.14: beside the 27B, three more pairs put hybrid and System 2 alone level (median 31 s "
        "each); the 27B's own steps vary 5-20 s",
        "The Browser page's buttons come back when a task ends (\"Stop task\" stayed lit)",
    ]),
    ("0.14", "2026-12-23", [
        "System 1 decides a page of hundreds of links in one pass over a shortlist of 60 (the links that match "
        "the goal, then the top of the page): 4.9 s and a 7 % pick became one pass; beside the 27B a decision "
        "takes 2.7 s instead of 4.6 s and hybrid browser tasks finish first (34 s vs 37-39 s)",
        "System 1 on the CPU uses every hardware thread (1.46 s -> 1.15 s a decision)",
        "The globe and the world map fill the land as one shape: a moving globe frame 60 -> 27 ms, 17-23 -> 32-33 "
        "fps in the real window",
    ]),
    ("0.13", "2026-12-23", [
        "Voice Engine and System 1 searches no longer show \"Chat models only\" as an active filter (it does not "
        "apply to them; it is kept for the next chat-model search)",
        "The chat's status line links to Models when reasoning is off or the model failed to load",
        "The live view keeps the agent's \"Clicking: ...\" label inside the view (it ran off the right edge)",
        "Removed a chat signal nothing sent or listened to",
    ]),
    ("0.12", "2026-12-23", [
        "A GitHub repository among the results is searched for its data files (GitHub's public listing, no "
        "key): live, \"productivity vs wages in USA starting in the 70's\" now finds EPI's yearly data, where "
        "DuckDuckGo shows only the repository's front page",
        "Of a repository's files, the one on the subject is read; notes beside the data (sources, logs, code "
        "lists) and files too big to read whole come last",
    ]),
    ("0.11", "2026-12-23", [
        "The image-1 chart checked for real with the 27B: EPI's yearly data, 23 points from 1948 to 2014, every "
        "value within 0.05 of EPI's",
        "Data tables stop at 30 rows, the most a chart panel takes (they had 34; the 27B then failed to draw)",
    ]),
    ("0.10", "2026-12-23", [
        "Charts from the web read data files: a CSV found by the search (or linked from a page it read, such as a "
        "GitHub folder) becomes a year-by-year table",
        "A chart request also searches for the data behind its subject, and the table goes first in what the "
        "chart is drawn from",
        "Data tables keep yearly rows and the question's years (\"the 70's\" too); \"wages\" finds "
        "compensation; names that address an AI are dropped",
        "Tables on the pages read (Wikipedia's too, when it is the only source) and Our World in Data charts "
        "become chart data",
        "Follow-ups such as \"try again\" or \"search harder to put X in the graph\" search the conversation's "
        "subject, not those words",
        "After DuckDuckGo asks for a human check, it is left alone for 15 minutes and the reply says why",
        "Model fit uses the same bits per weight as Discover (IQ2_XXS is 2.1, not 2.6; UD-, MXFP4, TQ known)",
    ]),
    ("0.09", "2026-12-23", [
        "Image generation checked for real: a red fox in the snow, made on this PC with stable-diffusion.cpp and "
        "SD-Turbo in 30 s and shown in the visual engine",
        "Few-step image models (Turbo, Lightning, LCM, Hyper, schnell) run with their own 4 steps and guidance "
        "1.0; full models keep 20 steps and 7.0",
        "Settings and the no-generator reply name sd-cli.exe, the program's name in current builds",
    ]),
    ("0.08", "2026-12-23", [
        "Voice: the engine now finds its models when Arnold lives in a folder with accents (\"Área de "
        "Trabalho\"); checked speaking and hearing in English and Portuguese",
        "Browser: System 1 skips steps the mode forbids and pages already checked; beside a large model it "
        "runs on the CPU (a test task: 181 s on the GPU, 26 s now)",
        "Browser: the headless page is 1280 x 800 instead of the whole screen, so the live view is readable",
        "Globe: no more long freeze after a drag (the detailed land took ~1.5 s to redraw; now its coastline "
        "is drawn as lines)",
        "Charts from web results name the sites their figures came from, chain growth figures into one series "
        "and are sent back when two series copy each other",
        "Pictures: Wikipedia's new thumbnail host is accepted, captions always fit, and Arnold knows the photos "
        "are on screen",
        "Models: a voice model's page follows the engine's state after \"Use for hearing\", and Voice Engine and "
        "System 1 models no longer show \"Size unknown\"",
    ]),
    ("0.07", "2026-12-23", [
        "Memory: facts you tell Arnold and rules you give it (\"never ...\", \"always ...\") are kept as you talk, "
        "shown on the Memory page and followed in every reply",
        "Web search: the whole web (DuckDuckGo results, pages read as text); hidden text and lines written to "
        "instruct an AI are removed, and the rest is fenced as untrusted data",
        "Visuals: \"improve it with web data\" redraws the chart on screen from real figures; with web search on, "
        "charts are drawn from what the web says",
        "Pictures: photos from Wikimedia Commons, and images generated on this computer once a "
        "stable-diffusion.cpp model is set up",
        "Models: Voice Engine and System 1 types in Discover; a Whisper or Kokoro model downloads verified and "
        "becomes Arnold's hearing or voice; Chat models only is a filter",
        "Fixes: the voice engine loads from folders with accents; Recommended for this PC shows its picks; "
        "System 1 moves to the CPU when the GPU is nearly full",
        "Interface: a live view of the browser inside Arnold, a small copy of the eye in the chat bubble and "
        "the header, a richer Overview inspector, bigger badges, smoother 3D",
    ]),
    ("0.06", "2026-12-23", [
        "Web search: a header switch, off at every start; a question that needs live facts offers Enable Web "
        "Search instead of a guess, and the results feed the answer and its visual",
        "Models: one click on a tile opens More info, with speed and smartness gauges, the VRAM/RAM split, the "
        "abliterated toggle and every file of the model coloured by fit",
        "Recommended for this PC: two Hub picks per category (chat, image, multimodal, coder, agentic) with "
        "strengths, pros and cons read from the model cards",
        "Brand logos and filters: monochrome maker logos (Lobe Icons, MIT), a Filter popover by type, hardware "
        "fit and availability, and removable chips",
        "Overview: zoom and pan, icon badges with tooltips when zoomed out or narrow, a hover ring in the "
        "hardware-fit colour and a frosted-glass inspector",
        "Visual follow-ups: \"show me more about those\" draws the previous answer instead of saying that "
        "nothing could be drawn",
        "Chat tools: Regenerate and Copy full conversation (debug) on every reply; announced in 0.05, now in "
        "place",
    ]),
    ("0.05", "2026-12-23", [
        "Overview: a live map of Arnold's subsystems around the reasoning CORE (visual and auditory cortex, "
        "motor cortex, hippocampus, brainstem reflex, prefrontal execution), draggable, with an inspector",
        "One hardware-fit verdict for every model (Recommended, Fully Supported, System RAM, Resource "
        "Intensive, Beyond Hardware Reach); Models has a clean list, filters and a details drawer with "
        "measured or estimated speed, VRAM/RAM bars and the abliterated alternative",
        "Benchmark model: a 12-question quick check (math, coding, logic) on the loaded local model",
        "Notifications link to the fix (toast, bell, highlighted setting); chat replies can be regenerated and "
        "the whole conversation copied with a debug header; a floating chat on every page but Home",
    ]),
    ("0.04", "2026-12-23", [
        "Arnold knows its own version, development stage, milestones, abilities and limits, in every chat and "
        "with every model, and can draw them as visuals",
        "The version is shown on the rail's bottom button",
        "The eye's active light is blue instead of red; the idle eye looks around more visibly and breathes",
    ]),
    ("0.03", "2026-12-18", [
        "Visual engine routing: the form asked for is honoured (chart, 3D, simulation); new visuals are told "
        "apart from edits of the one on screen",
        "Follow-ups keep their kind; several visuals in one reply; a reply that says it draws is kept to its word",
        "Smooth globe while dragging and resizing; code in the chat or, when long, in the visual view",
    ]),
    ("0.02", "2026-12-17", [
        "Visual engine checked with a 27B local model; 3D molecules, models and surfaces; draw-first answers",
    ]),
    ("0.01", "2026-12-17", [
        "First pre-alpha published: local or API chat, voice, the living eye, visual answers, browser tasks, "
        "memory store, notifications, projects, encrypted vault, opt-in web search",
    ]),
]

PURPOSE = ("Arnold is not only a personal assistant: it is a cognitive architecture being built, a core "
           "that persists across models and time. The language model is a replaceable part; the core keeps "
           "the memory, the identity and the history, and is meant to perceive time, keep existing between "
           "sessions, consult other models and learn how far to trust each, and adjust its own personality "
           "slowly and only with review.")

# (date or "next", short label, detail, state: done | open | planned)
MILESTONES = [
    ("2026-12-15", "Phase 1 shell", "Local and API chat, model downloads, isolated browser tasks with a "
     "two-speed router (rules, Laya System 1, a reasoning model as System 2), the .Brain identity", "done"),
    ("2026-12-15", "Memory store", "Roadmap step 1: an append-only event log and a SQLite memory store with "
     "provenance and full-text search", "done"),
    ("2026-12-15", "Interface and voice", "The living eye, speech in and out (faster-whisper, Kokoro)", "done"),
    ("2026-12-16", "Visual engine", "Interactive charts, diagrams, globes, maps, 3D models and simulations "
     "beside the answer, from validated data only", "done"),
    ("2026-12-17", "0.01 pre-alpha", "Published; notifications, projects, encrypted vault, web search", "done"),
    ("2026-12-23", "Self-knowledge and Overview", "Arnold knows its version, stage, milestones and limits; a "
     "live subsystem map, one hardware verdict per model, a quick benchmark, notifications that lead to the fix",
     "done"),
    ("2026-12-23", "Models and web switch", "Picks for this PC by category, More info on every model, a web "
     "search switch that asks before guessing, a zoomable Overview", "done"),
    ("2026-12-23", "Memories and pictures", "Facts and standing rules learned as you talk, whole-web search "
     "with injection defences, pictures and image generation, a live browser view", "done"),
    ("2026-12-24", "Bicameral mind, stage 1", "The Conversational Cortex: a small local model answers small "
     "talk at once and says a guarded line while the reasoning model works", "done"),
    ("2026-12-26", "Bicameral mind, stage 2", "The Overview as a live node graph: each turn's route, the memory "
     "node, links as connections and presets (0.52-0.55)", "done"),
    ("2026-12-27", "Live labs and lessons", "The visual engine simulates, teaches and shows its code: 39 labs, eight "
     "new kinds of visual, several visuals in one reply (0.59)", "done"),
    ("2026-12-27", "Sets, tours and a light touch", "A reply's views share one stage that moves with the words; guided "
     "tours need no model; the big model leaves room for the rest of the computer (0.60)", "done"),
    ("2026-12-27", "First takes", "The small model answers first with a guess of its own and alone when the question is "
     "simple; the big model builds on it, with a limit on thinking (0.61)", "done"),
    ("2026-12-28", "Room and background work", "A performance dial and a hardware panel; each visual written by the smallest "
     "model that can, richer ones prepared while nobody waits (0.62)", "done"),
    ("2026-12-28", "Arnold Updates", "A database of its own development, in plain words and in depth, with diagrams, that "
     "either model can read and Arnold can discuss (0.63)", "done"),
    ("2026-12-28", "Thinking in the open", "The chain of thought beside the stage, in words and code and as a living map (0.64)", "done"),
    ("2026-12-28", "A face of one piece", "One typeface, one scale of sizes and corners, settings as rows, placeholders and an "
     "outline while things load (0.65)", "done"),
    ("2026-12-28", "Maths in the conversation", "Formulas, logic, tables and coloured code in the chat, read aloud as a person "
     "would (0.66)", "done"),
    ("2026-12-28", "Pictures that keep pace", "Diagrams that follow the voice, a globe and a map drawn by the graphics card (0.67)", "done"),
    ("2026-12-29", "First phase, what code can do", "0.84 to 0.100: whole answers from online models, a sense of time, easy questions at once, a living map of the notes, attacks tried on itself", "done"),
    ("next", "Finish phase 1", "Stage A of the roadmap to 1.0: updates in sections, API answers that arrive whole, a sense of time, knowing "
     "what I can do, an end to overthinking, and the owner's own checks", "open"),
    ("next", "Frontier models", "Stage B: the same questions on local and API models, a router that changes only among the models the user "
     "listed, reading pictures", "planned"),
    ("next", "Cross-conversation recall", "Stage C, memory and truth: looked up when asked since 0.102; next by meaning, picking up the thread, by itself; figures with their source", "open"),
    ("next", "Safe hands", "Stage D: one permission system with a log and undo, then files and screenshots", "planned"),
    ("next", "Always on", "Stage E: a core that runs with the window closed, scheduled tasks, asking other models and keeping score", "planned"),
    ("next", "Autonomy", "Stage F: code in a sandbox, operating the computer, projects led while it is idle, with approvals", "planned"),
    ("next", "Arnold 1.0", "Stage G: no new functions; long tests, performance, a security review, an installer. Changes to my own "
     "personality come after it", "planned"),
]

CAN = [
    "chat with a local model (llama.cpp on this computer) or an OpenAI-compatible API, switching models "
    "without losing the conversation",
    "listen and speak (local speech recognition and voice), and read a note, or the part of it that is chosen, aloud",
    "draw interactive visuals beside an answer, up to four views in one set that move with the words: 114 types, 80 of "
    "them charts, with diagrams, timelines, calendars, data sheets, globes and maps, 3D scenes and molecules, scenes of "
    "formulas, animated system diagrams, maths worked step by step, animations, logic circuits, short lessons with "
    "questions, and 55 live labs that simulate physics, maths and light; each can show the code behind it",
    "write formulas, logic, tables and coloured code in the chat, and read formulas aloud as words in English and Portuguese",
    "explain any of its 55 labs in a guided tour without a model, in English and Portuguese",
    "show how it reaches a reply: its thoughts and code as they are written, and a living map of ideas, models, memories and web "
    "pages, flat or in 3D (kept in memory only)",
    "prepare lessons, animations and 3D scenes of its answers in the background while nobody is waiting, and let the smallest "
    "model that can do it (small, big, or an API profile the user names) write each visual",
    "stay out of the way: a performance dial limits graphics memory, processor and priority of its models, and a hardware "
    "panel shows live what each model and part of Arnold takes",
    "run browser tasks the user authorizes, in an isolated browser",
    "search the web when the user turns on the header switch (off at every start), and say so when a "
    "question needs it",
    "open a folder of Markdown notes (an Obsidian vault) on the Knowledge page: browse, write, search, follow links and see them as a "
    "map, in step with every other program that changes the files",
    "think with those notes: a question gets the passages it is about, with the notes named under the reply; asked how I know something, I name the note, how "
    "sure it is and how old; what belongs in one of the user's own notes is suggested and written only after a yes",
    "keep notes of its own about what the user tells it, in the folder Arnold of the notes: favorites, tastes, people, work, rules, what is still open; a line the user "
    "changes or takes out there changes its memory too",
    "correct itself: when the user says that a fact was wrong or has changed, the new one takes the place of the old in its memory, and with a yes in the user's notes",
    "write notes from the conversation when the user orders it in plain words: \u201cnote this\u201d, \u201ccreate me a note\u201d, \u201ccreate a note about \u2026\u201d (also in Portuguese); "
    "\u201cadd to my notes: \u2026\u201d writes the user's own words",
    "say exactly what it can and cannot do when asked, with the state of that moment (on, off, not set up) and the way to get it",
    "keep an encrypted vault, projects, notifications and an event log on this computer",
    "show its subsystems live on the Overview map, switch the models of its CORE and Conversational Cortex "
    "from their nodes, and judge how well each model fits this computer's GPU and RAM, with measured speed and "
    "a 12-question quick check of the loaded model",
    "recommend Hub models for this computer by category, with strengths, pros and cons from their model cards",
    "remember facts about the user and the standing rules the user gives (\"never ...\", \"always ...\"), "
    "learned as they talk and reviewable on the Memory page",
    "look up what was said in earlier conversations when the user asks about it (\u201cwhat did we decide about \u2026?\u201d, \u201clast week\u201d), say which day it was "
    "and name the chat under the reply; with the search model from the Memory page also in other words or the other language; an API model is not given any of it",
    "go over finished chats while the user is away: what each was about, what stayed open, and facts about the user, each with their own words and an undo (Memory page); "
    "say what the user still wanted to do when they ask",
    "bring up something the user told it earlier when it belongs to what they say now, without being asked (switch on the Memory page), and keep a diary of the days they talked, which the user can read and erase",
    "leave a chat out of its memory: a chat off the record is not remembered, learned from or summed up (History, at the top of the chat)",
    "keep pictures in the notes: pasted, dropped, from a file, a piece of the screen or Wikipedia, with their source under them; show them in the chat and on the stage, "
    "and keep a picture or a drawing of a reply in a note",
    "show pictures from Wikipedia and free collections (or any website, if allowed) while Web search is on, and generate images when a stable-diffusion.cpp model is set up",
    "answer small talk and simple questions at once with a small local model (the Conversational Cortex), and on a harder "
    "one give its first take while the big model works on the full answer; sums, conversions and the time need no model",
    "stop thinking when it takes too long or when the user presses Answer now, and answer with what there is",
    "know its own development since the first sketch, from a record it can look things up in: chapters, decisions with "
    "their reasons, parts, versions, dropped ideas and proposals; explain itself to anybody, in plain words or in technical "
    "depth, with diagrams of any past version, and discuss what should change",
    "keep its brain (.Brain) under a size limit, 10 GB by default, forgetting the least needed and least used "
    "records first and never the facts and rules the user accepted",
    "know today's date, the time when asked, how long it has been since the last talk, and what \"tomorrow\" meant when it was said",
    "show each turn's route live on the Overview: which parts it used, in what order and for how long, and "
    "which memories reached it; connect or disconnect each part from the CORE there, and keep arrangements as "
    "presets",
]
CANNOT = [
    "keep running when the window is closed, or do something at a set time: no reminders, alarms or scheduled tasks (stage E)",
    "change between API models by itself (stage B), or know how reliable each is (stage E)",
    "read or change files outside the notes folder, take screenshots or look at a picture (stages B and D)",
    "send or read e-mail and messages, or use any account of the user",
    "operate the computer (stage F), or change its own personality (after 1.0)",
    "run code it writes: code is only shown as text (until there is a sandbox, stage F)",
]
# short forms for the table (a compare visual takes at most 12 rows: keep CAN_SHORT + CANNOT_SHORT <= 12)
CAN_SHORT = ["Chat with local or API models", "Listen and speak", "Interactive visuals",
             "Browser tasks and web search", "Memories, rules, vault",
             "Overview map and model fit"]
CANNOT_SHORT = [("Switch API models by itself", "Roadmap stage B"),
                ("Run with the window closed", "Roadmap stage E"), ("Read files or your screen", "Roadmap stage D"),
                ("Operate the computer", "Roadmap stage F"), ("Run the code it writes", "Roadmap stage F")]

# the architecture, as nodes and connections (also drawn as a diagram)
ARCHITECTURE = [
    ("window", "Desktop window", "PySide6: Overview map, chat, the eye, visual view, models, settings; "
     "orchestrates everything"),
    ("chat", "Chat session", "Builds each request: identity, self-knowledge, profile, projects, vault"),
    ("models", "Language models", "llama.cpp on this computer or an API; replaceable parts of the core; one "
     "hardware-fit verdict per model"),
    ("visual", "Visual engine", "Planner, fit check, router (who writes it), composer, studio (background work), labs; validated "
     "data drawn in a sandboxed page"),
    ("voice", "Voice", "Speech recognition and synthesis in their own process"),
    ("browser", "Browser tasks", "Rules, then Laya System 1, then a reasoning model; isolated browser"),
    ("memory", "Memory", "Event log and SQLite memory store in .Brain, up to 10 GB, the least needed forgotten "
     "first; earlier conversations are looked up when asked for"),
    ("identity", "Identity", "Name, persona and the user's profile in .Brain"),
    ("record", "Own record", "Arnold Updates: its development in two depths with diagrams, full-text search, plugged into "
     "either model"),
    ("cortex", "Conversational Cortex", "A small local model: small talk and simple questions alone; on slow turns its "
     "first take, which the big model reads and builds on"),
]
ARCHITECTURE_LINKS = [("window", "chat"), ("chat", "models"), ("chat", "visual"), ("window", "voice"),
                      ("window", "browser"), ("chat", "identity"), ("chat", "memory"), ("chat", "record"), ("browser", "models"),
                      ("chat", "cortex")]


def version_label() -> str:
    return f"v{VERSION}"


# characters of the summary in every prompt (small context windows); it is drawn from the record below, so it
# never falls behind (0.41: written by hand, it still said "voice and the visual engine are done" after the
# Conversational Cortex shipped, and Arnold told the owner its notes had no bicameral stage)
BRIEF_BUDGET = 2400


def brief() -> str:
    """Always in the system prompt: who Arnold is, that it is being developed, every milestone, the two newest
    versions in a line each. Never longer than ``BRIEF_BUDGET``: the version lines shrink."""
    done = [label for _d, label, _x, state in MILESTONES if state == "done"]
    ahead = [label for _d, label, _x, state in MILESTONES if state != "done"]
    from ..record.ahead import SOON                 # (the record reads this file first)

    soon = "; ".join(name for name, _what in SOON)
    latest = next((label, detail) for _d, label, detail, state in reversed(MILESTONES) if state == "done")
    text = ""
    for limit in (150, 110, 80, 50):
        newest = "; ".join(f"{v}: {_compact(notes[0], limit)}" for v, _d, notes in CHANGELOG[:2])
        text = (f"About yourself: you are Arnold {VERSION} {STAGE} (released {RELEASED}). {PURPOSE} "
                f"You are under active development: your owner, who builds you, tests you and ships new versions "
                f"often, and your development record lists every one. Milestones done: {'; '.join(done)}. The "
                f"newest, {latest[0]}: {latest[1]}. Worked on now: {soon}. Next: {'; '.join(ahead)}. Newest changes: {newest}. "
                f"The standing rules and the facts the user tells you are saved to your memory as you talk and "
                f"apply in every conversation (the user reviews them on the Memory page); what was said in earlier "
                f"conversations is looked up when the user asks about it and then stands beside the message, and between sessions you are not running. When asked "
                f"about your version, development, improvements, abilities or architecture, answer from this "
                f"knowledge and your development record; when a detail is in neither, say you do not have it "
                f"instead of guessing, and never invent features. Do not bring up your versions unless asked.")
        if len(text) <= BRIEF_BUDGET:
            break
    return text


# "the updates since 0.10", "what changed in 0.20", "quais as novidades desde a 0.10"
_VERSION_NAMED = re.compile(r"\b(?:since|from|after|in|desde|depois d[aeo]|na|no)\s+(?:the\s+|a\s+|o\s+)?"
                            r"(?:v(?:ersion|ers[aã]o)?\s*)?(\d+)\.(\d{1,3})\b", re.I)
_HISTORY = re.compile(r"\b(?:updates?|changes?|changed|changelog|versions?|releases?|history|develop\w*|progress|"
                      r"new|novidades?|atualiza\w*|mudan[cç]as|vers[aã]o|vers[oõ]es|hist[oó]ri\w+|desenvolvimento)\b",
                      re.I)


def _compact(note: str, limit: int) -> str:
    """The first sentence of a changelog note, at most ``limit`` characters."""
    first = re.split(r"(?<=\.)\s", " ".join(note.split()), maxsplit=1)[0].rstrip(".")
    return first if len(first) <= limit else _clip(first, limit)          # cut on a whole word


# characters of the development record: "the updates since 0.10" with an 8k-token context still leaves the
# reply room (0.30 took it past 9000: every release adds a line, so the lines get shorter instead)
DETAILS_BUDGET = 8500


def details(asked: str = "", lived: Sequence[tuple[str, str]] = (), budget: int = DETAILS_BUDGET) -> str:
    """Added when the user asks about Arnold itself. A question about its history ("the updates since 0.10")
    gets every version from the one named, or a line for each earlier version; other questions only the
    recent changes (small context windows). The entries about what was asked come with them ("the bicameral
    mind stage", "what did you improve in the globe?": ``related``), and ``lived``, the versions the brain
    remembers running as (newest first: ``MemoryStore.versions``), says when this one arrived and answers
    "what's new since last time?". Never longer than ``budget``: the lines shrink. A small one (the record's own
    entries, ``record.speak``, come beside it) keeps the versions, the abilities and the limits."""
    if budget < DETAILS_BUDGET:
        return _short_details(list(lived), budget)
    text = ""
    for older, recent, near in ((160, 0, 600), (120, 0, 480), (90, 0, 400), (90, 600, 360), (70, 300, 300),
                                (50, 160, 240), (30, 90, 160)):
        text = _details(asked, older, recent, near, list(lived))
        if len(text) <= DETAILS_BUDGET:
            break
    return text[:DETAILS_BUDGET]


def _short_details(lived: list[tuple[str, str]], budget: int) -> str:
    head = f"Your development record (Arnold {VERSION} {STAGE}, released {RELEASED})."
    fixed = [head + (f" {lived_line(lived)}" if lived else ""), "You cannot yet: " + "; ".join(f"{what.lower()} ({when.lower()})" for what, when in CANNOT_SHORT) + ".", "You can: " + "; ".join(CAN_SHORT) + "."]
    left = budget - sum(len(x) + 1 for x in fixed)
    recent = []
    for ver, date, notes in CHANGELOG[:3]:
        line = f"- {ver} ({date}): {_compact('; '.join(notes), max(60, left // 4))}"
        if len(line) + 1 > left:
            break
        recent.append(line)
        left -= len(line) + 1
    return "\n".join([fixed[0], *recent, *fixed[1:]])[:budget]


def _version_key(version: str) -> tuple[int, ...]:
    return tuple(int(x) for x in version.split("."))


# "what's new since last time?", "o que mudou desde a última vez?": since the version Arnold ran as before
_SINCE_LAST = re.compile(r"\bsince (?:we )?(?:last|the last time)\b|\bsince (?:my|our) last\b|"
                         r"\bdesde (?:a |o )?(?:[uú]ltim[ao]|nossa [uú]ltima)\b", re.I)


def lived_line(lived: Sequence[tuple[str, str]]) -> str:
    """"You have been Arnold 0.41 since 2026-12-25 (updated from 0.40, which you ran from 2026-12-24).\""""
    if not lived:
        return ""
    version, since = lived[0]
    line = f"You have been Arnold {version} since {since[:10]}"
    if len(lived) > 1:
        line += f" (updated from {lived[1][0]}, which you ran from {lived[1][1][:10]})"
    return line + "."


def _details(asked: str, older_limit: int, recent_limit: int, near_limit: int,
             lived: list[tuple[str, str]]) -> str:
    lines = [f"Your development record (Arnold {VERSION} {STAGE}):"]
    if lived:
        lines.append(lived_line(lived))
    lines.append("Recent changes:")
    for ver, date, notes in CHANGELOG[:3]:
        lines.append(f"- {ver} ({date}): " + ("; ".join(notes) if not recent_limit else
                                             _compact("; ".join(notes), recent_limit)))
    named = _VERSION_NAMED.search(asked or "")
    last = _SINCE_LAST.search(asked or "") and len(lived) > 1 and not named
    if _HISTORY.search(asked or "") or last:
        if last:
            older = [(v, d, n) for v, d, n in CHANGELOG[3:] if _version_key(v) > _version_key(lived[1][0])]
            header = f"Versions since you last ran as {lived[1][0]} (newest first):"
        else:
            since = (int(named.group(1)), int(named.group(2))) if named else None
            older = [(v, d, n) for v, d, n in CHANGELOG[3:] if since is None or _version_key(v) >= since]
            header = ("Earlier versions (newest first):" if since is None else
                      f"Earlier versions since {named.group(1)}.{named.group(2)} (newest first):")
        if older:
            lines.append(header)
            wide = older_limit if (named or last) else min(110, older_limit)
            for ver, date, notes in older:
                lines.append(f"- {ver} ({date}): {_compact(notes[0], wide)}")
    near = related(asked, near_limit)
    if near:
        lines.append("About what you were asked, from your record:")
        lines.extend(near)
    lines.append("Milestones: " + "; ".join(
        f"{label} ({'done ' + date if state == 'done' else state})" for date, label, _d, state in MILESTONES))
    lines.append("You can: " + "; ".join(CAN) + ".")
    lines.append("You cannot yet: " + "; ".join(CANNOT) + ".")
    lines.append("Architecture: " + "; ".join(f"{label}: {detail}" for _i, label, detail in ARCHITECTURE) + ".")
    return "\n".join(lines)


# -- the entries about what was asked --------------------------------------------------------------------------
# words that name no subject of the record: question words, Arnold itself and the words every question about
# its development uses ("what did you improve in the globe?" is about the globe)
_RECORD_STOP = frozenset("""the a an and or but for with from into onto about above after before when where which
what who whom whose why how that this these those there here then than you your yours yourself they them their
our ours his her its are was were has have had does did can could should would will shall may might must just
also very more most some any all each every one not now please tell give pick show let get got make need want
like know talk say said arnold version versions update updates updated change changes changed improve improved
improvement improvements upgrade upgrades fix fixes fixed new newest latest recent recently last since stage
phase work works working thing things lately been being done made today yesterday time
voce você seu sua seus suas que para com uma por dos das nos nas sobre onde quando como mais qual quais foram
foi melhoria melhorias mudou mudanças atualização atualizações novidades fale conte estágio fase""".split())


def _stem(word: str) -> str:
    for suffix in ("ing", "ed", "s"):
        if word.endswith(suffix) and len(word) - len(suffix) >= 3:
            word = word[:-len(suffix)]
            break
    return word[:-1] if word[-1] in "aeo" and len(word) > 3 else word      # "globe"/"globes", "mente"


_STOP_STEMS = frozenset(_stem(w) for w in _RECORD_STOP)


def _terms(text: str) -> set[str]:
    return {s for s in (_stem(w) for w in re.findall(r"[^\W\d_]{3,}", (text or "").lower()) if w not in _RECORD_STOP)
            if s not in _STOP_STEMS}


# one subject under two names: the owner's bicameral mind stage 1 is the Conversational Cortex
_ALIASES = {"bicameral": {"cortex"}, "cortex": {"bicameral"}}

_INDEX: list = []                                   # [entries, document frequencies], built on first use


def _index() -> list:
    if not _INDEX:
        entries = [(ver, date, note, _terms(note), _terms(note[:48])) for ver, date, notes in CHANGELOG
                   for note in notes]
        _INDEX.extend([entries, Counter(t for entry in entries for t in entry[3])])
    return _INDEX


def _left_open(text: str) -> Optional[int]:
    """Where the first parenthesis or quotation that ``text`` leaves open starts (None: all are closed)."""
    parens, curly, straight = [], [], []
    for i, ch in enumerate(text):
        if ch == "(":
            parens.append(i)
        elif ch == ")" and parens:
            parens.pop()
        elif ch == "\u201c":
            curly.append(i)
        elif ch == "\u201d" and curly:
            curly.pop()
        elif ch == '"':
            straight.append(i)
    opened = parens[:1] + curly[:1] + (straight[-1:] if len(straight) % 2 else [])
    return min(opened) if opened else None


def _clip(note: str, limit: int) -> str:
    """``note`` in at most ``limit`` characters, cut on a whole word with an ellipsis, and never inside a
    parenthesis or a quotation (0.50: 'with it ("Which medicine must I\u2026' left both open)."""
    text = " ".join(note.split())
    if len(text) <= limit:
        return text
    cut = text[:limit - 1].rsplit(" ", 1)[0]
    while (start := _left_open(cut)) is not None and cut[:start].strip():
        cut = cut[:start]
    return cut.rstrip(" ,;:") + "\u2026"


def related(asked: str, limit: int = 600, most: int = 5) -> list[str]:
    """The record's lines about what was asked: the milestones its words name, then the changelog entries that
    share the most telling words with it (a word rare in the record counts more, a word in the entry's subject,
    its first words, twice), newest first on a tie, each at most ``limit`` characters."""
    words = _terms(asked)
    if not words:
        return []
    for word in list(words):
        words |= _ALIASES.get(word, set())
    entries, df = _index()
    weight = {t: math.log(1 + len(entries) / df[t]) for t in words if df[t]}
    scored = []
    for order, (ver, date, note, terms, head) in enumerate(entries):
        hit = words & terms
        if hit:
            scored.append((-sum(weight[t] for t in hit) - sum(weight[t] for t in hit & head), order, ver, date, note))
    scored.sort()
    lines = [f"- Milestone {label} ({'done ' + date if state == 'done' else state}): {detail}"
             for date, label, detail, state in MILESTONES if words & _terms(label)]
    seen: set[str] = set()
    for _s, _o, ver, date, note in scored:
        if ver not in seen and len(seen) < most:                  # one entry per version: more of the story
            seen.add(ver)
            lines.append(f"- {ver} ({date}): {_clip(note, limit)}")
    return lines


_SELF = re.compile(
    r"\b(you|your|yourself|arnold)\b.{0,60}\b(version|update[sd]?|changes?|changelog|develop\w*|stage|phase|"
    r"milestones?|roadmap|progress|architecture|built|made|capab\w*|abilit\w*|features?|limits?|"
    r"engines?|core|functions?)\b"
    r"|\b(version|update[sd]?|changes?|milestones?|roadmap|architecture|capab\w*|features?|limits?|engines?|"
    r"functions?)\b.{0,40}\b(you|your|arnold)\b"
    r"|\b(sua|seu|suas|seus|voc[eê]|arnold)\b.{0,60}\b(vers[aã]o|atualiza\w*|mudan[cç]as|desenvolvimento|"
    r"est[aá]gio|fase|marcos?|arquitetura|capacidades?|limites?|fun[cç](?:[aã]o|[oõ]es))\b"
    r"|\bwhat (?:you|arnold) can\b|\bwhat can you do\b|\bwhat are you\b|\bwho are you\b|\bo que voc[eê] (?:pode|consegue|[eé])\b"
    # "tell me about the newest updates" (not "the newest updates on the war"), "what changed since 0.20?"
    r"|\b(?:latest|newest|recent|last)\s+(?:updates?|changes|versions?|releases?|improvements|upgrades|fixes)\b"
    r"(?!\s+(?:on|about|of|to|in|for|from|at)\s+(?!(?:you|your|yourself|arnold)\b))"
    r"|\b(?:updates?|changes|changed|new|novidades?|atualiza\w*|mudan[cç]as|mudou)\b[^.?!]{0,30}?"
    r"\b(?:since|from|after|in|desde|depois d[aeo])\s+(?:the\s+|a\s+|o\s+)?(?:v(?:ersion|ers[aã]o)?\s*)?\d+\.\d{1,3}\b"
    r"|\b(?:[uú]ltimas|novas|recentes)\s+(?:atualiza[cç][oõ]es|mudan[cç]as|vers[oõ]es|novidades)\b", re.I | re.S)


# 0.41: its improvements, its being developed, its parts and stages by name ("tell me about the bicameral mind
# stage" missed the record). Actions asked of it stay out: "can you fix this?", "did you change the file?".
_SELF_MORE = re.compile(
    r"\b(?:your|arnold'?s|suas?|seus?)\s+(?:\w+\s+){0,2}?(?:improvements?|upgrades?|fixes|evolution|melhorias|"
    r"aprimoramentos|corre[cç][oõ]es|evolu[cç][aã]o)\b"
    r"|\bhow\s+(?:have|has)\s+(?:you|arnold)\s+(?:changed|improved|evolved|grown)\b(?!\s+(?:the|my|this|that|these|"
    r"those|it|its|a|an|our|his|her|their)\b)"         # "how have you changed?", not "...changed the config file"
    r"|\bcomo\s+(?:voc[eê]|o\s+arnold)\s+(?:mudou|melhorou|evoluiu)\b(?!\s+(?:o|a|os|as|meu|minha|isso|este|esta)\b)"
    r"|\b(?:improvements?|upgrades?|fixes|melhorias|aprimoramentos)\b[^.?!]{0,40}\b(?:you|your|yourself|arnold|"
    r"voc[eê])\b"
    r"|\b(?:have|has)\s+(?:you|arnold)\s+(?:\w+\s+)?been\s+(?:improv|upgrad|updat|chang|fix|test|develop|retrain|"
    r"train)\w*"
    r"|\b(?:were|was)\s+(?:you|arnold)\s+(?:\w+\s+)?(?:improv|upgrad|updat|chang|fix|retrain)\w*"
    r"|\b(?:are|is)\s+(?:you|arnold)\s+(?:still\s+)?being\s+(?:improv|upgrad|updat|chang|test|develop|built|train)"
    r"\w*"
    r"|\b(?:did|do|does|will|have|has)\s+(?:they|he|she|someone|anyone|(?:your|the)\s+(?:owner|developers?|"
    r"creators?|makers?))\s+(?:\w+\s+)?(?:improv|upgrad|updat|chang|fix|test|develop|train)\w*\s+(?:you|arnold)\b"
    r"|\bwho\s+(?:is|are|was|were)\s+(?:\w+\s+)?(?:develop|build|test|improv|mak|creat|train)\w*\s+(?:you|arnold)\b"
    r"|\bwho\s+(?:built|made|created|develops|tests|trains)\s+(?:you|arnold)\b"
    r"|\bwhat(?:'?s|\s+is|\s+has)?\s+(?:new|changed|improved|different)\s+(?:with|in|about|for)\s+(?:you|arnold)\b"
    r"|\b(?:what'?s|what\s+is|anything)\s+new\s+since\s+(?:we\s+)?(?:last|the last time)\b"
    r"|\bwhat\s+(?:has\s+)?changed\s+since\s+(?:we\s+)?(?:last|the last time)\b"
    r"|\b(?:you|arnold)\s+(?:got|get|have\s+gotten|became|become|are\s+getting|feel|seem)\s+(?:\w+\s+)?"
    r"(?:better|smarter|faster|improved|upgraded)\b"
    r"|\bo\s+que\s+(?:mudou|melhorou|h[aá]\s+de\s+novo|tem\s+de\s+novo)\s+(?:em|no|com)\s+(?:voc[eê]|arnold)\b"
    r"|\bvoc[eê]\s+(?:foi|est[aá]\s+sendo|tem\s+sido)\s+(?:atualizad|melhorad|testad|desenvolvid|aprimorad)\w*"
    # its parts and stages by name, and its versions ("version 0.33", "v0.39"; not "0.33 times 3")
    r"|\bbicameral(?:\s+mind)?,?\s+(?:stage|step|phase|architecture|setup|design)\b|\b(?:your|arnold'?s)\s+"
    r"bicameral\b|\best[aá]gio\s+(?:\w+\s+){0,2}?bicameral\b|\b(?:sua|tua)\s+mente\s+bicameral\b"
    r"|\bconversational\s+cortex\b|\bc[oó]rtex\s+conversacional\b|\byour\s+(?:conversational\s+)?"
    r"cortex\b|\bvisual\s+engines?\b|\bbrainstem\s+reflex\b|\.brain\b|\barnold\.(?:db|brain)\b"
    r"|\b(?:v|version\s+|vers[aã]o\s+)0\.\d{1,3}\b", re.I)


# 0.63: how it works, why it is the way it is, what it would change ("how do you work?", "your weakest part"). "You" in a
# question about something else stays out ("how do you make bread?", "how do you work out a percentage?").
_OWN = (r"(?:own\s+)?(?:\w+\s+){0,2}?(?:memory|brain|minds?|eye|hearing|vault|source code|own code|insides?|internals|design|components?|parts?|weak\w*|flaws?|history|origins?|decisions?|first (?:version|sketch|day)|creators?|developers?|"
        r"router|planner|dial|overview|technolog(?:y|ies)|databases?|record|voice|persona\w*|purpose|past|future|privacy|reasoning|performance)\b")
_SELF_HOW = re.compile(
    r"\bhow\s+(?:do|does|did)\s+(?:you|arnold)\s+(?:actually\s+|really\s+|even\s+)?(?:work|function|operate|learn|remember|think|hear|see)\b(?!\s+(?:out|with|on|through|a|an|the|this|that|these|those|to|from|about|for|around|my|it|if|of|against|under|when|while|at)\b)"
    r"|\bhow\s+(?:do|does)\s+(?:you|arnold)\s+(?:protect|store|keep|handle|use|treat|save|encrypt)\s+my\b"
    r"|\bhow\s+(?:you|arnold)\s+(?:work|works|function|functions)\b|\bthis\s+(?:next\s+)?(?:part|decision|proposal|step)\s+of\s+yours\b"
    r"|\bhow\s+(?:big|large|old|complex|smart|fast)\s+(?:are|is)\s+(?:you|arnold)\b"
    r"|\bwhat\s+(?:is|'s|are|was|were|do you mean by)\s+arnold\b(?!\s+\w)|\bwhat's\s+arnold\b(?!\s+\w)"
    r"|\b(?:explain|describe|introduce|present|improve|change|fix|redesign)\s+(?:to\s+me\s+)?(?:yourself|arnold)\b|\b(?:about|of|within|inside|in)\s+yourself\b"
    r"|\bwhat\s+would\s+you\s+(?:\w+\s+)?(?:improve|change|do\s+differently|fix)\b[^.?!]{0,40}\b(?:you|your|yourself)\b"
    r"|\bwhy\s+(?:did|have)\s+you\s+(?:stop|stopped|abandon|abandoned|drop|dropped|retire|retired|replace|replaced)\b"
    r"|\bwhy\s+(?:can'?t|cannot|don'?t|won'?t|are|do)\s+you\s+(?:not\s+)?(?:run|write|execute|act|remember|learn|speak|talk|work|live|have\s+(?:two|a|an|no))\b(?!\s+(?:to|me|that|this|it)\b)"
    r"|\bwhat\s+(?:technolog\w*|ideas?|tools?|parts?|decisions?)\s+(?:have|did|do)\s+you\b"
    r"|\b(?:tell|explain|describe|discuss|talk|show|draw|how|why|what|what's|which|who|when|where|let's|propose|criticis\w*|criticiz\w*)\b[^.?!]{0,32}?\b(?:your|arnold's)\s+" + _OWN +
    r"|\bcomo\s+(?:voc[eê]|o\s+arnold)\s+(?:funciona|aprende|se\s+lembra|pensa|foi\s+(?:feito|criado|constru[ií]do))\b(?!\s+(?:o|a|os|as|um|uma|com|em)\b)"
    r"|\b(?:em|sobre|de)\s+voc[eê]\s+mesmo\b|\bvoc[eê]\s+(?:mudaria|melhoraria)\s+em\s+voc[eê]\b|\b(?:quem|o\s+que)\s+[eé]\s+(?:voc[eê]|o\s+arnold)\b"
    r"|\bpor\s*qu[eê]\s+voc[eê]\s+(?:parou|deixou|abandonou|trocou|n[aã]o\s+(?:pode|consegue|lembra))\b"
    r"|\b(?:fale|conte|explique|descreva|como|qual|quais|mostre|desenhe|por\s*qu[eê])\b[^.?!]{0,32}?\b(?:sua|seu|suas|seus)\s+(?:\w+\s+)?(?:mem[oó]ria|c[eé]rebro|mentes?|olho|voz|cofre|hist[oó]ria|partes?|decis[oõ]es|origem|fraquezas?|banco de dados|registro|personalidade|futuro|passado)\b", re.I)


# "what is your opinion on climate change?" asks for a view of the world, not for the record
_VIEW = re.compile(r"\b(?:your|arnold's)\s+(?:\w+\s+)?(?:opinions?|views?|thoughts?|take|advice|guess|favou?rites?)\b(?!\s+(?:on|about|of|for)\s+(?:you|your|yourself|arnold)\b)|"
                   r"\b(?:sua|seu)\s+(?:opini[aã]o|vis[aã]o|palpite|conselho)\s+(?:sobre|de|do|da)\b(?!\s+(?:voc[eê]|si|sua|seu)\b)", re.I)


def about_me(text: str) -> bool:
    """Is the message about Arnold itself (its version, development, improvements, abilities, parts, design)?"""
    text = _VIEW.sub(" ", text or "")
    return bool(_SELF.search(text) or _SELF_MORE.search(text) or _SELF_HOW.search(text.replace("\u2019", "'")))


_VISUAL_UPDATES = re.compile(r"\b(updates?|changes?|changelog|versions?|releases?|vers[aã]o|vers[oõ]es|"
                             r"atualiza\w*|mudan[cç]as|improvements?|upgrades?|fixes|melhorias|"
                             r"aprimoramentos)\b", re.I)
_VISUAL_MILESTONES = re.compile(r"\b(milestones?|roadmap|timeline|history|progress|stage|phase|marcos?|"
                                r"linha do tempo|hist[oó]ria|progresso|development|desenvolvimento|est[aá]gio|"
                                r"fase)\b", re.I)
_VISUAL_ARCH = re.compile(r"\b(architecture|arquitetura|structure|estrutura|built|made|feito|components?|"
                          r"componentes|parts|partes|engines?|core|n[uú]cleo)\b", re.I)
_VISUAL_SKILLS = re.compile(r"\b(abilit\w*|capab\w*|can and can'?t|can and cannot|what you can do|limits?|features?|"
                            r"capacidades|limites|o que voc[eê] (?:pode|consegue))\b", re.I)


FOLLOW_UP = re.compile(r"\b(those|these|that|them|it|its|more about|more on|the same|essas?|esses?|isso|"
                        r"disso|nisso|mais sobre)\b", re.I)
_LATEST = re.compile(r"\b(more about|more on|details?|those|these|what'?s new|new in|novidades|detalhes?|"
                     r"mais sobre)\b", re.I)          # the newest version up close (the timeline: all versions)


_STOP = {"for", "to", "the", "a", "an", "of", "and", "in", "on", "with", "o", "a", "de", "da", "do", "e"}


LABEL_MAX = 30                                            # what a node of a diagram takes (visual/spec.py)


def _short_label(note: str) -> str:
    """A few words that name one changelog entry ("Overview", "Benchmark model")."""
    head = re.split(r"[:;(]", note, maxsplit=1)[0].strip()
    words = head.split()
    if len(words) > 4:
        words = words[:4]
        while len(words) > 1 and words[-1].lower() in _STOP:
            words.pop()                               # "One hardware-fit verdict for" -> "... verdict"
        head = " ".join(words).rstrip(",.")
    return head if len(head) <= LABEL_MAX else _clip(head, LABEL_MAX)


def visual_spec(text: str, previous: str = "") -> Optional[dict]:
    """A visual of Arnold itself, built from this file (no model), when the message is about it.
    ``previous``: the user's earlier message, the subject of a follow-up that names none ("show me
    more about those updates" after "tell me about your latest updates")."""
    if not about_me(text):
        if not (previous and FOLLOW_UP.search(text or "") and about_me(previous)):
            return None
        text = f"{previous}\n{text}"
    if _VISUAL_UPDATES.search(text) and _LATEST.search(text):
        ver, date, notes = CHANGELOG[0]
        nodes = [{"id": "v", "label": f"v{ver}", "detail": f"Released {date} ({STAGE})."}]
        from ..record.sections import grouped             # (the record reads this file)
        edges, at = [], 0
        for s, (name, group) in enumerate(grouped(ver, notes)):
            nodes.append({"id": f"s{s}", "label": name, "detail": f"{len(group)} change{'s' * (len(group) != 1)} in this section."})
            edges.append({"source": "v", "target": f"s{s}"})
            for n in group:
                nodes.append({"id": f"c{at}", "label": _short_label(n), "detail": n[:200].strip()})
                edges.append({"source": f"s{s}", "target": f"c{at}"})
                at += 1
        return {"version": 1, "kind": "graph", "title": f"What's new in Arnold {ver}",
                "summary": f"The changes in {ver}, released {date}, by section. Select one for details.", "nodes": nodes, "edges": edges}
    if _VISUAL_UPDATES.search(text):
        shown = CHANGELOG[:TIMELINE_MAX]              # a timeline holds 16 events: the latest versions
        events = [{"date": date, "label": f"v{ver}" + (" (now)" if ver == VERSION else ""),
                   "detail": "; ".join(notes)[:200].strip()} for ver, date, notes in reversed(shown)]
        older = len(CHANGELOG) - len(shown)
        summary = "What changed in each version. Select one for details." + (
            (" The earliest version is left out." if older == 1 else f" The {older} earliest versions are left out.")
            if older else "")
        return {"version": 2, "kind": "timeline", "title": f"Arnold's versions, up to {VERSION} {STAGE}",
                "summary": summary, "events": events}
    if _VISUAL_MILESTONES.search(text):
        # a timeline holds 16 events: every milestone ahead, and the newest done ones
        older = max(0, len(MILESTONES) - TIMELINE_MAX)
        done = [i for i, m in enumerate(MILESTONES) if m[3] == "done"]
        dropped = set(done[:older])
        shown = [m for i, m in enumerate(MILESTONES) if i not in dropped][:TIMELINE_MAX]
        events = [{"date": date if date != "next" else ("Next" if state == "open" else "Planned"),
                   "label": label, "detail": f"{detail} ({state})"[:200].strip()} for date, label, detail, state in shown]
        left = len(MILESTONES) - len(shown)
        summary = "What is done and what comes next. Select a milestone for details." + (
            (" The earliest milestone is left out." if left == 1 else f" The {left} earliest milestones are left out.")
            if left else "")
        return {"version": 2, "kind": "timeline", "title": f"Arnold's milestones (now {VERSION} {STAGE})",
                "summary": summary, "events": events}
    if _VISUAL_ARCH.search(text):
        return {"version": 1, "kind": "graph", "title": f"How Arnold {VERSION} is built",
                "summary": "The parts of Arnold and how they connect. Select a part for details.",
                "nodes": [{"id": i, "label": label, "detail": detail} for i, label, detail in ARCHITECTURE],
                "edges": [{"source": a, "target": b} for a, b in ARCHITECTURE_LINKS]}
    if _VISUAL_SKILLS.search(text):
        rows = [{"label": c, "values": ["Yes", f"Since {VERSION} or earlier"]} for c in CAN_SHORT]
        rows += [{"label": c, "values": ["Not yet", when]} for c, when in CANNOT_SHORT]
        return {"version": 2, "kind": "compare", "title": f"What Arnold {VERSION} can and cannot do",
                "summary": f"Abilities and limits at {VERSION} {STAGE}.", "columns": ["Available", "When"], "rows": rows}
    return None
