"""What the hardware numbers mean in words (core/advice.py), and the dial's memory of the level a model was loaded at."""
import pytest

from arnold.core import advice
from arnold.core import governor as gov
from arnold.core import limits, monitor
from arnold.core.config import ConfigStore

BIG = {"key": "iq3", "filename": "Qwen3.8-27B-IQ3_XXS.gguf", "size": 9627 * 2**20, "quant": "IQ3_XXS",
       "architecture": "qwen38", "n_layers": 82, "n_heads": 40}
SMALLER = {**BIG, "key": "iq2", "filename": "Qwen3.8-27B-IQ2_XXS.gguf", "size": 7532 * 2**20, "quant": "IQ2_XXS"}
OTHER = {"key": "small", "filename": "Qwen3-4B.gguf", "size": 2382 * 2**20, "quant": "Q4_K_M", "architecture": "qwen3",
         "n_layers": 36, "n_heads": 20}
BALANCED = gov.level_of("balanced")


def look(used: float, ram: float = 30000.0, slowed=()) -> monitor.Snapshot:
    return monitor.Snapshot(ram_used_mb=ram, ram_total_mb=96000.0,
                            gpu=monitor.Gpu("RTX 4070 Ti", used, 12282.0, slowed_by=slowed))


def core(vram: float, shared: float = 100.0) -> list:
    return [monitor.Part("core", "Big", vram_mb=vram, shared_mb=shared)]


def test_an_overfull_card_is_said_first_and_offers_to_load_again():
    said = advice.advise(look(12050), core(9900, 394), BALANCED, BIG, {"gpu_layers": "67/83"}, [BIG, SMALLER])
    assert said[0].level == advice.BAD and said[0].action == "reload"
    assert said[1].level == advice.WARN and "67 of its 83 layers" in said[1].text


def test_a_model_that_does_not_fit_names_the_same_model_in_a_smaller_file():
    said = advice.advise(look(10200), core(7800), BALANCED, BIG, {"gpu_layers": "51/83"}, [BIG, OTHER, SMALLER])
    assert [a.action for a in said] == ["load:iq2"] and "IQ2_XXS (7.4 GB)" in said[0].text and "% of it fits" in said[0].text
    alone = advice.advise(look(10200), core(7800), BALANCED, BIG, {"gpu_layers": "51/83"}, [BIG, OTHER])
    assert alone[0].action == "" and "4B" not in alone[0].text          # never "take a much smaller model"
    gone = advice.advise(look(10200), core(7800), BALANCED, BIG, {"gpu_layers": "51/83"}, [BIG, {**SMALLER, "missing": True}])
    assert gone[0].action == ""


def test_what_keeps_the_last_layers_away_is_named():
    """48 of 53 layers, 9,000 MB: the five that are missing take about 940 (0.92; it used to say "too big for the card")."""
    model, some = {**BIG, "n_layers": 52}, {"gpu_layers": "48/53"}
    now = advice.advise(look(9000 + 50), core(9000), BALANCED, model, some, [BIG, SMALLER])[0]
    assert now.action == "reload" and "room for them now" in now.text and "48 of the 53 layers" in now.text
    dial = advice.advise(look(9000 + 600), core(9000), BALANCED, model, some, [BIG, SMALLER])[0]
    assert "“Strong”" in dial.text and "2.0 GB" in dial.text and dial.action == ""
    own = [monitor.Part("core", "Big", vram_mb=8000.0, shared_mb=100.0)]
    others = advice.advise(look(8000 + 2600), own, BALANCED, model, some, [BIG, SMALLER])[0]
    assert "Other programs hold 2.5 GB" in others.text and "below 1.2 GB" in others.text
    assert "too big" not in now.text + dial.text + others.text


def test_all_well_and_nothing_known():
    assert advice.advise(look(8000), core(7000), BALANCED, OTHER, {"gpu_layers": "37/37"})[0].level == advice.GOOD
    assert advice.advise(look(2000), [], BALANCED)[0].text == "The computer has room to spare."
    assert advice.advise(None, [], BALANCED) == [] and advice.layers({"gpu_layers": "x"}) == (0, 0)
    assert advice.layers({}) == (0, 0) == advice.layers(None)


def test_heat_a_full_memory_and_a_sleeping_model():
    said = advice.advise(look(2000, 92000, ("temperature",)), [], BALANCED, BIG, {"gpu_layers": "51/83"}, asleep=True)
    assert ["hot" in said[0].text, "almost full" in said[1].text, "left the memory" in said[2].text] == [True] * 3
    assert len(said) == 3                                               # nothing about layers while it sleeps


# -- the governor's side -------------------------------------------------------------------------------------------
@pytest.fixture
def governor(tmp_path, monkeypatch):
    done = []
    for name in ("set_cpu_priority", "set_gpu_priority", "set_cores"):
        monkeypatch.setattr(limits, name, lambda pid, value, _n=name: done.append((_n, value)) or True)
    monkeypatch.setattr(limits, "physical_cpus", lambda: 12)
    g = gov.Governor(ConfigStore(tmp_path / "config.json"), graphics=lambda: None)
    g.done = done
    return g


def test_a_model_loaded_at_another_level_is_outdated(governor):
    assert not governor.outdated
    governor.server_args(gov.CORE, "x")
    governor.set_index(3)
    assert not governor.outdated                                        # nothing is running
    governor.adopt(4321, gov.CORE)
    assert governor.outdated
    governor.server_args(gov.CORTEX, "x")                               # the small model says nothing about the big one
    assert governor.outdated
    governor.server_args(gov.CORE, "x")
    assert not governor.outdated


def test_a_full_screen_program_gets_the_computer(governor):
    governor.adopt(4321, gov.CORE)
    seen = []
    governor.changed.connect(lambda: seen.append(governor.now.id))
    governor.set_away(True)
    governor.set_away(True, covered=True)
    governor.set_away(True, covered=True)                               # nothing new: nothing is done again
    governor.set_away(False, covered=True)
    assert seen == ["light", "background", "balanced"] and governor.level.id == "balanced"
    governor.config.set("performance.level", "full")
    governor.set_away(True, covered=True)
    assert governor.now.id == "full"


def test_the_facts_of_a_level_are_numbers_of_this_computer(monkeypatch):
    monkeypatch.setattr(limits, "physical_cpus", lambda: 12)
    assert gov.facts(BALANCED) == ["2 GB of graphics memory stay free", "computes with 6 of 12 cores",
                                   "leaves the memory after 30 min without work"]
    assert gov.facts(gov.level_of("strong"))[0].startswith("1.5 GB") and gov.facts(gov.LEVELS[-1])[2] == "stays in the memory"
    assert limits.full_screen_program() in (True, False)
