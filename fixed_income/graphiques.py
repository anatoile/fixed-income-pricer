"""Graphiques matplotlib, enregistrés en PNG dans graphiques/."""

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

DOSSIER = Path("graphiques")
BLEU, ORANGE, VERT = "#257de0", "#f47230", "#00b894"
GRIS = "#555555"

plt.rcParams.update({
    "figure.dpi": 120,
    "font.size": 10,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "axes.edgecolor": "#bbbbbb",
    "axes.grid": True,
    "grid.color": "#e6e6e6",
    "grid.linewidth": 0.8,
    "axes.titleweight": "bold",
    "axes.titlelocation": "left",
    "xtick.color": GRIS,
    "ytick.color": GRIS,
})


def _enregistrer(fig, nom):
    DOSSIER.mkdir(exist_ok=True)
    chemin = DOSSIER / nom
    fig.savefig(chemin, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    return chemin


def _etiquette_fin(ax, x, y, texte):
    ax.annotate(texte, xy=(x, y), xytext=(6, 0), textcoords="offset points",
                va="center", fontsize=9, color="#222222")


def prix_yield_et_approximations(obligation, y0, date_valo):
    """Vraie courbe prix-yield contre les approximations par la sensibilité et par sensibilité + convexité."""
    chocs = np.linspace(-0.03, 0.03, 121)
    p0 = obligation.prix_plein(y0, date_valo)
    vrai = [obligation.prix_plein(y0 + dy, date_valo) for dy in chocs]
    duration = [p0 + obligation.variation_estimee(y0, dy, date_valo) for dy in chocs]
    convexite = [p0 + obligation.variation_estimee(y0, dy, date_valo, True) for dy in chocs]
    x = (y0 + chocs) * 100

    fig, ax = plt.subplots(figsize=(10, 5))
    ax.plot(x, vrai, color=BLEU, linewidth=2.5, label="Prix réel")
    ax.plot(x, duration, color=ORANGE, linewidth=2, linestyle="--", label="Approximation par la sensibilité")
    ax.plot(x, convexite, color=VERT, linewidth=2, linestyle=":", label="Sensibilité + convexité")
    ax.scatter([y0 * 100], [p0], color="#222222", s=40, zorder=5)
    ax.annotate(f"  Aujourd'hui : yield {y0 * 100:.2f} %, prix {p0:.2f}", xy=(y0 * 100, p0),
                xytext=(10, 12), textcoords="offset points", fontsize=9)
    ax.set_title(f"{obligation.nom} : relation prix-yield")
    ax.set_xlabel("Yield (%)", color=GRIS)
    ax.set_ylabel("Prix payé (pour 100 de nominal)", color=GRIS)
    ax.legend(frameon=False)
    fig.tight_layout()
    return _enregistrer(fig, "prix_yield.png")


def sensibilite_selon_maturite(obligations, date_valo, y0=0.03):
    """Variation de prix en % pour un même choc de taux : plus la duration est longue, plus ça bouge."""
    chocs = np.linspace(-0.02, 0.02, 81)
    fig, ax = plt.subplots(figsize=(10, 5))
    for obligation, couleur in zip(obligations, [BLEU, ORANGE, VERT]):
        p0 = obligation.prix_plein(y0, date_valo)
        variation = [(obligation.prix_plein(y0 + dy, date_valo) / p0 - 1) * 100 for dy in chocs]
        d = obligation.duration(y0, date_valo)
        ax.plot(chocs * 100, variation, color=couleur, linewidth=2, label=f"{obligation.nom} (duration {d:.1f} ans)")
        ax.annotate(obligation.nom, xy=(chocs[-1] * 100, variation[-1]), xytext=(6, 0),
                    textcoords="offset points", va="center", fontsize=9)
    ax.axhline(0, color="#999999", linewidth=1)
    ax.axvline(0, color="#999999", linewidth=1)
    ax.set_title("Même choc de taux, impact très différent selon la duration")
    ax.set_xlabel("Variation des taux (points de %)", color=GRIS)
    ax.set_ylabel("Variation du prix (%)", color=GRIS)
    ax.legend(frameon=False, loc="upper right")
    ax.margins(x=0.12)
    fig.tight_layout()
    return _enregistrer(fig, "sensibilite_maturites.png")


def courbe_des_taux(courbe):
    """Taux zéro-coupon, taux au pair (= taux de swap) et taux forward 1 an."""
    t = np.linspace(0.25, 30, 240)
    zero = [courbe.taux_zero(x) * 100 for x in t]
    annees = np.arange(1, 31)
    par = [courbe.taux_par(n) * 100 for n in annees]
    forward = [courbe.taux_forward(n - 1, n) * 100 if n > 1 else courbe.taux_zero(1) * 100 for n in annees]

    fig, ax = plt.subplots(figsize=(10, 5))
    ax.plot(t, zero, color=BLEU, linewidth=2.5, label="Taux zéro-coupon")
    ax.plot(annees, par, color=ORANGE, linewidth=2, marker="o", markersize=4, label="Taux au pair (= taux de swap)")
    ax.plot(annees, forward, color=VERT, linewidth=2, linestyle="--", label="Taux forward 1 an dans n − 1 ans")
    for serie, x, nom in [(zero, t[-1], "zéro-coupon"), (par, annees[-1], "au pair"), (forward, annees[-1], "forward 1 an")]:
        _etiquette_fin(ax, x, serie[-1], nom)
    ax.set_title(f"Courbe des taux des États AAA de la zone euro (BCE, {courbe.date})")
    ax.set_xlabel("Maturité (années)", color=GRIS)
    ax.set_ylabel("Taux (%)", color=GRIS)
    ax.legend(frameon=False, loc="lower right")
    ax.margins(x=0.1)
    fig.tight_layout()
    return _enregistrer(fig, "courbe_des_taux.png")


def valeur_swap_selon_choc(swap, date_valo, courbe, euribor_fixe):
    """Valeur du swap si toute la courbe se déplace de −200 à +200 points de base."""
    chocs = np.arange(-200, 201, 10)
    valeurs = [swap.valeur(date_valo, courbe.decaler(c), euribor_fixe) / 1e3 for c in chocs]
    v0 = swap.valeur(date_valo, courbe, euribor_fixe) / 1e3

    fig, ax = plt.subplots(figsize=(10, 5))
    ax.plot(chocs, valeurs, color=BLEU, linewidth=2.5)
    ax.axhline(0, color="#999999", linewidth=1)
    ax.scatter([0], [v0], color="#222222", s=40, zorder=5)
    ax.annotate(f"  Aujourd'hui : {v0:+,.0f} k€".replace(",", " "), xy=(0, v0), xytext=(8, -14),
                textcoords="offset points", fontsize=9)
    sens = "payeur du fixe" if swap.payeur_fixe else "receveur du fixe"
    ax.set_title(f"Swap {swap.maturite} ans {sens} : valeur selon un déplacement de la courbe")
    ax.set_xlabel("Déplacement parallèle de la courbe (points de base)", color=GRIS)
    ax.set_ylabel("Valeur du swap (milliers d'euros)", color=GRIS)
    fig.tight_layout()
    return _enregistrer(fig, "swap_choc_de_taux.png")
