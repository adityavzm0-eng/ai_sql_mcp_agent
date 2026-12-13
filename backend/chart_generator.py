"""Interactive Plotly chart recommendation and generation engine."""

from __future__ import annotations

from typing import Optional, Tuple

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go


def recommend_chart_spec(df: pd.DataFrame) -> Tuple[str, Optional[str], Optional[str]]:
    """Infer a sensible (chart_type, x_col, y_col) from a query result DataFrame."""
    if df is None or df.empty or len(df.columns) < 1:
        return "none", None, None

    numeric_cols = df.select_dtypes(include="number").columns.tolist()
    non_numeric_cols = [c for c in df.columns if c not in numeric_cols]

    # Detect date-like string columns
    date_cols = [
        c for c in non_numeric_cols
        if any(tok in str(c).lower() for tok in ("date", "month", "quarter", "year", "week", "day", "time"))
    ]

    if date_cols and numeric_cols:
        return "line", date_cols[0], numeric_cols[0]

    if non_numeric_cols and numeric_cols:
        x_col = non_numeric_cols[0]
        y_col = numeric_cols[0]
        if df[x_col].nunique(dropna=True) <= 6 and len(df) <= 6 and (df[y_col] >= 0).all():
            return "bar", x_col, y_col
        return "bar", x_col, y_col

    if len(numeric_cols) >= 2:
        return "scatter", numeric_cols[0], numeric_cols[1]

    if len(numeric_cols) == 1:
        return "histogram", numeric_cols[0], None

    return "none", None, None


def build_plotly_chart(
    df: pd.DataFrame,
    chart_type: str = "auto",
    x_col: Optional[str] = None,
    y_col: Optional[str] = None,
    color_col: Optional[str] = None,
    title: str = "Query Results Visualization",
) -> Optional[go.Figure]:
    """Create an interactive Plotly figure from a DataFrame."""
    if df is None or df.empty:
        return None

    inferred_type, inferred_x, inferred_y = recommend_chart_spec(df)
    chosen_type = inferred_type if chart_type == "auto" else chart_type.lower()
    x = x_col or inferred_x
    y = y_col or inferred_y

    if chosen_type == "none":
        return None

    color = color_col if (color_col and color_col in df.columns and color_col != "None") else None

    try:
        if chosen_type == "bar" and x and y and x in df.columns and y in df.columns:
            fig = px.bar(df, x=x, y=y, color=color, title=title, text_auto=True)
        elif chosen_type == "line" and x and y and x in df.columns and y in df.columns:
            fig = px.line(df, x=x, y=y, color=color, title=title, markers=True)
        elif chosen_type == "scatter" and x and y and x in df.columns and y in df.columns:
            fig = px.scatter(df, x=x, y=y, color=color, title=title)
        elif chosen_type == "pie" and x and y and x in df.columns and y in df.columns:
            fig = px.pie(df, names=x, values=y, title=title, hole=0.35)
        elif chosen_type == "histogram" and x and x in df.columns:
            fig = px.histogram(df, x=x, color=color, title=title)
        else:
            return None

        fig.update_layout(
            template="plotly_white",
            margin=dict(l=20, r=20, t=50, b=20),
            height=420,
        )
        return fig
    except Exception:
        return None
