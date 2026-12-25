"""0.37: the data files that answered a chart's subject are remembered (in the data dir) and read first the next
time the same subject is asked: the image-1 chart fell back to estimates once in nine real runs, when the live
search listed no data file. Addresses are remembered, never figures."""
from __future__ import annotations

import json
from types import SimpleNamespace

from arnold.chat import ChatSession
from arnold.core import datasources as D
from arnold.core import tasks as T
from arnold.core import websearch as W
from arnold.core.config import ConfigStore
from arnold.core.conversations import ConversationStore
from arnold.core.credentials import CredentialStore
from arnold.core.identity import Brain
from helpers import FakeRuntime, wait_until
from test_websearch import ASK, PAGES, REPO, _repo_web, _search_web, public

EPI_FILE = "https://github.com/Economic/productivity_pay_gap/blob/HEAD/data_final/epi_productivity_pay_gap.csv"


def _table(url: str, text: str = "year | productivity | comp\n1948 | 100 | 100") -> W.Result:
    return W.Result("Data file " + url.rsplit("/", 1)[-1], url, "", text, 0, True)


def test_a_data_file_that_answered_is_read_first_the_next_time(tmp_path):
    store = D.DataSources(tmp_path / "data_sources.json")
    first = W.search(ASK, 5, 2, open_url=_repo_web([]), resolve=public, provider="web", data=True)
    store.learn(first.query, first.results)
    known = store.recall(ASK)
    assert known == [EPI_FILE]
    # the next search lists no data file and no repository: without the memory the chart has no table
    answers = {"2014.": PAGES[:3], "data csv": PAGES[3:]}
    blind = W.search(ASK, 5, 1, open_url=_search_web(answers, []), resolve=public, provider="web", data=True)
    assert not any(r.data and r.text for r in blind.results)
    log = []
    found = W.search(ASK, 5, 1, open_url=_search_web(answers, log), resolve=public, provider="web", data=True,
                     known=known)
    table = next(r for r in found.results if r.data and r.text)
    assert table.url == EPI_FILE and "1948 | 100 | 100" in table.text
    assert table.title == "Data file epi_productivity_pay_gap.csv"
    raw = "https://raw.githubusercontent.com/Economic/productivity_pay_gap/HEAD/data_final/epi_productivity_pay_gap.csv"
    assert log.count(raw) == 1                                              # read once, not again as a result
    assert not any(q.endswith("data csv github") for q in (u[2:] for u in log if u.startswith("q=")))


def test_a_remembered_file_is_only_read_for_a_chart_of_real_figures():
    log = []
    W.search(ASK, 5, 1, open_url=_search_web({"2014.": PAGES[:3]}, log), resolve=public, provider="web",
             known=[EPI_FILE])
    assert not any("raw.githubusercontent.com" in u for u in log)


def test_the_same_subject_in_other_words_finds_the_file(tmp_path):
    store = D.DataSources(tmp_path / "data_sources.json")
    store.learn(ASK, [_table(EPI_FILE)])
    for asked in ("US productivity versus a typical worker's compensation from 1948 to 2014",
                  "draw productivity against typical workers' pay since 1948",       # pay is compensation
                  "Show me a line chart of US productivity vs typical worker wages, 1950-2020"):
        assert store.recall(asked) == [EPI_FILE], asked


def test_another_subject_does_not_take_the_file(tmp_path):
    store = D.DataSources(tmp_path / "data_sources.json")
    store.learn("minimum wage in the US since 1950", [_table("https://example.org/us_minimum_wage.csv")])
    for asked in ("minimum wage in Brazil since 1950", "US productivity", "unemployment in the US since 1950",
                  "minimum wage and inflation in the US"):
        assert store.recall(asked) == [], asked
    assert store.recall("the US minimum wage from 1950") == ["https://example.org/us_minimum_wage.csv"]


def test_only_data_files_that_were_read_are_remembered_best_first(tmp_path):
    store = D.DataSources(tmp_path / "data_sources.json")
    one = "https://ctd.example.com/labor-productivity-over-time.csv"
    store.learn(ASK, [W.Result("EPI", "https://www.epi.org/productivity-pay-gap/", "", "Productivity grew."),
                      _table(one), _table(EPI_FILE),
                      _table("https://example.org/empty.csv", ""),                       # not read
                      W.Result("Table on EPI", "https://www.epi.org/x", "", "year | a\n1948 | 1", 0, True)])
    assert store.recall(ASK) == [EPI_FILE, one]           # both series before one; a page's table is not a file


def test_a_remembered_file_that_no_longer_answers_is_forgotten(tmp_path):
    store = D.DataSources(tmp_path / "data_sources.json")
    store.learn(ASK, [_table(EPI_FILE)])
    store.learn(ASK, [], tried=[EPI_FILE])                 # read first and found nothing (moved, gone, refused)
    assert store.recall(ASK) == []


def test_the_memory_is_kept_in_the_data_dir_and_is_bounded(tmp_path, monkeypatch):
    monkeypatch.setattr(D, "MAX_SUBJECTS", 3)
    path = tmp_path / "data_sources.json"
    store = D.DataSources(path)
    for i, subject in enumerate(("coffee prices", "rice exports", "steel output", "solar capacity")):
        store.learn(subject, [_table(f"https://example.org/f{i}.csv")])
    saved = json.loads(path.read_text(encoding="utf-8"))
    assert [e["subject"] for e in saved["subjects"]] == ["rice exports", "steel output", "solar capacity"]
    assert all(set(e) == {"subject", "sources", "used"} for e in saved["subjects"])      # addresses, no figures
    assert D.DataSources(path).recall("steel output") == ["https://example.org/f2.csv"]


def test_an_unreadable_memory_file_is_an_empty_memory(tmp_path):
    path = tmp_path / "data_sources.json"
    path.write_text("{not json", encoding="utf-8")
    assert D.DataSources(path).recall(ASK) == []
    path.write_text(json.dumps({"subjects": [{"subject": 3, "sources": "x"}, "junk",
                                             {"subject": ASK, "sources": ["file:///C:/x.csv", EPI_FILE]}]}),
                    encoding="utf-8")
    assert D.DataSources(path).recall(ASK) == [EPI_FILE]                 # only web addresses of data files


def test_the_chat_gives_the_search_what_answered_before(qapp, fake_openai, keyring_backend, isolated_data_dir):
    cfg = ConfigStore()
    cfg.set("reasoning.mode", "local")
    cfg.set("reasoning.stream", False)
    cfg.set("visual.mode", "auto")
    cfg.set("search.mode", "auto")
    services = SimpleNamespace(config=cfg, credentials=CredentialStore(backend=keyring_backend), brain=Brain(),
                               conversations=ConversationStore(), tasks=T.TaskStore(),
                               runtime=FakeRuntime(fake_openai.url, ready=True), web_search=True)
    calls = []

    def search(query, max_results, pages, searx, lang="en", provider="web", data=False, known=()):
        calls.append((data, list(known)))
        results = [W.Result("EPI", "https://www.epi.org/x", "Productivity grew 238.7%.", "")]
        if data:                                    # read first when known, found otherwise
            results.append(_table(EPI_FILE))
        return W.Search(query, results, provider="the web")

    chat = ChatSession(services)
    chat.search_fn = search
    chat.send("show me a line chart of US productivity versus pay from 1948 to 2014")
    assert wait_until(qapp, lambda: calls and not chat.busy, 20)
    assert (isolated_data_dir / "data_sources.json").exists()
    later = ChatSession(services)                                          # after a restart
    later.search_fn = search
    later.send("a chart of US productivity versus pay from 1948 to 2014, please")
    assert wait_until(qapp, lambda: len(calls) == 2 and not later.busy, 20)
    later.send("what is the latest python version?")
    assert wait_until(qapp, lambda: len(calls) == 3 and not later.busy, 20)
    assert calls == [(True, []), (True, [EPI_FILE]), (False, [])]
