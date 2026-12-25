"""The voice starts as soon as the reply does (0.35). Measured on this PC (Kokoro on the CPU): synthesis takes
0.4 s for one word, 0.75 s for six, 1.3 s for 14 and 2.5 s for 25, so a reply whose first sentence was spoken
whole began 2-3.5 s after its first word appeared. Its first chunk is now a few words: up to the first comma or
sentence end, or seven words; the rest is synthesized while those play."""
from __future__ import annotations

from arnold.voice.segmenter import SpeechSegmenter


def stream(text: str, step: int = 3) -> list:
    seg = SpeechSegmenter()
    chunks = []
    for i in range(step, len(text) + step, step):
        chunks += seg.feed(text[:i], final=i >= len(text))
    return chunks


def test_a_long_first_sentence_is_spoken_from_its_first_comma():
    text = ("The capital of Australia is Canberra, a planned city chosen as a compromise between Sydney and "
            "Melbourne. It became the capital in 1913.")
    chunks = stream(text)
    assert chunks[0].text == "The capital of Australia is Canberra"               # (said without the comma)
    assert chunks[1].text == "a planned city chosen as a compromise between Sydney and Melbourne."
    assert " ".join(text[c.start:c.end] for c in chunks).split() == text.split()


def test_without_a_comma_the_first_seven_words_go_out():
    seg = SpeechSegmenter()
    assert seg.feed("Sunlight scatters off the tiny molecules in") == []           # the 7th word may go on
    first = seg.feed("Sunlight scatters off the tiny molecules in the")
    assert [c.text for c in first] == ["Sunlight scatters off the tiny molecules in"]
    rest = seg.feed("Sunlight scatters off the tiny molecules in the air, and blue scatters most.", final=True)
    assert [c.text for c in rest] == ["the air, and blue scatters most."]          # later chunks: whole sentences


def test_a_short_first_sentence_and_numbers_are_kept_whole():
    assert [c.text for c in SpeechSegmenter().feed("The rate rose about 5% in 2023 to 2024.", final=True)] == \
        ["The rate rose about 5 percent in 2023 to 2024."]                          # complete and short: whole
    assert stream("Sure. Then I checked the logs, the start-up ones, and nothing broke.")[0].text == "Sure."
    assert [c.text for c in stream("It costs 1,200 dollars today.")] == ["It costs 1,200 dollars today."]
    assert stream("Yes, it is.")[0].text == "Yes, it is."                           # one word before the comma


def test_only_the_first_chunk_is_cut_early():
    chunks = stream("OK. Then I checked the logs, the start-up ones, and nothing at all broke there.")
    assert [c.text for c in chunks] == ["OK.", "Then I checked the logs, the start-up ones, and nothing at all "
                                               "broke there."]


def test_the_worker_skips_dropped_and_cancelled_requests():
    # a Cortex line dropped when the reply begins must not hold the reply's first chunk behind its synthesis
    from arnold.voice.worker import Voice

    voice = Voice()
    assert voice.wanted(0, "s1")
    voice.drop(["s1"])
    assert not voice.wanted(0, "s1") and voice.wanted(0, "s2")
    voice.speech_gen += 1                               # cancel_speech: every older request
    assert not voice.wanted(0, "s2") and voice.wanted(1, "s3")
