"""The same thing said in different words (0.104): what is told, what is ordered, what is asked about the owner. English and Portuguese."""
from __future__ import annotations

import pytest

from arnold.core import learn, meant
from arnold.knowledge import scribe
from arnold.knowledge import turn as knowledge_turn
from arnold.visual import planner

REMARKS = [
    "well, i like playing guitar, draughts and collecting old coins, and i like to draw",
    "My sister stays with me every August. She can't eat shellfish.",
    "I sold the car last month, so I go everywhere by bike now.",
    "my daughter loves to draw horses", "I used to play the guitar in a band", "I saw a great show about black holes last night",
    "we have two cats", "yesterday I took notes in class and it was boring", "my handwriting is awful, nobody can read the notes I make",
    "faz uns três meses que comecei a estudar violoncelo", "não como carne desde 2020", "minha filha começa na escola nova em fevereiro",
    "adoro desenhar quando estou cansado", "eu gosto de tocar violão", "ontem eu fui ao teatro com meu irmão",
]
ORDERS = [
    "draw a guitar string", "please draw a guitar string", "show me a black hole", "can you show me how a clock works?", "explain black holes",
    "I want to see a black hole", "I'd like you to draw a bridge", "let's draw a bridge", "desenha uma ponte", "me mostra um buraco negro",
    "quero ver uma ponte", "você pode desenhar uma ponte?", "what is a black hole?", "I don't see the diagram",
]


@pytest.mark.parametrize("text", REMARKS)
def test_a_remark_is_a_remark_however_it_is_said(text):
    assert meant.only_tells(text)
    assert meant.asked_for(text) == ""


@pytest.mark.parametrize("text", ORDERS)
def test_an_order_or_a_question_is_not_taken_for_a_remark(text):
    assert not meant.only_tells(text)
    assert meant.asked_for(text) == text


@pytest.mark.parametrize("text, order", [
    ("I love bridges. Draw one for me.", "Draw one for me."),
    ("My hobbies are draughts and pottery, can you explain how a string vibrates?", "can you explain how a string vibrates?"),
    ("Eu adoro pontes. Desenha uma ponte pênsil.", "Desenha uma ponte pênsil."),
])
def test_an_order_behind_a_remark_is_found(text, order):
    assert meant.asked_for(text) == order


def test_nothing_is_read_into_an_empty_message():
    assert meant.parts("") == () and not meant.only_tells("") and meant.asked_for("") == "" and not meant.about_owner("")


@pytest.mark.parametrize("text", REMARKS)
def test_nothing_is_drawn_for_a_remark(text):
    assert planner.decide(text, "auto").action == "none"


@pytest.mark.parametrize("text", ["draw a guitar string", "show me a black hole", "I love music. Please draw a guitar string."])
def test_an_order_still_gets_its_picture(text):
    assert planner.decide(text, "auto").action != "none"


@pytest.mark.parametrize("text", [
    "do you know if i have any pastimes?", "What do I do for fun?", "which instruments do I play?", "What's my boat called?", "which wood did I pick for the hull?",
    "how do I usually get around?", "what are my pets called?", "where's my ladder?", "what do I do for a living?", "remind me when my insurance ends",
    "que instrumento eu comecei a aprender?", "como se chama a minha filha?", "quais são os meus passatempos?", "qual o nome dos meus gatos?", "você sabe onde eu moro?",
])
def test_a_question_about_the_owner_is_seen(text):
    assert meant.about_owner(text)


@pytest.mark.parametrize("text", [
    "what is a good way to sharpen a chisel?", "how do I boil an egg?", "can I put aluminium in a microwave?", "What is the capital of Portugal?", "What should I wear today?",
    "Which painkiller can I take for a headache?", "can you explain gravity to me?", "I like chess", "como eu faço um bolo?", "o que devo vestir?", "qual é a capital da França?",
])
def test_a_question_for_anybody_is_not_about_the_owner(text):
    assert not meant.about_owner(text)


# -- notes: the same order in other words -----------------------------------------------------------------------------
@pytest.mark.parametrize("text, told", [
    ("my pastimes: guitar, draughts, old coins, and i like to draw. could you make a note of these?", ("guitar", "draughts", "draw", "coins")),
    ("The paint for the boat is Harbour Blue, two coats. Please write that down for me.", ("Harbour Blue", "two coats")),
    ("I water the tomatoes on Mondays and Thursdays. Could you keep a note of that?", ("Mondays", "Thursdays")),
    ("My locker is the third on the left, please note that down", ("third on the left",)),
    ("Meu dentista fica na rua de cima e só atende de manhã. Anota isso pra mim?", ("rua de cima", "manhã")),
    ("O seguro da casa vence em março, pode anotar isso?", ("seguro", "março")),
])
def test_a_note_order_keeps_what_the_message_told(text, told):
    assert scribe.wish(text) == ""
    assert all(word in scribe.told_with(text) for word in told)
    kept = scribe.material([{"role": "user", "content": text, "status": "ok"}])
    assert kept and all(word in kept[0]["content"] for word in told)


@pytest.mark.parametrize("text", [
    "I took notes in class today and it was boring", "my handwriting is awful, nobody can read the notes I make", "what is a good way to take notes?",
    "The boat is blue. What do you think? Can you take a note?", "ela tomou nota de tudo na aula",
])
def test_talk_about_notes_orders_none(text):
    assert scribe.wish(text) is None and scribe.told_with(text) == "" or scribe.wish(text) is None


@pytest.mark.parametrize("text, said", [
    ("note to self: the ladder is at the neighbour's", "the ladder is at the neighbour's"),
    ("make a note that the band saw needs a new blade", "the band saw needs a new blade"),
    ("can you make a quick note that the oven runs hot?", "the oven runs hot"),
    ("cria uma nota dizendo que o seguro da casa vence em março", "o seguro da casa vence em março"),
    ("por favor, faz uma nota que o forno esquenta demais", "o forno esquenta demais"),
])
def test_a_note_with_its_words_is_written_as_said(text, said):
    found = next((m for m in (p.match(text) for p in knowledge_turn._ADD) if m), None)
    assert found is not None and found["text"] == said


# -- facts: the same fact in other words --------------------------------------------------------------------------------
@pytest.mark.parametrize("text, has", [
    ("remember that I park the bike behind the shed", "bike behind the shed"), ("don't forget that I park the bike behind the shed", "bike behind the shed"),
    ("Please keep in mind that my knee hurts on stairs", "knee hurts"), ("well, my hobbies are draughts and pottery", "draughts and pottery"), ("I'm allergic to walnuts", "walnuts"),
    ("my boat is called Patience", "Patience"), ("by the way, my cat's name is Pixel", "Pixel"), ("não esqueça que eu guardo a bicicleta no galpão", "bicicleta"),
    ("meus passatempos são damas e cerâmica", "damas"), ("sou alérgico a nozes", "nozes"), ("minha filha se chama Clara", "Clara"),
])
def test_a_fact_is_learned_however_it_is_told(text, has):
    assert any(has in fact for fact in learn.extract(text)["facts"])


@pytest.mark.parametrize("text", ["I like how you explained that", "I like it", "what is my cat's name?", "gosto do jeito que você explica", "is my boat called Patience?"])
def test_talk_with_arnold_is_no_fact(text):
    assert not learn.extract(text)["facts"]


def test_a_question_that_shares_no_word_gets_all_the_facts_and_one_that_does_gets_its_own():
    facts = ["The user likes chess", "The user lives in Lisbon", "The user's boat is called Patience"]
    assert learn.relevant_facts(facts, "do I have hobbies?") == facts
    assert learn.relevant_facts(facts, "where do I live again?") == [facts[1]]
    assert learn.relevant_facts(facts, "what is the capital of Peru?") == []


@pytest.mark.parametrize("text, own", [("remind me how photosynthesis works", False), ("me lembre como funciona a infla\u00e7\u00e3o", False), ("remind me what my boat is called", True), ("me lembra qual \u00e9 o nome do meu barco", True),
                                       ("remind me what we chose", True), ("do you remember me?", True)])
def test_who_is_told_is_not_who_it_is_about(text, own):
    assert meant.about_owner(text) is own


@pytest.mark.parametrize("text", ["Can you translate this for me?\nI live in Rome and I like stamps.", "Please correct my English. I am a pilot and I like flying.", "Fix the grammar: my name is Greta", "traduz isso pra mim: eu moro em Roma e gosto de selos",
                                  "Resuma este texto. Eu moro em Roma e gosto de selos.", "proofread this:\n\nMy cat is called Otto. I like tea."])
def test_a_text_to_work_on_says_nothing_about_the_owner(text):
    from arnold.past import meaning, search

    assert learn.extract(text)["facts"] == [] and search.told_in(text) == "" and all(k != meaning.SAID for k, _t in meaning.heard("chat.user", text))


@pytest.mark.parametrize("text, has", [("Correct me if I am wrong. I like tea.", "tea"), ("I translate books for a living. I like tea.", "tea"), ("Check the weather. I like tea.", "tea"), ("My translator is late. I like tea.", "tea"), ("I like tea. Can you translate this? Moro em Roma.", "tea")])
def test_what_stands_around_it_is_still_theirs(text, has):
    assert any(has in f for f in learn.extract(text)["facts"])


@pytest.mark.parametrize("text", ["Good news: I spoke to the harbour master this morning and the berth is ours.", "great news, my sister got the job today", "Boa not\u00edcia: eu consegui a vaga hoje", "Guess what? I won the match yesterday."])
def test_the_owners_own_news_is_not_looked_up_on_the_web(text):
    from arnold.core import websearch

    assert not websearch.needs_web(text)


@pytest.mark.parametrize("text", ["what's the latest news about Lisbon?", "Good news? What happened in the election today?", "quais s\u00e3o as not\u00edcias de hoje?"])
def test_the_news_of_the_world_still_is(text):
    from arnold.core import websearch

    assert websearch.needs_web(text)


@pytest.mark.parametrize("text, just", [
    ("The bus was late again.", True), ("a internet caiu de novo", True), ("There is a new bakery in our street.", True), ("The neighbours are loud tonight", True), ("somebody broke my mug", True), ("o jogo foi p\u00e9ssimo", True), ("I slept badly.", True),
    ("The bus was late again. My boss laughed.", True), ("the dog barked all night", True), ("algu\u00e9m chegou", True),
    ("The bus was late, what now?", False), ("The capital of France", False), ("the solution of a cubic", False), ("The answer is wrong.", False), ("the total was 12 and not 15", False), ("The chart is empty", False), ("The code crashed", False),
    ("the text is too long, please shorten it", False), ("A map of the moon", False), ("The drawing was too small, make it larger", False), ("O resultado est\u00e1 errado", False), ("another one", False), ("", False), ("Is the bus late?", False),
    ("the sum of the squares was given; find n", False)])
def test_something_that_happened_needs_no_long_thought(text, just):
    """0.107: "The bus was late again." got a guess of the small model and six seconds of thought about that guess."""
    assert meant.just_says(text) is just
