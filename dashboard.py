"""
dashboard.py — Interactive Plotly dashboard.
Opens directly in browser as a live window — no HTML file saved.
Uses plotly.io.show() which launches the default browser automatically.
"""

import numpy as np
import plotly.graph_objects as go
import plotly.io as pio
from plotly.subplots import make_subplots

# Force browser renderer — opens a live Plotly window, not a saved file
pio.renderers.default = "browser"

BLUE, GREEN, RED, AMBER, GREY, LBLUE = (
    "#2563EB", "#16A34A", "#DC2626", "#D97706", "#6B7280", "#93C5FD"
)


def render(fin: dict, model_name: str, res: dict) -> None:
    """
    Build and display the dashboard in a browser window.
    No file is written to disk.
    """
    if "forecast_df" in res:
        fig = _build_dcf_figure(fin, res)
    else:
        print("  ⚠️  No dashboard renderer for this model yet.")
        return

    print("\n  📊  Opening dashboard in browser...")
    fig.show()


def _build_dcf_figure(fin: dict, res: dict) -> go.Figure:
    fc   = res["forecast_df"]
    sens = res.get("sensitivity_df")
    c    = fin["currency"]

    fig = make_subplots(
        rows=3, cols=2,
        subplot_titles=(
            "Historical Revenue",
            "Projected FCFF",
            "Intrinsic Value vs Market Price",
            "Sensitivity Heatmap (WACC × TGR)",
            "Margin of Safety",
            "FCFF Bridge — Year 1",
        ),
        specs=[
            [{"type": "xy"},        {"type": "xy"}],
            [{"type": "xy"},        {"type": "heatmap"}],
            [{"type": "indicator"}, {"type": "xy"}],
        ],
        vertical_spacing=0.14,
        horizontal_spacing=0.10,
    )

    # ── 1. Historical Revenue ─────────────────────────────────────────────────
    rev_s = fin["rev_series"]
    if rev_s is not None and not rev_s.empty:
        yrs  = [str(d.year) for d in rev_s.index][::-1]
        vals = [v / 1e9 for v in rev_s.values][::-1]
        fig.add_trace(go.Bar(
            x=yrs, y=vals, marker_color=LBLUE, name="Revenue",
            text=[f"${v:.1f}B" for v in vals], textposition="outside",
        ), row=1, col=1)
    fig.update_yaxes(title_text=f"{c} Billions", row=1, col=1)

    # ── 2. Projected FCFF ─────────────────────────────────────────────────────
    py = [f"Yr {i}" for i in fc.index]
    fv = [v / 1e9 for v in fc["fcff"]]
    colors = [GREEN if v >= 0 else RED for v in fv]
    fig.add_trace(go.Bar(
        x=py, y=fv, marker_color=colors, name="FCFF",
        text=[f"${v:.1f}B" for v in fv], textposition="outside",
    ), row=1, col=2)
    fig.update_yaxes(title_text=f"{c} Billions", row=1, col=2)

    # ── 3. Intrinsic vs Market ────────────────────────────────────────────────
    iv, mp = res["intrinsic_price"], res["market_price"]
    up = iv >= mp
    fig.add_trace(go.Bar(
        x=["Intrinsic Value", "Market Price"],
        y=[iv, mp],
        marker_color=[GREEN if up else RED, GREY],
        text=[f"${iv:.2f}", f"${mp:.2f}"],
        textposition="outside",
        name="Price Comparison",
    ), row=2, col=1)
    fig.update_yaxes(title_text="Price per Share ($)", row=2, col=1)

    # ── 4. Sensitivity Heatmap ────────────────────────────────────────────────
    if sens is not None:
        z  = sens.values.astype(float)
        xt = [f"{v:.1%}" for v in sens.columns]
        yt = [f"{v:.1%}" for v in sens.index]
        zt = [[f"${v:.1f}" if not np.isnan(v) else "—" for v in row] for row in z]
        fig.add_trace(go.Heatmap(
            z=z, x=xt, y=yt, colorscale="RdYlGn",
            text=zt, texttemplate="%{text}",
            colorbar=dict(title="$/share", x=1.02),
            name="Sensitivity",
        ), row=2, col=2)
        fig.update_xaxes(title_text="Terminal Growth Rate", row=2, col=2)
        fig.update_yaxes(title_text="WACC",                 row=2, col=2)

    # ── 5. Margin of Safety Gauge ─────────────────────────────────────────────
    mos = (res["margin_of_safety"] or 0) * 100
    gauge_color = GREEN if mos >= 20 else (RED if mos < -10 else AMBER)
    fig.add_trace(go.Indicator(
        mode="gauge+number+delta",
        value=mos,
        number={"suffix": "%", "valueformat": ".1f"},
        delta={"reference": 0, "valueformat": ".1f", "suffix": "%"},
        title={"text": "Margin of Safety"},
        gauge={
            "axis": {"range": [-60, 60], "ticksuffix": "%"},
            "bar":  {"color": gauge_color},
            "steps": [
                {"range": [-60, -10], "color": "#FEE2E2"},
                {"range": [-10,  20], "color": "#FEF9C3"},
                {"range": [ 20,  60], "color": "#DCFCE7"},
            ],
            "threshold": {
                "line": {"color": "black", "width": 3},
                "thickness": 0.8, "value": mos,
            },
        },
    ), row=3, col=1)

    # ── 6. FCFF Waterfall (Year 1) ────────────────────────────────────────────
    yr1 = fc.iloc[0]
    wf_labels  = ["NOPAT", "+ D&A", "− CapEx", "− ΔNWC", "= FCFF"]
    wf_values  = [yr1["nopat"], yr1["da"], -yr1["capex"], -yr1["delta_nwc"], yr1["fcff"]]
    wf_measure = ["relative", "relative", "relative", "relative", "total"]
    fig.add_trace(go.Waterfall(
        x=wf_labels,
        y=[v / 1e9 for v in wf_values],
        measure=wf_measure,
        text=[f"${v/1e9:.1f}B" for v in wf_values],
        textposition="outside",
        increasing={"marker": {"color": GREEN}},
        decreasing={"marker": {"color": RED}},
        totals={"marker":    {"color": BLUE}},
        connector={"line": {"color": GREY, "dash": "dot"}},
        name="FCFF Bridge",
    ), row=3, col=2)
    fig.update_yaxes(title_text=f"{c} Billions", row=3, col=2)

    # ── Layout ────────────────────────────────────────────────────────────────
    rec   = res["recommendation"].replace("✅","").replace("❌","").replace("⚠️","").strip()
    mos_str = f"{mos:+.1f}%"
    title = (
        f"<b>DCF Valuation — {fin['company_name']} ({fin['ticker']})</b>  |  "
        f"Intrinsic: <b>${iv:.2f}</b>  ·  Market: <b>${mp:.2f}</b>  ·  "
        f"MoS: <b>{mos_str}</b>  ·  {rec}"
    )
    fig.update_layout(
        title=dict(text=title, font=dict(size=13), x=0.01),
        height=1050,
        showlegend=False,
        paper_bgcolor="#F8FAFC",
        plot_bgcolor="#FFFFFF",
        font=dict(family="Inter, Arial, sans-serif", size=12),
        margin=dict(t=80, b=40, l=60, r=80),
    )
    return fig