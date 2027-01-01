"""What a message says about visuals themselves (visual/asks.py). The first cases are the owner's own words of
27 December 2026, which drew the wrong thing or nothing."""
import pytest

from arnold.visual import asks, planner


@pytest.mark.parametrize("text, after, kind", [
    ("cool, another one", True, "another"),
    ("now it worked! thanks app, so now draw me another one", False, "another"),
    ("where is the diagram?", True, "missing"),
    ("ok, i can only see the mind map ralated to it, no sighns o the gravity diagram", True, "missing"),
    ("show me a cool diagram", False, "any"),
    ("Hello Arnold, show me a cool diagram", False, "any"),
    ("another one", True, "another"),
    ("another one", False, ""),                            # after a joke it is another joke
    ("draw me another one", False, "another"),
    ("Wow! That was beautiful. One more please", True, "another"),
    ("nice, can you show me another?", True, "another"),
    ("how about another one", True, "another"),
    ("let's see something else", True, "another"),
    ("great, two more", True, "another"),
    ("one more, now with gravity", True, "another"),
    ("ok next", True, "another"),
    ("surprise me", False, "any"),
    ("hey, thanks! surprise me", False, "any"),
    ("legal, mais uma", True, "another"),
    ("obrigado! agora me mostra outra", True, "another"),
    ("outro", True, "another"),
    ("me mostra algo legal", False, "any"),
    ("cadê o diagrama?", True, "missing"),
    ("não apareceu nada", True, "missing"),
    ("I can't see anything", True, "missing"),
    ("the simulation didn't show up", True, "missing"),
    ("nothing showed up", True, "missing"),
    ("you didn't draw it", True, "missing"),
    ("it's not there", True, "missing"),
    ("the stage is empty", True, "missing"),
])
def test_requests_are_heard_through_the_words_around_them(text, after, kind):
    assert asks.read(text, after).kind == kind


@pytest.mark.parametrize("text", [
    "another question: who wrote Hamlet?", "one more thing, what is the capital of Peru?", "thanks, that was cool", "ok",
    "show me another chart of the GDP of Brazil", "can you explain it again?", "say that again", "tell me another joke",
    "I don't see the point of that", "I can't see why it would fall", "where is Brazil?", "where is the Eiffel tower?",
    "what is the next step to bake bread?", "I want something different for dinner", "give me another example of recursion",
    "não vejo sentido nisso", "is there another way to solve this equation?", "fair enought, so show me a gravity simulation",
    "nothing can travel faster than light", "the engine is not working, it is a Fiat 147", "outra pergunta: quem descobriu o Brasil?",
    "what happens if gravity doubles?", "x" * 700 + " another one",
])
def test_other_messages_are_left_alone(text):
    assert not asks.read(text, True), asks.read(text, True)


@pytest.mark.parametrize("text, count", [
    ("show me three cool simulations", 3), ("draw me two more", 2), ("give me a couple of interesting visuals", 2),
    ("show me a cool diagram", 1), ("mais duas", 2), ("show me 4 beautiful animations", 4), ("surprise me", 1),
])
def test_how_many_were_asked_for(text, count):
    ask = asks.read(text, True)
    assert ask and ask.count == count


def test_the_asking_clause_keeps_the_words_that_narrow_it():
    assert "gravity" in asks.read("that was nice, one more, now with gravity", True).text
    assert asks.clauses("Cool! Thanks, man. Show me another one") == ["show me another one"]
    assert asks.clauses("now it worked! thanks app") == []


@pytest.mark.parametrize("reply, spoken", [
    ("It's the panel right beside the chat text. The diagram shows swirling ink; drag the mouse to stir it.", True),
    ("Here is a fluid simulation: ink swirls as you drag.", True), ("Try the viscosity slider to see it thicken.", True),
    ("Aqui está a simulação de fluidos ao lado.", True), ("Gravity pulls every mass toward every other mass.", False),
    ("Paris is the capital of France.", False), ("", False),
])
def test_a_reply_that_describes_a_picture_is_recognised(reply, spoken):
    assert asks.speaks_of_a_visual(reply) is spoken


@pytest.mark.parametrize("text, only_praise", [
    ("nice diagram", True), ("thanks, great simulation", True), ("wow, that graph is awesome!", True), ("legal esse desenho", True), ("ok", True),
    ("a diagram please", False), ("great, now a chart", False), ("nice diagram of a cell", False), ("is that a good chart?", False), ("diagram", False)])
def test_praise_for_a_visual_asks_for_nothing(text, only_praise):
    assert asks.remark(text) is only_praise
    if only_praise:
        assert planner.plan(text, "auto").action == "none"


@pytest.mark.parametrize("reply, there", [
    ("The simulation on your right shows two pendulums.", True), ("Drag the viscosity slider and watch.", True), ("O gráfico ao lado mostra a queda.", True),
    ("A diagram helps when there are many parts.", False), ("Look at the big picture.", False), ("The chart of the 1970s was drawn by hand.", False)])
def test_only_a_reply_that_places_a_visual_on_the_stage_is_held_to_it(reply, there):
    assert bool(asks.placed(reply)) is there


def test_words_about_visuals_are_told_from_words_with_a_loose_sense():
    assert asks.about_visuals("I hated that last graph") and asks.about_visuals("desenha isso")
    assert not asks.about_visuals("that is the thing about models") and not asks.about_visuals("what is your name?")


@pytest.mark.parametrize("text, gone", [("where does the decision model fit in? explain it to someone who is not a developer", False), ("where is the decision model in all this?", False), ("onde entra o modelo de decisão?", False),
                                        ("where does the search model run?", False), ("where is the diagram?", True), ("where is the model you made?", True), ("where did the simulation go?", True), ("onde está o gráfico?", True)])
def test_a_model_that_thinks_is_no_picture_that_is_missing(text, gone):
    """The question for a part of Arnold got "It should be on the stage now" (real models, 2026-12-31)."""
    from arnold.visual import asks
    assert asks.missing(text) is gone
