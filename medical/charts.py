"""
Matplotlib charts  (Unit 10.1)

Every function returns a Figure. In Streamlit we show it with st.pyplot(fig).
Plots: line (markers / colors / linestyles), scatter, bar, histogram, pie,
area, grid, subplots.
"""

import matplotlib

matplotlib.use("Agg")          # draw without opening a window
import matplotlib.pyplot as plt  # noqa: E402

from medical.utils import BLOOD_GROUPS, WEEK_DAYS  # noqa: E402

COLORS = ["#4C72B0", "#55A868", "#C44E52", "#8172B2", "#CCB974", "#64B5CD",
          "#E17C05", "#8C8C8C"]


def count_by(values):
    """Count how many times each value appears (dict.get)."""
    counts = {}
    for v in values:
        counts[v] = counts.get(v, 0) + 1
    return counts


def _empty(ax, text="No data yet"):
    ax.text(0.5, 0.5, text, ha="center", va="center", fontsize=12, color="gray")
    ax.set_xticks([])
    ax.set_yticks([])


def appointments_line(daily, title="Appointments - last 28 days"):
    fig, ax = plt.subplots(figsize=(8, 3.5))
    days = list(range(1, len(daily) + 1))
    ax.plot(days, daily, marker="o", color="green", linestyle="--", linewidth=1.5,
            label="Appointments")
    ax.set_title(title)
    ax.set_xlabel("Day")
    ax.set_ylabel("Count")
    ax.grid(True, alpha=0.3)
    ax.legend()
    fig.tight_layout()
    return fig


def patients_per_doctor_bar(names, counts):
    fig, ax = plt.subplots(figsize=(8, 3.5))
    if not names:
        _empty(ax)
    else:
        ax.bar(names, counts, color=COLORS[0])
        ax.set_title("Appointments per doctor")
        ax.set_ylabel("Appointments")
        ax.tick_params(axis="x", rotation=30)
        ax.grid(True, axis="y", alpha=0.3)
    fig.tight_layout()
    return fig


def blood_group_pie(patients):
    fig, ax = plt.subplots(figsize=(5, 5))
    counts = count_by(p.blood_group for p in patients)
    labels = [g for g in BLOOD_GROUPS if counts.get(g, 0) > 0]
    if not labels:
        _empty(ax)
    else:
        ax.pie([counts[g] for g in labels], labels=labels, autopct="%1.1f%%",
               colors=COLORS[:len(labels)], startangle=90)
        ax.set_title("Patients by blood group")
    fig.tight_layout()
    return fig


def gender_pie(patients):
    fig, ax = plt.subplots(figsize=(5, 5))
    counts = count_by(p.gender for p in patients)
    if not counts:
        _empty(ax)
    else:
        ax.pie(list(counts.values()), labels=list(counts.keys()), autopct="%1.1f%%",
               colors=COLORS[:len(counts)], explode=[0.05] * len(counts))
        ax.set_title("Patients by gender")
    fig.tight_layout()
    return fig


def age_histogram(ages):
    fig, ax = plt.subplots(figsize=(6, 3.5))
    if len(ages) == 0:
        _empty(ax)
    else:
        ax.hist(ages, bins=range(0, 101, 10), color="#4C72B0", edgecolor="white")
        ax.set_title("Patient age distribution")
        ax.set_xlabel("Age")
        ax.set_ylabel("Patients")
        ax.grid(True, axis="y", alpha=0.3)
    fig.tight_layout()
    return fig


def age_vs_bill_scatter(bills):
    fig, ax = plt.subplots(figsize=(6, 3.5))
    if not bills:
        _empty(ax)
    else:
        ages = [b["age"] for b in bills]
        totals = [float(b["total"]) for b in bills]
        ax.scatter(ages, totals, color="#C44E52", marker="x")
        ax.set_title("Patient age vs bill amount")
        ax.set_xlabel("Age")
        ax.set_ylabel("Bill (Rs.)")
        ax.grid(True, alpha=0.3)
    fig.tight_layout()
    return fig


def revenue_area(dates, amounts):
    fig, ax = plt.subplots(figsize=(8, 3.5))
    if not dates:
        _empty(ax)
    else:
        x = list(range(len(dates)))
        ax.fill_between(x, amounts, color="#55A868", alpha=0.4)
        ax.plot(x, amounts, color="#55A868", marker=".")
        step = max(1, len(dates) // 7)
        ax.set_xticks(x[::step])
        ax.set_xticklabels([d.strftime("%d %b") for d in dates][::step])
        ax.set_title("Daily revenue")
        ax.set_ylabel("Rs.")
        ax.grid(True, alpha=0.3)
    fig.tight_layout()
    return fig


def weekday_heatmap(matrix, doctor_names):
    fig, ax = plt.subplots(figsize=(8, 0.5 * max(len(doctor_names), 3) + 1))
    if matrix.size == 0:
        _empty(ax)
    else:
        im = ax.imshow(matrix, cmap="Blues", aspect="auto")
        ax.set_xticks(range(7))
        ax.set_xticklabels(WEEK_DAYS)
        ax.set_yticks(range(len(doctor_names)))
        ax.set_yticklabels(doctor_names)
        for i in range(matrix.shape[0]):
            for j in range(matrix.shape[1]):
                ax.text(j, i, matrix[i, j], ha="center", va="center", fontsize=9)
        fig.colorbar(im, ax=ax)
        ax.set_title("Appointments by doctor and week-day")
    fig.tight_layout()
    return fig


def dashboard_grid(daily, patients, ages, doctor_names, doctor_counts):
    """2 x 2 subplots in one figure."""
    fig, axes = plt.subplots(2, 2, figsize=(11, 7))

    axes[0, 0].plot(range(1, len(daily) + 1), daily, marker="o", color="green",
                    linestyle="--")
    axes[0, 0].set_title("Appointments - last 28 days")
    axes[0, 0].grid(True, alpha=0.3)

    if doctor_names:
        axes[0, 1].bar(doctor_names, doctor_counts, color=COLORS[0])
        axes[0, 1].tick_params(axis="x", rotation=30)
    else:
        _empty(axes[0, 1])
    axes[0, 1].set_title("Appointments per doctor")

    counts = count_by(p.blood_group for p in patients)
    labels = [g for g in BLOOD_GROUPS if counts.get(g, 0) > 0]
    if labels:
        axes[1, 0].pie([counts[g] for g in labels], labels=labels,
                       autopct="%1.0f%%", colors=COLORS[:len(labels)])
    else:
        _empty(axes[1, 0])
    axes[1, 0].set_title("Blood groups")

    if len(ages):
        axes[1, 1].hist(ages, bins=range(0, 101, 10), color=COLORS[3],
                        edgecolor="white")
    else:
        _empty(axes[1, 1])
    axes[1, 1].set_title("Age distribution")

    fig.tight_layout()
    return fig
