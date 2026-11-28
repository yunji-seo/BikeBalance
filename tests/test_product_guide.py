from pathlib import Path
from streamlit.testing.v1 import AppTest


def test_grouped_navigation_roundtrip_preserves_access():
    app = AppTest.from_file(str(Path(__file__).resolve().parents[1]/"app.py"),default_timeout=30).run()
    for mode in ("Live Planning","Historical Replay","Observed Availability","Demand-aware comparison",
                 "Four-station example","Cambridge network"):
        app.button(key="navigate_"+mode).click().run()
        assert not app.exception
        assert app.sidebar.selectbox[0].value == mode
        assert app.button(key="navigate_"+mode).disabled


def test_live_fetch_error_persists_without_reusing_old_data(monkeypatch):
    from bikebalance import gbfs
    original = gbfs.load_snapshot
    def fetch(*,live=False,**kwargs):
        if live:
            raise ValueError("test connection unavailable")
        return original(**kwargs)
    monkeypatch.setattr(gbfs,"load_snapshot",fetch)
    app = AppTest.from_file(str(Path(__file__).resolve().parents[1]/"app.py"),default_timeout=30).run()
    app.button(key="navigate_Live Planning").click().run()
    app.button(key="live_refresh").click().run()
    app.run()
    assert not app.exception
    assert any("test connection unavailable" in e.value for e in app.error)
    assert "live_result" not in app.session_state and "live_snapshot" not in app.session_state
    assert not app.button(key="live_refresh").disabled
