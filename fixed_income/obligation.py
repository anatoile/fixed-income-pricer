"""Pricer d'obligation à taux fixe : prix, yield, duration, sensibilité, convexité, PVBP.

Conventions (celles du marché obligataire en euros) :
- coupon annuel, remboursement in fine au pair (obligation « vanille ») ;
- taux actuariel annuel : chaque flux est actualisé par (1 + y) ** t, t en années ;
- coupon couru calculé au prorata des jours écoulés depuis le dernier coupon (Act/Act).
"""

from dataclasses import dataclass
from datetime import date

from dateutil.relativedelta import relativedelta


@dataclass
class Obligation:
    coupon: float              # taux de coupon annuel en %, ex. 4.0 pour 4 %
    echeance: date             # date de remboursement
    nominal: float = 100.0     # les prix sont exprimés en % du nominal
    nom: str = "Obligation"
    date_call: date = None     # optionnel : l'émetteur peut rembourser par anticipation à cette date…
    prix_call: float = 100.0   # … à ce prix

    # ------------------------------------------------------------------ flux
    def dates_coupons(self, date_valo, jusqu_a=None):
        """Dates des coupons restant à venir après date_valo (en remontant depuis l'échéance)."""
        fin = jusqu_a or self.echeance
        dates, d = [], fin
        while d > date_valo:
            dates.append(d)
            d -= relativedelta(years=1)
        return sorted(dates), d  # d = date du dernier coupon déjà payé

    def coupon_couru(self, date_valo):
        """Part du prochain coupon déjà « gagnée » par le vendeur (au prorata des jours)."""
        prochaines, dernier = self.dates_coupons(date_valo)
        fraction = (date_valo - dernier).days / (prochaines[0] - dernier).days
        return self.coupon * fraction

    def flux(self, date_valo, jusqu_a=None, remboursement=None):
        """Liste de (t en années, montant). Le dernier flux contient le remboursement."""
        dates, dernier = self.dates_coupons(date_valo, jusqu_a)
        # temps jusqu'au premier coupon : fraction de la période en cours, puis +1 an par coupon
        t0 = (dates[0] - date_valo).days / (dates[0] - dernier).days
        flux = [(t0 + i, self.coupon) for i in range(len(dates))]
        t_fin, c = flux[-1]
        flux[-1] = (t_fin, c + (remboursement if remboursement is not None else self.nominal))
        return flux

    # ----------------------------------------------------------- prix / yield
    @staticmethod
    def _actualiser(flux, y):
        return sum(cf / (1 + y) ** t for t, cf in flux)

    def prix_plein(self, y, date_valo):
        """Prix « plein coupon » (dirty) : ce que l'acheteur paie réellement."""
        return self._actualiser(self.flux(date_valo), y)

    def prix(self, y, date_valo):
        """Prix « pied de coupon » (clean) : celui qui est coté par les market makers."""
        return self.prix_plein(y, date_valo) - self.coupon_couru(date_valo)

    @staticmethod
    def _yield_par_dichotomie(flux, prix_plein, bas=-0.05, haut=0.50, precision=1e-10):
        """Cherche le taux y tel que (somme des flux actualisés à y) = prix payé.

        Il n'existe pas de formule fermée : on procède « à tâtons », mais méthodiquement.
        Le prix est décroissant en y, donc on coupe l'intervalle en deux à chaque étape.
        """
        while haut - bas > precision:
            milieu = (bas + haut) / 2
            if Obligation._actualiser(flux, milieu) > prix_plein:
                bas = milieu    # prix trop élevé → il faut un taux plus haut
            else:
                haut = milieu
        return (bas + haut) / 2

    def yield_depuis_prix(self, prix, date_valo):
        """Yield to maturity à partir du prix coté (pied de coupon)."""
        prix_plein = prix + self.coupon_couru(date_valo)
        return self._yield_par_dichotomie(self.flux(date_valo), prix_plein)

    def yield_to_call(self, prix, date_valo):
        """Yield si l'émetteur exerce son call (remboursement anticipé au prix de call)."""
        if self.date_call is None or self.date_call <= date_valo:
            return None
        prix_plein = prix + self.coupon_couru(date_valo)
        flux = self.flux(date_valo, jusqu_a=self.date_call, remboursement=self.prix_call)
        return self._yield_par_dichotomie(flux, prix_plein)

    def yield_to_worst(self, prix, date_valo):
        """Le plus faible des deux : l'investisseur doit supposer le scénario le moins favorable."""
        candidats = [self.yield_depuis_prix(prix, date_valo), self.yield_to_call(prix, date_valo)]
        return min(y for y in candidats if y is not None)

    # ------------------------------------------------------ mesures de risque
    def duration(self, y, date_valo):
        """Duration de Macaulay : durée de vie moyenne des flux, pondérée par leur valeur actuelle."""
        flux = self.flux(date_valo)
        return sum(t * cf / (1 + y) ** t for t, cf in flux) / self._actualiser(flux, y)

    def sensibilite(self, y, date_valo):
        """Sensibilité (duration modifiée) : variation du prix en % pour +1 point de taux."""
        return self.duration(y, date_valo) / (1 + y)

    def convexite(self, y, date_valo):
        """Courbure de la relation prix-yield (dérivée seconde du prix, rapportée au prix)."""
        flux = self.flux(date_valo)
        return (sum(t * (t + 1) * cf / (1 + y) ** (t + 2) for t, cf in flux)
                / self._actualiser(flux, y))

    def pvbp(self, y, date_valo):
        """Price Value of a Basis Point : perte de prix (pour 100 de nominal) si le taux monte de 0,01 %."""
        return self.sensibilite(y, date_valo) * self.prix_plein(y, date_valo) / 10_000

    def variation_estimee(self, y, dy, date_valo, avec_convexite=False):
        """Variation de prix (plein) estimée pour un choc de taux dy (ex. 0.01 pour +1 %)."""
        p = self.prix_plein(y, date_valo)
        variation = -self.sensibilite(y, date_valo) * dy * p
        if avec_convexite:
            variation += 0.5 * self.convexite(y, date_valo) * dy ** 2 * p
        return variation

    def analyse(self, prix, date_valo):
        """Toutes les mesures d'un coup, à partir du prix coté."""
        y = self.yield_depuis_prix(prix, date_valo)
        resultat = {
            "Prix coté (pied de coupon)": f"{prix:.3f}",
            "Coupon couru": f"{self.coupon_couru(date_valo):.3f}",
            "Prix payé (plein coupon)": f"{prix + self.coupon_couru(date_valo):.3f}",
            "Yield to maturity": f"{y * 100:.3f} %",
            "Duration de Macaulay": f"{self.duration(y, date_valo):.2f} ans",
            "Sensibilité": f"{self.sensibilite(y, date_valo):.2f}",
            "Convexité": f"{self.convexite(y, date_valo):.2f}",
            "PVBP (pour 100 de nominal)": f"{self.pvbp(y, date_valo):.4f}",
        }
        if self.date_call:
            resultat["Yield to call"] = f"{self.yield_to_call(prix, date_valo) * 100:.3f} %"
            resultat["Yield to worst"] = f"{self.yield_to_worst(prix, date_valo) * 100:.3f} %"
        return y, resultat
