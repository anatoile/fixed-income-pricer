"""Swap de taux d'intérêt (IRS) : taux fixe contre Euribor 12 mois.

Deux méthodes de valorisation, qui doivent donner le même résultat :
- méthode obligataire : swap = obligation à taux variable − obligation à taux fixe
  (on ajoute fictivement le nominal aux deux jambes, il s'annule) ;
- méthode actuarielle : on estime les Euribor futurs par les taux forward de la courbe,
  puis on actualise chaque flux d'intérêt avec les taux zéro-coupon.
"""

from dataclasses import dataclass
from datetime import date

from dateutil.relativedelta import relativedelta

JOURS_PAR_AN = 365


def euribor_12m(courbe):
    """Taux 12 mois (simple) déduit de la courbe : 1 € placé un an rapporte 1/DF(1) − 1."""
    return 1 / courbe.facteur_actualisation(1) - 1


@dataclass
class Swap:
    nominal: float
    taux_fixe: float          # en décimal, ex. 0.025 pour 2,5 %
    date_debut: date
    maturite: int             # en années
    payeur_fixe: bool = True  # payeur = paie le fixe, reçoit l'Euribor (gagne si les taux montent)

    def dates_paiement(self):
        return [self.date_debut + relativedelta(years=i) for i in range(1, self.maturite + 1)]

    def flux_restants(self, date_valo, courbe):
        """Dates restantes, temps en années depuis date_valo et facteurs d'actualisation."""
        dates = [d for d in self.dates_paiement() if d > date_valo]
        temps = [(d - date_valo).days / JOURS_PAR_AN for d in dates]
        dfs = [courbe.facteur_actualisation(t) for t in temps]
        return dates, temps, dfs

    def valoriser(self, date_valo, courbe, euribor_fixe):
        """Valeur du swap à date_valo.

        euribor_fixe : Euribor 12 mois fixé au début de la période en cours. Il est déjà connu,
        c'est le seul flux variable certain ; tous les suivants sont inconnus.
        """
        dates, temps, dfs = self.flux_restants(date_valo, courbe)
        n, k = self.nominal, self.taux_fixe

        # --- Méthode obligataire
        jambe_fixe = n * (k * sum(dfs) + dfs[-1])          # obligation à taux fixe k
        jambe_variable = n * (1 + euribor_fixe) * dfs[0]   # un FRN revient au pair à chaque refixation

        # --- Méthode actuarielle (sans les nominaux)
        forwards = [euribor_fixe] + [dfs[i - 1] / dfs[i] - 1 for i in range(1, len(dfs))]
        interets_variables = n * sum(f * df for f, df in zip(forwards, dfs))
        interets_fixes = n * k * sum(dfs)

        valeur_obligataire = jambe_variable - jambe_fixe
        valeur_actuarielle = interets_variables - interets_fixes
        signe = 1 if self.payeur_fixe else -1

        return {
            "dates": dates,
            "temps": temps,
            "facteurs": dfs,
            "forwards": forwards,
            "jambe_fixe": jambe_fixe,
            "jambe_variable": jambe_variable,
            "valeur_obligataire": signe * valeur_obligataire,
            "valeur_actuarielle": signe * valeur_actuarielle,
        }

    def valeur(self, date_valo, courbe, euribor_fixe):
        return self.valoriser(date_valo, courbe, euribor_fixe)["valeur_actuarielle"]

    def dv01(self, date_valo, courbe, euribor_fixe):
        """Variation de valeur du swap si toute la courbe monte de 1 point de base (0,01 %)."""
        return (self.valeur(date_valo, courbe.decaler(1), euribor_fixe)
                - self.valeur(date_valo, courbe, euribor_fixe))
