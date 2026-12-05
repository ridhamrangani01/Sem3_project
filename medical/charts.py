"""
Matplotlib charts. Every function returns a Figure; the UI shows it with
st.pyplot(fig). `dark=True` draws charts for dark mode.
"""

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

# Nidaan brand colours first, then a few extra for charts with many parts
PALETTE = ["#7A1F3D", "#E8772E", "#F5B323", "#2E7D5B", "#C9A15A", "#B5446E", "#4F7CAC",
           "#8A7F78"]


def _style(dark):
    return {
        "bg": "#1C1115" if dark else "#FBF6EE",
        "fg": "#F5EDE3" if dark else "#2B1A1F",
        "grid": "#3A2A30" if dark else "#E9DCCB",
    }


def _fig(dark, w=7, h=3.4):
    s = _style(dark)
    fig, ax = plt.subplots(figsize=(w, h))
    fig.patch.set_facecolor(s["bg"])
    _ax_style(ax, s)
    return fig, ax


def _ax_style(ax, s):
    ax.set_facecolor(s["bg"])
    for spine in ("top", "right"):
        ax.spines[spine].set_visible(False)
    for spine in ("left", "bottom"):
        ax.spines[spine].set_color(s["grid"])
    ax.tick_params(colors=s["fg"], labelsize=8)
    ax.title.set_color(s["fg"])
    ax.xaxis.label.set_color(s["fg"])
    ax.yaxis.label.set_color(s["fg"])
    ax.grid(True, color=s["grid"], linewidth=0.6, alpha=0.8)
    ax.set_axisbelow(True)


def _empty(fig, ax, dark, title):
    ax.text(0.5, 0.5, "No data yet", ha="center", va="center",
            color=_style(dark)["fg"], fontsize=11)
    ax.set_xticks([])
    ax.set_yticks([])
    ax.grid(False)
    ax.set_title(title, fontsize=11, loc="left")
    fig.tight_layout()
    return fig


def line(labels, values, title, ylabel="", dark=False, smooth=None, color=0):
    fig, ax = _fig(dark)
    if not len(values) or not any(values):
        return _empty(fig, ax, dark, title)
    x = np.arange(len(values))
    ax.plot(x, values, marker="o", markersize=3, linewidth=1.6, color=PALETTE[color],
            label="Daily")
    ax.fill_between(x, values, alpha=0.12, color=PALETTE[color])
    if smooth is not None:
        ax.plot(x, smooth, linestyle="--", linewidth=1.4, color=PALETTE[2], label="7-day avg")
        ax.legend(fontsize=8, frameon=False, labelcolor=_style(dark)["fg"])
    step = max(1, len(labels) // 8)
    ax.set_xticks(x[::step])
    ax.set_xticklabels([labels[i] for i in range(0, len(labels), step)])
    ax.set_title(title, fontsize=11, loc="left")
    ax.set_ylabel(ylabel)
    fig.tight_layout()
    return fig


def bar(labels, values, title, ylabel="", dark=False, horizontal=False, color=0):
    fig, ax = _fig(dark, h=max(3.4, 0.35 * len(labels) + 1) if horizontal else 3.4)
    if not labels or not any(values):
        return _empty(fig, ax, dark, title)
    if horizontal:
        ax.barh(labels[::-1], values[::-1], color=PALETTE[color])
        ax.grid(axis="y", visible=False)
    else:
        ax.bar(labels, values, color=PALETTE[color])
        ax.grid(axis="x", visible=False)
        if len(labels) > 5:
            plt.setp(ax.get_xticklabels(), rotation=30, ha="right")
    ax.set_title(title, fontsize=11, loc="left")
    ax.set_ylabel(ylabel)
    fig.tight_layout()
    return fig


def pie(labels, values, title, dark=False):
    s = _style(dark)
    fig, ax = plt.subplots(figsize=(4.6, 3.4))
    fig.patch.set_facecolor(s["bg"])
    pairs = [(l, v) for l, v in zip(labels, values) if v]
    if not pairs:
        _ax_style(ax, s)
        return _empty(fig, ax, dark, title)
    labels, values = zip(*pairs)
    wedges, texts, autotexts = ax.pie(values, labels=labels, autopct="%1.0f%%",
                                      colors=PALETTE[:len(values)] * 2, startangle=90,
                                      wedgeprops={"width": 0.45, "edgecolor": s["bg"]},
                                      pctdistance=0.78, textprops={"fontsize": 8})
    for t in texts:
        t.set_color(s["fg"])
    for t in autotexts:
        t.set_color("white")
        t.set_fontsize(7)
    ax.set_title(title, fontsize=11, loc="left", color=s["fg"])
    fig.tight_layout()
    return fig


def stacked_area(labels, series_names, table, title, dark=False):
    """table: 2D array  series x time"""
    fig, ax = _fig(dark)
    if table.size == 0 or not table.any():
        return _empty(fig, ax, dark, title)
    keep = [i for i in range(len(series_names)) if table[i].any()]
    x = np.arange(len(labels))
    ax.stackplot(x, table[keep], labels=[series_names[i] for i in keep],
                 colors=[PALETTE[i] for i in keep], alpha=0.85)
    ax.set_xticks(x)
    ax.set_xticklabels(labels, rotation=30, ha="right")
    ax.legend(fontsize=7, frameon=False, loc="upper left", labelcolor=_style(dark)["fg"])
    ax.set_title(title, fontsize=11, loc="left")
    fig.tight_layout()
    return fig


def histogram(values, title, bins, dark=False, xlabel=""):
    fig, ax = _fig(dark)
    if not len(values):
        return _empty(fig, ax, dark, title)
    ax.hist(values, bins=bins, color=PALETTE[3], edgecolor=_style(dark)["bg"])
    ax.set_title(title, fontsize=11, loc="left")
    ax.set_xlabel(xlabel)
    ax.grid(axis="x", visible=False)
    fig.tight_layout()
    return fig
