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
