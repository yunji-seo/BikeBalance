"""Tile-free Plotly station map and synthetic line schematic."""

from functools import lru_cache
from html import escape
import json
from math import cos, radians, sqrt
from pathlib import Path

import plotly.graph_objects as go

from .scenario import MM_PER_KM


@lru_cache(maxsize=1)
def _streets():
    path = Path(__file__).parent / "data" / "cambridge_streets.json"
    return json.loads(path.read_bytes())


def _street_layer(fig):
    for category, lines in _streets().items():
        xs, ys = [], []
        for segment in lines:
            for x, y in segment:
                xs.append(x)
                ys.append(y)
            xs.append(None)
            ys.append(None)
        fig.add_scatter(x=xs, y=ys, mode="lines", line=dict(
            color="#c7d3ca" if category == "major" else "#ffffff",
            width=3 if category == "major" else 2),
            hoverinfo="skip", showlegend=False)


def station_figure(scenario, plan, names, *, synthetic):
    fig = go.Figure()
    if synthetic:
        points = {s.station_id: (scenario.distance_mm["Y", s.station_id] / MM_PER_KM, 0)
                  for s in scenario.stations}
        fig.add_hline(y=0, line_color="#acbbb6", line_width=2)
        fig.update_xaxes(title="Position along the example line (km)", dtick=1, range=[-0.8, 8.8])
        fig.update_yaxes(visible=False, range=[-0.25, 1.25])
    else:
        _street_layer(fig)
        points = {s.station_id: (s.lon, s.lat) for s in scenario.stations}
        xs, ys = zip(*points.values())
        fig.update_xaxes(visible=False, range=[min(xs)-0.002, max(xs)+0.002])
        fig.update_yaxes(visible=False, range=[min(ys)-0.001, max(ys)+0.001],
                         scaleanchor="x", scaleratio=1 / cos(radians(sum(ys)/len(ys))))
        # Label representative segments of the bundled Cambridge street centerlines.
        labels = [("Broadway", -71.09148, 42.36557, 27), ("Massachusetts Ave", -71.09852, 42.36232, 39),
                  ("Main St", -71.09446, 42.36304, 6), ("Vassar St", -71.09241, 42.36143, -35),
                  ("Memorial Dr", -71.08975, 42.35807, -23)]
        for street, lon, lat, angle in labels:
            fig.add_annotation(x=lon, y=lat, text=street, textangle=angle, yshift=7,
                               showarrow=False, font=dict(size=10, color="#55655d"), captureevents=False)
        fig.add_annotation(x=0.98, y=0.96, xref="paper", yref="paper", text="↑ N",
                           showarrow=False, bgcolor="#ffffff", borderpad=4)

    for t in plan.transfers:
        x0, y0 = points[t.origin]
        x1, y1 = points[t.destination]
        # Lift synthetic arcs off the line so overlapping pairings remain legible.
        lift = 0.12 * abs(x1 - x0) if synthetic else 0
        def point(frac):
            return (x0 + (x1 - x0) * frac, y0 + (y1 - y0) * frac + 4 * lift * frac * (1-frac))
        line_x, line_y = zip(*(point(k / 24) for k in range(25)))
        label = f"{escape(names[t.origin])} → {escape(names[t.destination])}"
        fig.add_scatter(x=line_x, y=line_y, mode="lines",
                        line=dict(color="#376c77", width=1.5 + sqrt(t.bikes)),
                        hovertemplate=f"{label}<br>{t.bikes} bikes<extra></extra>", showlegend=False)
        ax, ay = point(0.55)
        x, y = point(0.68)
        fig.add_annotation(x=x, y=y, ax=ax, ay=ay, axref="x", ayref="y",
                           showarrow=True, text="", arrowhead=3, arrowsize=1.4,
                           arrowwidth=2, arrowcolor="#264f5b")

    scored = plan.evaluation.stations
    for label, sign, color, symbol in [
        ("Surplus", 1, "#176f72", "triangle-up"),
        ("Deficit", -1, "#ac4a2d", "triangle-down"),
        ("Balanced", 0, "#52667c", "circle"),
    ]:
        rows = [s for s in scored if (s.residual > 0) - (s.residual < 0) == sign]
        if not rows:
            continue
        x, y = zip(*(points[s.station_id] for s in rows))
        fig.add_scatter(x=x, y=y, name=label, mode="markers+text" if synthetic else "markers",
                        text=[s.station_id for s in rows] if synthetic else None,
                        textposition="bottom center",
                        marker=dict(size=15, symbol=symbol, color=color, line=dict(color="white", width=1.5)),
                        customdata=[[escape(names[s.station_id]), s.initial_bikes, s.target, s.final_bikes,
                                     f"{s.residual:+d}"] for s in rows],
                        hovertemplate=("<b>%{customdata[0]}</b><br>Initial %{customdata[1]} · Target %{customdata[2]}"
                                       "<br>Final %{customdata[3]} · Residual %{customdata[4]}<extra></extra>"))
    fig.update_layout(height=320 if synthetic else 385, margin=dict(l=12, r=12, t=12, b=8),
                      paper_bgcolor="white", plot_bgcolor="#f4f7f4" if synthetic else "#eaf0e9",
                      showlegend=True, legend=dict(orientation="h", y=-0.06),
                      hoverlabel=dict(bgcolor="white", font_color="#203437"),
                      dragmode="pan" if not synthetic else "zoom")
    return fig
