"""Courbe des taux zéro-coupon de la zone euro (BCE), à partir du modèle de Svensson.

Chaque jour ouvré, la BCE estime la courbe des emprunts d'État notés AAA de la zone euro
et publie les 6 paramètres du modèle de Svensson (beta0 à beta3, tau1, tau2). Avec eux,
on obtient le taux zéro-coupon pour n'importe quelle maturité.

Les données sont récupérées sur l'API de la BCE (data-api.ecb.europa.eu) et mises en cache
dans donnees/cache/ : sans connexion, on repart de la dernière réponse enregistrée.
"""

import csv
import io
import json
import logging
import math
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path

URL_BCE = "https://data-api.ecb.europa.eu/service/data/YC/B.U2.EUR.4F.G_N_A.SV_C_YM.{serie}"
PARAMETRES = ["BETA0", "BETA1", "BETA2", "BETA3", "TAU1", "TAU2"]
DOSSIER_CACHE = Path("donnees/cache")

log = logging.getLogger(__name__)


# ------------------------------------------------------------ récupération
def _appeler_bce(serie, requete, essais=5):
    """Une série de la BCE au format CSV → liste de (date, valeur). Réessaie si le serveur sature."""
    url = URL_BCE.format(serie=serie) + requete + "&format=csvdata"
    for essai in range(1, essais + 1):
        try:
            with urllib.request.urlopen(url, timeout=20) as reponse:
                lignes = csv.DictReader(io.StringIO(reponse.read().decode("utf-8")))
                return [(l["TIME_PERIOD"], float(l["OBS_VALUE"])) for l in lignes]
        except urllib.error.HTTPError as e:
            log.warning("BCE : erreur HTTP %s pour %s (essai %d/%d)", e.code, serie, essai, essais)
        except urllib.error.URLError as e:
            log.info("BCE injoignable : %s", e.reason)
            return None
        time.sleep(2 * essai)  # le serveur de la BCE renvoie souvent des erreurs 503 passagères
    return None


def recuperer_parametres(date_obs=None):
    """Paramètres de Svensson d'une date donnée (AAAA-MM-JJ), ou de la dernière date publiée."""
    requete = (f"?startPeriod={date_obs}&endPeriod={date_obs}" if date_obs
               else "?lastNObservations=1")
    params, date_trouvee = {}, None
    for serie in PARAMETRES:
        obs = _appeler_bce(serie, requete)
        if not obs:
            return None
        date_trouvee, params[serie.lower()] = obs[-1]
    return {"date": date_trouvee, **params}


def charger_courbe(date_obs=None, forcer=False):
    """Courbe d'une date : depuis le cache si possible, sinon depuis l'API de la BCE."""
    DOSSIER_CACHE.mkdir(parents=True, exist_ok=True)
    if date_obs and not forcer:
        fichier = DOSSIER_CACHE / f"svensson_{date_obs}.json"
        if fichier.exists():
            return CourbeSvensson.depuis_dict(json.loads(fichier.read_text()))

    params = recuperer_parametres(date_obs)
    if params is None:
        # API indisponible : on prend la courbe en cache la plus proche (ou la plus récente)
        caches = sorted(DOSSIER_CACHE.glob("svensson_*.json"))
        if date_obs:
            caches = [f for f in caches if f.stem.split("_")[1] <= date_obs] or caches
        if not caches:
            raise RuntimeError("Impossible de récupérer la courbe (API BCE injoignable et aucun cache).")
        log.warning("API de la BCE injoignable : utilisation de la courbe en cache %s", caches[-1].name)
        return CourbeSvensson.depuis_dict(json.loads(caches[-1].read_text()))

    (DOSSIER_CACHE / f"svensson_{params['date']}.json").write_text(json.dumps(params, indent=2))
    return CourbeSvensson.depuis_dict(params)


# ------------------------------------------------------------------ courbe
@dataclass
class CourbeSvensson:
    date: str
    beta0: float
    beta1: float
    beta2: float
    beta3: float
    tau1: float
    tau2: float

    @classmethod
    def depuis_dict(cls, d):
        return cls(**{k: d[k] for k in ["date", "beta0", "beta1", "beta2", "beta3", "tau1", "tau2"]})

    def taux_continu(self, t):
        """Taux zéro-coupon en % (composition continue, convention de la BCE) pour une maturité t en années."""
        t = max(t, 1e-6)
        x1, x2 = t / self.tau1, t / self.tau2
        f1 = (1 - math.exp(-x1)) / x1
        return (self.beta0
                + self.beta1 * f1
                + self.beta2 * (f1 - math.exp(-x1))
                + self.beta3 * ((1 - math.exp(-x2)) / x2 - math.exp(-x2)))

    def facteur_actualisation(self, t):
        """Valeur aujourd'hui de 1 € reçu dans t années."""
        return math.exp(-self.taux_continu(t) / 100 * t)

    def taux_zero(self, t):
        """Taux zéro-coupon actuariel annuel (en décimal) : 1 € placé t années devient (1 + Z) ** t."""
        return self.facteur_actualisation(t) ** (-1 / t) - 1

    def taux_forward(self, t1, t2):
        """Taux à terme implicite entre t1 et t2 (actuariel annuel).

        Placer de t=0 à t2, ou placer de 0 à t1 puis réinvestir de t1 à t2 au forward,
        doit rapporter la même chose (sinon il y a un arbitrage) :
            (1 + Z2) ** t2 = (1 + Z1) ** t1 × (1 + F) ** (t2 - t1)
        """
        return (self.facteur_actualisation(t1) / self.facteur_actualisation(t2)) ** (1 / (t2 - t1)) - 1

    def taux_par(self, n):
        """Taux de rendement au pair à n ans : le coupon qui fait coter 100 une obligation de la courbe.

        C'est aussi le taux fixe d'un swap à n ans contre Euribor 12 mois (voir swap.py).
        """
        dfs = [self.facteur_actualisation(i) for i in range(1, n + 1)]
        return (1 - dfs[-1]) / sum(dfs)

    def prix_obligation(self, flux, spread=0.0):
        """Prix (plein) d'une liste de flux (t, montant), actualisés sur la courbe + un spread en %."""
        return sum(cf * math.exp(-(self.taux_continu(t) + spread) / 100 * t) for t, cf in flux)

    def z_spread(self, flux, prix_plein):
        """Écart constant à ajouter à toute la courbe pour retrouver le prix de marché (en %).

        C'est la prime de risque de l'émetteur par rapport à un État AAA, maturité par maturité :
        YIELD = TAUX DE RÉFÉRENCE + SPREAD.
        """
        bas, haut = -5.0, 30.0
        while haut - bas > 1e-8:
            milieu = (bas + haut) / 2
            if self.prix_obligation(flux, milieu) > prix_plein:
                bas = milieu
            else:
                haut = milieu
        return (bas + haut) / 2

    def decaler(self, points_de_base):
        """Courbe déplacée parallèlement (ex. +100 pb = +1 % sur tous les taux)."""
        return CourbeSvensson(self.date, self.beta0 + points_de_base / 100,
                              self.beta1, self.beta2, self.beta3, self.tau1, self.tau2)
