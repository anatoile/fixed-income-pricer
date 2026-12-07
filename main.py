"""Pricer Fixed Income : obligations à taux fixe, courbe des taux BCE et swap de taux.

Exemples (à lancer depuis la racine du projet) :
    python main.py tout
    python main.py obligation
    python main.py obligation --coupon 3 --echeance 2034-11-25 --prix 98.5
    python main.py courbe
    python main.py swap
    python main.py graphiques
"""

import argparse
import logging
from datetime import date
from pathlib import Path

from fixed_income import graphiques
from fixed_income.courbe import charger_courbe as _charger_courbe
from fixed_income.obligation import Obligation
from fixed_income.swap import Swap, euribor_12m

# Le swap d'exemple : conclu le 2 juin 2025, une refixation de l'Euribor le 2 juin 2026
DATE_SWAP = "2025-06-02"
DATE_REFIXATION = "2026-06-02"
NOMINAL_SWAP = 10_000_000
# Fixations réelles de l'Euribor 12 mois (publiées par l'EMMI) aux dates de refixation du swap
EURIBOR_12M = {"2025-06-02": 0.02057, "2026-06-02": 0.02786}


_courbes = {}


def charger_courbe(date_obs=None, forcer=False):
    """Une seule récupération par courbe et par exécution (évite de rappeler l'API à chaque étape)."""
    if date_obs not in _courbes or forcer:
        _courbes[date_obs] = _charger_courbe(date_obs, forcer)
    return _courbes[date_obs]


def configurer_logs():
    Path("logs").mkdir(exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
        handlers=[logging.FileHandler("logs/projet.log", encoding="utf-8")],
    )
    console = logging.StreamHandler()
    console.setLevel(logging.WARNING)
    console.setFormatter(logging.Formatter("[%(levelname)s] %(message)s"))
    logging.getLogger().addHandler(console)


def en_date(texte):
    return date.fromisoformat(texte)


def afficher(titre, lignes):
    print(f"\n=== {titre} ===")
    for cle, valeur in lignes.items():
        print(f"  {cle:<38}{valeur}")


def euros(x):
    return f"{x:+,.0f} €".replace(",", " ")


# ---------------------------------------------------------------- obligation
def exemples_obligations():
    """Les obligations utilisées dans les démonstrations (prix fictifs, à titre d'illustration)."""
    return {
        # Exemple du cours : coupon 4 %, échéance 01/10/2030, cotée 99,90 / 100,25
        "corporate": (Obligation(4.0, date(2030, 10, 1), nom="Obligation corporate 4 % 2030"), 99.90, 100.25),
        # Obligation high yield remboursable par anticipation (call) au pair en 2028
        "callable": (Obligation(6.0, date(2031, 6, 1), nom="Obligation high yield 6 % 2031 callable 2028",
                                date_call=date(2028, 6, 1), prix_call=100.0), 101.0, None),
    }


def analyser_obligation(obligation, prix, date_valo, courbe, prix_ask=None):
    y, lignes = obligation.analyse(prix, date_valo)
    if prix_ask is not None:
        y_ask = obligation.yield_depuis_prix(prix_ask, date_valo)
        lignes["Yield à l'achat (prix ask)"] = f"{y_ask * 100:.3f} %"
        lignes["Écart bid/ask exprimé en yield"] = f"{(y - y_ask) * 10_000:.1f} pb"
    # Comparaison avec un État AAA : yield = taux de référence + spread
    flux = obligation.flux(date_valo)
    prix_plein = prix + obligation.coupon_couru(date_valo)
    lignes["Prix théorique sur la courbe AAA"] = f"{courbe.prix_obligation(flux) - obligation.coupon_couru(date_valo):.3f}"
    lignes["Z-spread vs courbe AAA"] = f"{courbe.z_spread(flux, prix_plein) * 100:.0f} pb"
    afficher(f"{obligation.nom} — au {date_valo:%d/%m/%Y}", lignes)


def action_obligation(args):
    courbe = charger_courbe()
    date_valo = en_date(courbe.date)
    if args.coupon is not None:
        obligation = Obligation(args.coupon, en_date(args.echeance), nom=f"Obligation {args.coupon} % {args.echeance}",
                                date_call=en_date(args.date_call) if args.date_call else None,
                                prix_call=args.prix_call)
        analyser_obligation(obligation, args.prix, date_valo, courbe)
        return
    for obligation, bid, ask in exemples_obligations().values():
        analyser_obligation(obligation, bid, date_valo, courbe, prix_ask=ask)

    # Démonstration du chapitre 3 : un choc de +1 % sur une obligation 10 ans au pair
    o = Obligation(4.0, date(date_valo.year + 10, date_valo.month, date_valo.day), nom="4 % 10 ans au pair")
    p0, p1 = o.prix_plein(0.04, date_valo), o.prix_plein(0.05, date_valo)
    afficher("Choc de +1 % sur une obligation 4 % 10 ans achetée au pair", {
        "Prix réel après le choc": f"{p1:.2f}  ({p1 - p0:+.2f})",
        "Estimation par la sensibilité": f"{p0 + o.variation_estimee(0.04, 0.01, date_valo):.2f}",
        "Estimation sensibilité + convexité": f"{p0 + o.variation_estimee(0.04, 0.01, date_valo, True):.2f}",
    })


# -------------------------------------------------------------------- courbe
def action_courbe(args):
    courbe = charger_courbe(forcer=args.forcer)
    print(f"\n=== Courbe des États AAA de la zone euro — BCE, {courbe.date} ===")
    print(f"  {'Maturité':<10}{'Zéro-coupon':>13}{'Taux au pair':>14}{'Forward 1 an':>14}")
    for n in [1, 2, 3, 5, 7, 10, 15, 20, 30]:
        forward = courbe.taux_forward(n - 1, n) if n > 1 else courbe.taux_zero(1)
        print(f"  {str(n) + ' an' + ('s' if n > 1 else ''):<10}{courbe.taux_zero(n) * 100:>12.3f}%"
              f"{courbe.taux_par(n) * 100:>13.3f}%{forward * 100:>13.3f}%")
    pente = (courbe.taux_zero(10) - courbe.taux_zero(2)) * 10_000
    print(f"\n  Pente 2 ans – 10 ans : {pente:+.0f} pb "
          f"({'courbe croissante' if pente > 0 else 'courbe inversée'})")


# ---------------------------------------------------------------------- swap
def action_swap(args):
    courbe_debut = charger_courbe(DATE_SWAP)
    courbe_refix = charger_courbe(DATE_REFIXATION)
    courbe = charger_courbe()
    date_valo = en_date(courbe.date)

    taux_fixe = courbe_debut.taux_par(5)
    swap = Swap(NOMINAL_SWAP, taux_fixe, en_date(DATE_SWAP), 5, payeur_fixe=True)
    euribor_fixe = EURIBOR_12M[DATE_REFIXATION]
    r = swap.valoriser(date_valo, courbe, euribor_fixe)
    dv01 = swap.dv01(date_valo, courbe, euribor_fixe)
    taux_actuel = courbe.taux_par(4)

    afficher("Swap payeur 5 ans conclu le 02/06/2025 (nominal 10 M€)", {
        "Taux fixe payé (taux de swap du jour)": f"{taux_fixe * 100:.3f} %",
        "Euribor 12 mois fixé le 02/06/2025": f"{EURIBOR_12M[DATE_SWAP] * 100:.3f} %",
        "Euribor 12 mois fixé le 02/06/2026": f"{euribor_fixe * 100:.3f} %",
        "Taux 1 an AAA le 02/06/2026": f"{euribor_12m(courbe_refix) * 100:.3f} %",
        "Valeur à la signature": "0 € (par construction)",
    })
    print(f"\n  Revalorisation au {date_valo:%d/%m/%Y} — flux restants :")
    print(f"  {'Date':<12}{'t (ans)':>9}{'Facteur act.':>14}{'Euribor / forward':>19}")
    for d, t, df, f in zip(r["dates"], r["temps"], r["facteurs"], r["forwards"]):
        print(f"  {d:%d/%m/%Y}  {t:>8.3f}{df:>14.5f}{f * 100:>18.3f}%")

    gagnant, perdant = ("le payeur du fixe", "le receveur du fixe")
    if r["valeur_actuarielle"] < 0:
        gagnant, perdant = perdant, gagnant
    afficher(f"Valeur du swap au {date_valo:%d/%m/%Y}", {
        "Jambe fixe (obligation à taux fixe)": f"{r['jambe_fixe']:,.0f} €".replace(",", " "),
        "Jambe variable (FRN, revient au pair)": f"{r['jambe_variable']:,.0f} €".replace(",", " "),
        "Valeur — méthode obligataire": euros(r["valeur_obligataire"]),
        "Valeur — méthode actuarielle": euros(r["valeur_actuarielle"]),
        "Taux de swap 4 ans aujourd'hui": f"{taux_actuel * 100:.3f} %",
        "Swap gagnant pour": gagnant,
        "Soulte pour sortir du swap": f"{abs(r['valeur_actuarielle']):,.0f}".replace(",", " ") + f" €, versée par {perdant}",
        "DV01 (+1 pb sur toute la courbe)": euros(dv01),
    })

    afficher("Taux de swap à la date du jour (fixe annuel contre Euribor 12 mois)", {
        f"{n} ans": f"{courbe.taux_par(n) * 100:.3f} %" for n in [2, 5, 10, 30]
    })


# ---------------------------------------------------------------- graphiques
def action_graphiques(args):
    courbe = charger_courbe()
    date_valo = en_date(courbe.date)
    dans = lambda annees: date(date_valo.year + annees, date_valo.month, date_valo.day)
    dix_ans = Obligation(4.0, dans(10), nom="Obligation 4 % 10 ans")
    zero_coupon = Obligation(0.0, dans(10), nom="Zéro-coupon 10 ans")
    deux_ans = Obligation(4.0, dans(2), nom="Obligation 4 % 2 ans")

    swap = Swap(NOMINAL_SWAP, charger_courbe(DATE_SWAP).taux_par(5), en_date(DATE_SWAP), 5)

    for chemin in (
        graphiques.prix_yield_et_approximations(dix_ans, 0.04, date_valo),
        graphiques.sensibilite_selon_maturite([deux_ans, dix_ans, zero_coupon], date_valo),
        graphiques.courbe_des_taux(courbe),
        graphiques.valeur_swap_selon_choc(swap, date_valo, courbe, EURIBOR_12M[DATE_REFIXATION]),
    ):
        print(f"Graphique enregistré : {chemin}")


def action_tout(args):
    action_obligation(args)
    action_courbe(args)
    action_swap(args)
    print()
    action_graphiques(args)


def main():
    parser = argparse.ArgumentParser(description="Pricer Fixed Income : obligations, courbe BCE, swap de taux")
    sous = parser.add_subparsers(dest="commande")

    p_obl = sous.add_parser("obligation", help="prix, yield, duration… (exemples ou votre obligation)")
    p_obl.add_argument("--coupon", type=float, help="coupon annuel en %%, ex. 3.5")
    p_obl.add_argument("--echeance", help="date d'échéance AAAA-MM-JJ")
    p_obl.add_argument("--prix", type=float, help="prix coté pied de coupon, ex. 98.75")
    p_obl.add_argument("--date-call", help="date de call éventuelle AAAA-MM-JJ")
    p_obl.add_argument("--prix-call", type=float, default=100.0)

    p_courbe = sous.add_parser("courbe", help="courbe zéro-coupon, taux au pair et forwards (BCE)")
    p_courbe.add_argument("--forcer", action="store_true", help="rappeler l'API même si un cache existe")
    sous.add_parser("swap", help="valorisation d'un swap de taux")
    sous.add_parser("graphiques", help="générer les graphiques PNG")
    p_tout = sous.add_parser("tout", help="tout enchaîner")
    p_tout.set_defaults(coupon=None, forcer=False)

    args = parser.parse_args()
    actions = {"obligation": action_obligation, "courbe": action_courbe, "swap": action_swap,
               "graphiques": action_graphiques, "tout": action_tout}
    if args.commande not in actions:
        parser.print_help()
        return
    if args.commande == "obligation" and args.coupon is not None and not (args.echeance and args.prix):
        parser.error("avec --coupon, il faut aussi --echeance et --prix")

    configurer_logs()
    try:
        actions[args.commande](args)
    except RuntimeError as e:
        print(f"Erreur : {e}")


if __name__ == "__main__":
    main()
