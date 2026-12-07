# Fixed Income Pricer — Bonds, ECB Yield Curve & Interest Rate Swaps

Un pricer de produits de taux en Python, en deux parties :

1. **Obligations à taux fixe** : prix, yield, duration, sensibilité, convexité, PVBP, yield to call et yield to worst.
2. **Courbe des taux et swap** : la courbe zéro-coupon de la BCE (États notés AAA de la zone euro) est récupérée par API. Elle sert à calculer les taux forward et les taux de swap, puis à valoriser un vrai swap de taux d'intérêt par deux méthodes.

Données de marché : courbe de la BCE au 4 décembre 2026.

![Relation prix-yield](graphiques/prix_yield.png)

## Partie 1 — Pricer obligataire

Exemple tiré du cours : une obligation corporate de coupon 4 %, à échéance le 1er octobre 2030, cotée 99,90 / 100,25 (prix fictifs).

| | Résultat |
|---|---|
| Prix payé (pied de coupon + coupon couru) | 99,90 + 0,70 = 100,60 |
| Yield to maturity (prix bid / prix ask) | 4,025 % / 3,925 % |
| Duration de Macaulay | 3,60 ans |
| Sensibilité | 3,46 |
| Convexité | 15,7 |
| PVBP | 0,035 pour 100 de nominal |
| Z-spread par rapport à la courbe AAA | 94 pb |

Ce que ça montre :

- **Le yield n'a pas de formule fermée.** Le programme le trouve par dichotomie : il essaie un taux, regarde si le prix obtenu est trop haut ou trop bas, puis coupe l'intervalle en deux.
- **Prix coté et prix payé ne sont pas les mêmes.** Le marché cote le prix « pied de coupon ». L'acheteur, lui, paie en plus le coupon couru depuis le dernier détachement, qui revient au vendeur.
- **La sensibilité n'est qu'une approximation.** Pour une hausse de 1 % des taux, une obligation 4 % à 10 ans achetée au pair tombe à 92,28. La sensibilité seule prévoit 91,89. En ajoutant la convexité, on obtient 92,29. Plus le choc est grand, plus la convexité compte (voir le graphique ci-dessus).
- **L'obligation callable se juge sur son yield to worst.** Une obligation high yield 6 % 2031, remboursable au pair en 2028 et cotée 101, rapporte 5,73 % si elle va jusqu'à l'échéance, mais seulement 5,26 % si l'émetteur exerce son call. Il a intérêt à le faire si les taux baissent, puisqu'il pourra se refinancer moins cher. L'investisseur doit donc retenir le scénario le moins favorable.

![Sensibilité selon la maturité](graphiques/sensibilite_maturites.png)

Face à un même choc de taux, une obligation à 2 ans bouge à peine. Un zéro-coupon à 10 ans bouge le plus : il n'a aucun coupon intermédiaire, donc sa duration est égale à sa maturité.

## Partie 2 — Courbe des taux BCE et swap de taux

### La courbe

Chaque jour, la BCE publie les six paramètres du modèle de Svensson, qui décrit toute la courbe des taux des États AAA. À partir de ces paramètres, le programme calcule :

- **les taux zéro-coupon** : le taux d'un placement sans flux intermédiaire, pour chaque maturité ;
- **les taux forward** : le taux implicite entre deux dates futures, obtenu par absence d'arbitrage. Placer 2 ans doit rapporter autant que placer 1 an, puis replacer 1 an au taux forward ;
- **les taux au pair** : le coupon qui fait coter 100 une obligation. C'est aussi le taux fixe d'un swap qui vaut zéro à la signature.

| Maturité | Zéro-coupon | Taux au pair | Forward 1 an |
|---|---|---|---|
| 1 an | 3,00 % | 3,00 % | 3,00 % |
| 2 ans | 3,06 % | 3,06 % | 3,12 % |
| 5 ans | 3,07 % | 3,07 % | 3,16 % |
| 10 ans | 3,32 % | 3,29 % | 3,79 % |
| 30 ans | 3,64 % | 3,59 % | 3,41 % |

![Courbe des taux](graphiques/courbe_des_taux.png)

**Vérification.** Les taux calculés à partir des paramètres reproduisent exactement les taux publiés par la BCE (3 mois : 2,7132 % ; 10 ans : 3,2650 %, en composition continue). La BCE publie aussi ses taux au pair en composition continue. Une fois convertis, ils correspondent aux miens : ln(1 + 3,0705 %) = 3,024 %, pour 3,024 % publié à 5 ans.

### Le swap

Il s'agit d'un swap payeur à 5 ans conclu le 2 juin 2025 : on paie un taux fixe et on reçoit l'Euribor 12 mois, sur un nominal de 10 M€. Il est revalorisé au 4 décembre 2026 avec la courbe du jour.

| | |
|---|---|
| Taux fixe payé (taux de swap du 2 juin 2025 sur la courbe) | 2,101 % |
| Euribor 12 mois fixé le 2 juin 2026 (fixation réelle, prochain flux déjà connu) | 2,786 % |
| Taux de swap 4 ans aujourd'hui | 3,050 % |
| Valeur par la méthode obligataire | +340 254 € |
| Valeur par la méthode actuarielle | +340 254 € |
| DV01 (+1 pb sur toute la courbe) | +2 802 € |

Ce que ça montre :

- **Les deux méthodes du cours donnent exactement le même résultat.** Dans la méthode obligataire, le swap est vu comme une obligation à taux variable moins une obligation à taux fixe. L'obligation à taux variable revient au pair à chaque refixation, donc elle se valorise facilement. Dans la méthode actuarielle, on estime les Euribor futurs par les taux forward, puis on actualise chaque flux.
- **Le swap est gagnant pour le payeur du fixe.** Les taux ont monté depuis la signature : il paie 2,10 % alors qu'un swap équivalent se traite aujourd'hui à 3,05 %. Pour sortir du swap, le receveur du fixe devrait lui verser une soulte d'environ 340 k€.
- **Le DV01 mesure le risque de la position.** Chaque point de base de hausse des taux rapporte environ 2 800 € au payeur. C'est la mesure de risque d'un swap, l'équivalent de la PVBP pour une obligation.

![Valeur du swap selon un choc de taux](graphiques/swap_choc_de_taux.png)

## Limites du modèle

- **Une seule courbe pour tout.** La courbe sert à la fois à estimer les Euribor futurs et à actualiser les flux. En salle de marché, depuis 2008, on utilise deux courbes : l'Euribor est projeté sur sa propre courbe, et les flux sont actualisés sur la courbe €STR (OIS). Seul le flux variable déjà connu utilise la vraie fixation de l'Euribor. Or la courbe des États AAA sous-estime l'Euribor, qui contient une prime de risque bancaire : le 2 juin 2026, son taux 1 an était de 2,49 %, contre 2,786 % pour l'Euribor 12 mois. C'est aussi pourquoi le taux fixe du swap (2,10 %) est inférieur aux vrais taux de swap 5 ans de juin 2025 (environ 2,2 %).
- **Des conventions simplifiées.** Coupons et paiements sont annuels, les intérêts sont calculés sur des années pleines, et il n'y a ni décalage de jours ouvrés ni délai de règlement.
- **Des prix d'exemple fictifs.** Les prix des obligations sont choisis pour illustrer le cours. Le z-spread mesure l'écart avec un État AAA, pas uniquement le risque de crédit (il contient aussi la liquidité).

## Installation et utilisation

```bash
git clone https://github.com/anatoile/fixed-income-pricer.git
cd fixed-income-pricer
pip install -r requirements.txt

python main.py tout                 # toutes les analyses + les graphiques
python main.py obligation           # les exemples d'obligations
python main.py obligation --coupon 3 --echeance 2034-11-25 --prix 98.5
python main.py obligation --coupon 6 --echeance 2031-06-01 --prix 101 --date-call 2028-06-01
python main.py courbe               # courbe du jour (API de la BCE)
python main.py swap                 # valorisation du swap
```

La courbe est récupérée sur l'API de la BCE (`data-api.ecb.europa.eu`) et mise en cache dans `donnees/cache/`. Sans connexion, le programme repart de la dernière courbe enregistrée.

## Organisation du code

```
main.py                     outil en ligne de commande
fixed_income/
    obligation.py           classe Obligation : prix, yield, duration, sensibilité, convexité, call
    courbe.py               API de la BCE, modèle de Svensson, taux zéro / forward / au pair, z-spread
    swap.py                 classe Swap : méthodes obligataire et actuarielle, DV01
    graphiques.py           graphiques matplotlib
donnees/cache/              paramètres de la courbe BCE (un fichier par date)
graphiques/                 images générées
```

Technologies : Python, NumPy, matplotlib, urllib, argparse, logging.

Projet réalisé à partir du cours de Fixed Income du Magistère Banque Finance Assurance (Université Paris-Dauphine).
