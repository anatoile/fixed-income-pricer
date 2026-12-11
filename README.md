# Fixed Income Pricer

A Python pricer for basic rates products, built on top of my Fixed Income course. It has two parts:

1. **Fixed-rate bonds**: price, yield, duration, convexity, PVBP, yield to call and yield to worst.
2. **Yield curve and swaps**: I pull the ECB's euro area AAA government yield curve from its API, derive forward and swap rates from it, and value a real interest rate swap two different ways.

All market data is the ECB curve as of 4 December 2026.

![Price-yield relationship](graphiques/prix_yield.png)

## Part 1: bond pricer

I used the example from the course: a corporate bond with a 4% coupon maturing on 1 October 2030, quoted 99.90 bid / 100.25 ask (the prices are made up).

| | |
|---|---|
| Dirty price (clean price + accrued interest) | 99.90 + 0.70 = 100.60 |
| Yield to maturity (bid / ask) | 4.025% / 3.925% |
| Macaulay duration | 3.60 years |
| Modified duration | 3.46 |
| Convexity | 15.7 |
| PVBP | 0.035 per 100 nominal |
| Z-spread over the AAA curve | 94 bp |

There is no closed-form formula for the yield, so the program finds it by bisection: it tries a rate, checks whether the resulting price is too high or too low, and halves the interval until it converges.

The quoted price is the clean price. The buyer also pays the coupon accrued since the last payment date, which goes to the seller.

Modified duration is only a first-order approximation. If rates rise by 1%, a 4% 10-year bond bought at par drops to 92.28. Duration alone predicts 91.89, and adding convexity gives 92.29. The bigger the shock, the more convexity matters, which is what the chart above shows.

For a callable bond, what counts is the yield to worst. I took a 6% high-yield bond maturing in 2031, callable at par in 2028 and quoted at 101. It yields 5.73% if held to maturity but only 5.26% if the issuer calls it. The issuer will call it if rates fall, since it can then refinance more cheaply, so an investor should assume the worse case.

![Price sensitivity by maturity](graphiques/sensibilite_maturites.png)

For the same rate shock, the 2-year bond barely moves. The 10-year zero-coupon moves the most: with no coupons along the way, its duration equals its maturity.

## Part 2: ECB yield curve and interest rate swap

### The curve

Every day the ECB publishes the six parameters of a Svensson model fitted to the prices of all AAA-rated euro area government bonds. From these parameters you can rebuild the whole curve, and the program computes three sets of rates from it:

- **Zero-coupon rates**: the return on an investment with a single cash flow at maturity.
- **Forward rates**: the rate implied today for a period that starts in the future. They come from no-arbitrage: investing for 2 years must pay the same as investing for 1 year and then rolling over for another year at the forward rate.
- **Par rates**: the coupon a bond needs to price at exactly 100. This is also the fixed rate of a swap worth zero at inception.

| Maturity | Zero-coupon | Par rate | 1y forward |
|---|---|---|---|
| 1 year | 3.00% | 3.00% | 3.00% |
| 2 years | 3.06% | 3.06% | 3.12% |
| 5 years | 3.07% | 3.07% | 3.16% |
| 10 years | 3.32% | 3.29% | 3.79% |
| 30 years | 3.64% | 3.59% | 3.41% |

![Yield curve](graphiques/courbe_des_taux.png)

To check the model, I compared my rates with the ones the ECB publishes. They match to the fourth decimal (3-month: 2.7132%, 10-year: 3.2650%, both continuously compounded). The ECB also publishes its par yields in continuous compounding: converting mine gives ln(1 + 3.0705%) = 3.024%, the same as the published 5-year figure.

### The swap

The example is a 5-year payer swap on 10 million euros, entered on 2 June 2025: you pay a fixed rate and receive 12-month Euribor. I revalued it on 4 December 2026 with that day's curve.

| | |
|---|---|
| Fixed rate paid (curve swap rate on 2 June 2025) | 2.101% |
| 12-month Euribor fixed on 2 June 2026 (actual fixing, next payment already known) | 2.786% |
| 4-year swap rate today | 3.050% |
| Value, bond method | +€340,254 |
| Value, forward-rate method | +€340,254 |
| DV01 (+1 bp across the whole curve) | +€2,802 |

The two methods from the course give exactly the same result. In the bond method, the swap is a floating-rate bond minus a fixed-rate bond, and the floating leg is easy to value because it resets to par at each fixing. In the forward-rate method, future Euribor fixings are estimated with forward rates and each cash flow is discounted.

The swap is in the money for the fixed-rate payer, because rates have gone up since it was signed. He still pays 2.10% while the same swap trades at 3.05% today. To get out of it, the counterparty receiving the fixed rate would have to pay him about €340k.

The DV01 measures the position's interest rate risk: each basis point of rise in rates is worth about €2,800 to the payer. It plays the same role for a swap as the PVBP does for a bond.

![Swap value under curve shifts](graphiques/swap_choc_de_taux.png)

## Limitations

The model uses a single curve for everything: both to estimate future Euribor fixings and to discount cash flows. Since 2008, trading desks use two curves instead. Euribor is projected off its own curve, and cash flows are discounted on the €STR (OIS) curve, because the cash posted as collateral between banks earns €STR.

On top of that, the curve I use is the AAA government curve, not a Euribor curve. Euribor includes a bank credit premium, so the AAA curve underestimates it. On 2 June 2026, the 1-year AAA rate was 2.49% while 12-month Euribor fixed at 2.786%. That is why I used the actual Euribor fixing for the payment that is already known. It also explains why the swap's fixed rate (2.10%) is below the actual 5-year swap rates of June 2025 (around 2.2%).

The conventions are simplified: annual coupons and payments, full-year accrual periods, and no business-day adjustments or settlement lag.

The bond prices in the examples are made up to illustrate the course. The z-spread measures the gap over an AAA sovereign, so it captures liquidity as well as credit risk.

## How to run it

```bash
git clone https://github.com/anatoile/fixed-income-pricer.git
cd fixed-income-pricer
pip install -r requirements.txt

python main.py tout                 # every analysis + the charts
python main.py obligation           # the bond examples
python main.py obligation --coupon 3 --echeance 2034-11-25 --prix 98.5
python main.py obligation --coupon 6 --echeance 2031-06-01 --prix 101 --date-call 2028-06-01
python main.py courbe               # today's curve (ECB API)
python main.py swap                 # swap valuation
```

The curve is downloaded from the ECB API (`data-api.ecb.europa.eu`) and cached in `donnees/cache/`. Without a connection, the program falls back on the last saved curve.

The code, comments and terminal output are in French, as I wrote it for a French course.

## Project structure

```
main.py                     command-line tool
fixed_income/
    obligation.py           Obligation class: price, yield, duration, convexity, call
    courbe.py               ECB API, Svensson model, zero / forward / par rates, z-spread
    swap.py                 Swap class: bond and forward-rate methods, DV01
    graphiques.py           matplotlib charts
donnees/cache/              ECB curve parameters (one file per date)
graphiques/                 generated charts
```

Built with Python, NumPy, matplotlib, urllib, argparse and logging, from the Fixed Income course of the Magistère Banque Finance Assurance at Université Paris-Dauphine.
