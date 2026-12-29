"""The count that opens every Claude session: right numbers, nothing private in the short form, nothing written."""
import importlib.util
import json
from pathlib import Path

SPEC = importlib.util.spec_from_file_location("recent_limits", Path(__file__).resolve().parents[1] / "scripts" / "recent_limits.py")
R = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(R)


def talk(folder, name, *messages):
    folder.mkdir(exist_ok=True)
    path = folder / f"{name}.json"
    path.write_text(json.dumps({"messages": [{"ts": "2026-12-29T10:00:00+00:00", "status": "ok", **m} for m in messages]}), encoding="utf-8")
    return path


def test_what_went_wrong_is_counted_and_told_without_a_word_of_it(tmp_path, monkeypatch, capsys):
    folder = tmp_path / "conversations"
    path = talk(folder, "a", {"role": "user", "content": "please draw the secret garden with violet flowers"}, {"role": "assistant", "content": "x", "tokens_per_s": 2.6, "route": {"first_word_s": 74.0}, "thinking_cut": True},
                {"role": "user", "content": "where is the violet garden? it is not working"}, {"role": "assistant", "content": "", "status": "stopped"}, {"role": "user", "content": "please draw the secret garden with violet flowers again"})
    was = path.read_bytes()
    monkeypatch.setenv("ARNOLD_DATA_DIR", str(tmp_path))
    monkeypatch.setattr(R, "MARK", tmp_path / "mark.json")
    _n, found = R.review(folder, 0.0)
    assert sorted(k for k, _m in found) == ["cut", "slow_first_word", "slow_writing", "stopped", "unhappy"]
    assert R.main([]) == 0
    told = capsys.readouterr().out
    assert "recurring-limits" in told and "violet" not in told and "garden" not in told
    R.main(["--read"])
    assert "violet garden" in capsys.readouterr().out
    R.main(["--reviewed"])
    capsys.readouterr()
    R.main([])
    assert "no conversation since" in capsys.readouterr().out and path.read_bytes() == was


def test_a_quiet_answer_and_a_broken_file_count_nothing(tmp_path):
    talk(tmp_path / "c", "a", {"role": "user", "content": "thanks, that is right"}, {"role": "assistant", "content": "x", "tokens_per_s": 40, "route": {"first_word_s": 2}})
    (tmp_path / "c" / "b.json").write_text("{", encoding="utf-8")
    assert R.review(tmp_path / "c", 0.0) == (1, [])
    assert R.review(tmp_path / "nowhere", 0.0) == (0, [])
