"""The live, colour-coded memory profile (ui/resource_profile.py) in the Core inspector and on a model's page."""
from types import SimpleNamespace

import pytest
from helpers import pump
from test_monitor_panel import OWNERS, shot

from arnold.core import monitor as M
from arnold.ui import meters
from arnold.ui.monitor_panel import figures
from arnold.ui.resource_profile import Planned, ResourceProfile, with_planned


def now():
    s = shot()
    return figures(s, M.parts(s, OWNERS))


# -- the numbers of a model that is not running -----------------------------------------------------------------
def test_a_planned_model_takes_the_place_of_the_running_one():
    f, over = with_planned(now(), Planned("core", "Another", 5000.0, 0.0))
    assert over == 0 and f["vram"]["core"] == 5000 and f["names"]["core"] == "Another"
    assert f["vram_used"] == pytest.approx(10200 - 7400 + 5000) == pytest.approx(sum(f["vram"].values()))
    row = next(r for r in f["rows"] if r[0] == "core")
    assert row[1] == "Another" and row[2][0].startswith("≈")                # an estimate is called one
    assert [r[0] for r in f["rows"]] == ["window", "drawing", "core", "rest"]


def test_what_does_not_fit_beside_the_others_goes_to_ordinary_memory():
    before = now()
    f, over = with_planned(before, Planned("core", "Big", 11000.0, 0.0), reserve=1000.0)
    assert f["vram_used"] == pytest.approx(12282 - 1000) and over == pytest.approx(11000 - (11282 - 2800))
    assert f["ram"]["core"] == pytest.approx(over) and f["ram_used"] == pytest.approx(sum(f["ram"].values()))
    assert before["vram"]["core"] == 7400                                    # the measured numbers stay as they were


def test_a_part_that_is_not_running_yet_gets_a_row_and_a_colour():
    f, _over = with_planned(now(), Planned("voice", "Kokoro", 0.0, 400.0))
    assert [r[0] for r in f["rows"]] == ["window", "drawing", "core", "voice", "rest"]
    assert all(r[0] in meters.PART_COLORS for r in f["rows"])


# -- the widget ----------------------------------------------------------------------------------------------------
@pytest.fixture
def services(qapp):
    watching = {}
    sampler = M.Sampler()
    sampler.watch = lambda who, on=True: watching.__setitem__(who, on)
    return SimpleNamespace(monitor=sampler, governor=SimpleNamespace(level=SimpleNamespace(reserve_mb=1200)),
                           process_owners=lambda: OWNERS, watching=watching)


def test_it_shows_the_parts_and_looks_only_while_it_is_seen(qapp, services):
    w = ResourceProfile(services)
    assert not any(services.watching.values())
    w.resize(298, 300)
    w.show()
    assert list(services.watching.values()) == [True]
    services.monitor._on_arrived(shot())
    assert w.vram.sizes["core"] == 7400 and w.vram.reserve == 1200 and w.ram.total == 98000
    assert [r[0] for r in w.table.rows] == ["window", "drawing", "core", "rest"] and len(w.table.rows[0][2]) == 2
    assert w.height() >= w.sizeHint().height() - 1
    w.hide()
    assert list(services.watching.values()) == [False]
    w.close()


def test_built_again_it_does_not_grow_from_nothing(qapp, services):
    services.monitor._on_arrived(shot())
    w = ResourceProfile(services, animate=False)
    assert w.vram.flow.at("core") == pytest.approx(7400 / 12282)
    w.close()


def test_it_stops_moving_when_the_numbers_have_arrived_and_when_it_is_deleted(qapp, services):
    from helpers import wait_until

    w = ResourceProfile(services)
    w.show()
    services.monitor._on_arrived(shot())
    assert w._token is not None
    assert wait_until(qapp, lambda: w._token is None, 5)
    services.monitor._on_arrived(shot(core=3000.0))
    w.hide()
    w.deleteLater()
    pump(qapp, 0.1)
    services.monitor._on_arrived(shot())                                    # nobody is left to be told


# -- where it is shown ----------------------------------------------------------------------------------------------
@pytest.fixture
def real(qapp, isolated_data_dir, keyring_backend, monkeypatch):
    from arnold.core.credentials import CredentialStore
    from arnold.services import Services

    s = Services(credentials=CredentialStore(backend=keyring_backend))
    monkeypatch.setattr(s.monitor, "watch", lambda who, on=True: None)
    yield s
    s.shutdown()


ENTRY = {"key": "k1", "filename": "Some-Model-9B-Q4_K_M.gguf", "repo_id": "a/b", "size": 5 * 2**30, "quant": "Q4_K_M",
         "parameters": 9_000_000_000, "path": "x.gguf"}
VERDICT = {"need_gb": 5.8, "vram_gb": 5.8, "ram_gb": 0.0, "vram_total_gb": 12.0, "ram_total_gb": 96.0, "gpu_share": 1.0,
           "gpu": "RTX 4070 Ti", "tier": "full", "label": "Fully Supported", "color": "#4FD18B", "why": ""}


@pytest.mark.parametrize("state, planned", [("ready", False), ("stopped", True)])
def test_the_core_inspector_has_the_live_profile(qapp, real, monkeypatch, state, planned):
    from arnold.ui import overview_page as O
    from arnold.ui.kit import MeterBar

    info = O.core_info(real) | {"mode": "local", "title": "Some-Model", "entry": ENTRY, "key": "k1", "verdict": VERDICT}
    monkeypatch.setattr(O, "core_info", lambda _s: info)
    monkeypatch.setattr(type(real.runtime), "state", property(lambda _s: state))
    page = O.OverviewPage(real)
    page.resize(1300, 860)
    page.show()
    page.inspect("core", animate=False)
    found = page.inspector.findChildren(ResourceProfile)
    assert len(found) == 1 and bool(found[0].planned) is planned
    assert not page.inspector.findChildren(MeterBar)
    page.close()


@pytest.mark.parametrize("active", [True, False])
def test_the_page_of_a_model_has_it_too(qapp, real, active):
    from arnold.ui.model_detail import ModelDetailPage

    page = ModelDetailPage(real)
    view = {"verdict": VERDICT, "cat": "conversational", "name": "Some-Model", "active": active, "estimated_at": ""}
    box = page._hardware(view, False)
    found = box.findChildren(ResourceProfile)
    assert len(found) == 1 and bool(found[0].planned) is not active
    box.deleteLater()
    page.close()
