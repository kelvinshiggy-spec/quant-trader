## A. Data coverage

| source | symbol | first | last | trades | days |
|---|---|---|---|---|---|
| alpaca | AAPL | 2016-01-04 | 2026-12-04 | 42281 | 2736 |
| alpaca | AMD | 2016-01-04 | 2026-12-04 | 42812 | 2740 |
| alpaca | AMZN | 2016-01-04 | 2026-12-04 | 43857 | 2733 |
| alpaca | DIA | 2016-01-04 | 2026-12-04 | 47574 | 2725 |
| alpaca | GLD | 2016-01-04 | 2026-12-04 | 46189 | 2727 |
| alpaca | GOOGL | 2016-01-04 | 2026-12-04 | 43933 | 2726 |
| alpaca | IWM | 2016-01-04 | 2026-12-04 | 46763 | 2730 |
| alpaca | META | 2016-01-04 | 2026-12-04 | 44890 | 2727 |
| alpaca | MSFT | 2016-01-04 | 2026-12-04 | 44541 | 2729 |
| alpaca | NVDA | 2016-01-04 | 2026-12-04 | 42628 | 2735 |
| alpaca | QQQ | 2016-01-04 | 2026-12-04 | 47442 | 2737 |
| alpaca | SLV | 2016-01-04 | 2026-12-04 | 43497 | 2730 |
| alpaca | SMH | 2016-01-04 | 2026-12-04 | 44330 | 2725 |
| alpaca | SPY | 2016-01-04 | 2026-12-04 | 46931 | 2746 |
| alpaca | TLT | 2016-01-04 | 2026-12-04 | 46482 | 2729 |
| alpaca | TSLA | 2016-01-04 | 2026-12-04 | 43413 | 2739 |
| alpaca | USO | 2016-01-04 | 2026-12-04 | 47156 | 2727 |
| alpaca | XLE | 2016-01-04 | 2026-12-04 | 41127 | 2723 |
| alpaca | XLF | 2016-01-04 | 2026-12-04 | 40947 | 2725 |
| alpaca | XLK | 2016-01-04 | 2026-12-04 | 42611 | 2724 |
| crypto | BTCUSD | 2021-01-01 | 2026-12-04 | 34780 | 1884 |
| crypto | ETHUSD | 2021-01-01 | 2026-12-04 | 34146 | 1841 |
| crypto | SOLUSD | 2021-01-16 | 2026-12-04 | 27478 | 1453 |
| yahoo | 6B_F | 2026-11-09 | 2026-12-04 | 105 | 18 |
| yahoo | 6E_F | 2026-11-09 | 2026-12-04 | 115 | 18 |
| yahoo | 6J_F | 2026-11-09 | 2026-12-04 | 96 | 18 |
| yahoo | BTC-USD | 2026-11-07 | 2026-12-04 | 309 | 28 |
| yahoo | CL_F | 2026-11-09 | 2026-12-04 | 139 | 18 |
| yahoo | ES_F | 2026-11-09 | 2026-12-04 | 132 | 18 |
| yahoo | ETH-USD | 2026-11-07 | 2026-12-04 | 332 | 28 |
| yahoo | EURUSD_X | 2026-11-09 | 2026-12-04 | 140 | 20 |
| yahoo | GBPUSD_X | 2026-11-09 | 2026-12-04 | 135 | 20 |
| yahoo | GC_F | 2026-11-09 | 2026-12-04 | 131 | 18 |
| yahoo | I_GSPC | 2026-11-09 | 2026-12-04 | 135 | 18 |
| yahoo | I_NDX | 2026-11-09 | 2026-12-04 | 135 | 18 |
| yahoo | MCL_F | 2026-11-09 | 2026-12-04 | 142 | 18 |
| yahoo | MES_F | 2026-11-09 | 2026-12-04 | 132 | 18 |
| yahoo | MGC_F | 2026-11-09 | 2026-12-04 | 136 | 18 |
| yahoo | MNQ_F | 2026-11-09 | 2026-12-04 | 134 | 18 |
| yahoo | NG_F | 2026-11-09 | 2026-12-04 | 140 | 18 |
| yahoo | NQ_F | 2026-11-09 | 2026-12-04 | 132 | 18 |
| yahoo | RTY_F | 2026-11-09 | 2026-12-04 | 129 | 18 |
| yahoo | SI_F | 2026-11-09 | 2026-12-04 | 135 | 18 |
| yahoo | SOL-USD | 2026-11-07 | 2026-12-04 | 305 | 28 |
| yahoo | USDCAD_X | 2026-11-09 | 2026-12-04 | 126 | 20 |
| yahoo | USDJPY_X | 2026-11-09 | 2026-12-04 | 137 | 20 |
| yahoo | YM_F | 2026-11-09 | 2026-12-04 | 137 | 18 |
| yahoo | ZB_F | 2026-11-09 | 2026-12-04 | 100 | 18 |
| yahoo | ZN_F | 2026-11-09 | 2026-12-04 | 97 | 18 |

## B. Every variant pooled over the long-history instruments ($10k per trade)

| variant | dev trades | dev win_rate | dev mean_bps | dev pf | holdout trades | holdout win_rate | holdout mean_bps | holdout mean2x_bps | holdout pf | holdout net_usd | holdout max_dd_usd |
|---|---|---|---|---|---|---|---|---|---|---|---|
| crt_fvg|15m/1m|tgt=2R | 82,884 | 0.314 | -8.17 | 0.639 | 56,475 | 0.317 | -10.28 | -19.77 | 0.567 | -580,326 | -580,197 |
| crt_fvg|15m/1m|tgt=range | 60,584 | 0.287 | -8.31 | 0.522 | 44,059 | 0.281 | -9.76 | -19.25 | 0.464 | -430,133 | -430,049 |
| crt_fvg|60m/5m|tgt=2R | 17,623 | 0.382 | -6.44 | 0.748 | 11,962 | 0.371 | -9.72 | -19.20 | 0.642 | -116,282 | -116,246 |
| crt_fvg|60m/5m|tgt=range | 11,306 | 0.345 | -7.28 | 0.695 | 8,093 | 0.324 | -10.46 | -19.79 | 0.585 | -84,669 | -84,633 |
| gap_fade|min=0.3% | 22,634 | 0.474 | -10.58 | 0.774 | 14,549 | 0.471 | -11.26 | -23.15 | 0.764 | -163,758 | -170,023 |
| gap_fade|min=0.6% | 15,375 | 0.467 | -12.80 | 0.784 | 10,660 | 0.469 | -12.34 | -25.12 | 0.784 | -131,500 | -139,064 |
| noise_champion | 34,871 | 0.332 | -3.49 | 0.878 | 21,287 | 0.32 | -8.59 | -18.43 | 0.734 | -182,896 | -187,931 |
| orb_break|or=15m|tgt=1R | 35,694 | 0.494 | -7.41 | 0.816 | 21,831 | 0.482 | -10.74 | -21.76 | 0.746 | -234,560 | -236,556 |
| orb_break|or=15m|tgt=EOD | 35,694 | 0.399 | -5.89 | 0.871 | 21,831 | 0.39 | -9.83 | -21.28 | 0.794 | -214,581 | -223,571 |
| orb_break|or=30m|tgt=1R | 33,135 | 0.487 | -6.45 | 0.844 | 20,327 | 0.483 | -8.43 | -19.15 | 0.8 | -171,333 | -177,601 |
| orb_break|or=30m|tgt=EOD | 33,135 | 0.431 | -5.73 | 0.871 | 20,327 | 0.428 | -7.99 | -18.96 | 0.825 | -162,362 | -174,447 |
| orb_retest|or=15m|stop=mid|tgt=2R | 21,398 | 0.386 | -5.33 | 0.855 | 13,320 | 0.383 | -8.54 | -17.88 | 0.779 | -113,731 | -115,096 |
| orb_retest|or=15m|stop=mid|tgt=EOD | 21,398 | 0.344 | -3.71 | 0.904 | 13,320 | 0.341 | -8.25 | -17.59 | 0.795 | -109,893 | -111,478 |
| orb_retest|or=15m|stop=retest|tgt=2R | 21,398 | 0.346 | -6.92 | 0.72 | 13,320 | 0.343 | -8.81 | -18.15 | 0.67 | -117,322 | -118,335 |
| orb_retest|or=15m|stop=retest|tgt=EOD | 21,398 | 0.217 | -4.76 | 0.835 | 13,320 | 0.217 | -8.52 | -17.85 | 0.726 | -113,433 | -115,548 |
| orb_retest|or=5m|stop=mid|tgt=2R | 21,975 | 0.366 | -6.47 | 0.81 | 13,874 | 0.359 | -9.39 | -18.80 | 0.742 | -130,241 | -131,245 |
| orb_retest|or=5m|stop=mid|tgt=EOD | 21,975 | 0.298 | -3.96 | 0.892 | 13,874 | 0.292 | -9.20 | -18.61 | 0.766 | -127,587 | -129,391 |
| orb_retest|or=5m|stop=retest|tgt=2R | 21,975 | 0.344 | -7.56 | 0.706 | 13,874 | 0.335 | -9.57 | -18.99 | 0.658 | -132,789 | -133,414 |
| orb_retest|or=5m|stop=retest|tgt=EOD | 21,975 | 0.215 | -4.67 | 0.844 | 13,874 | 0.211 | -8.63 | -18.04 | 0.734 | -119,727 | -121,962 |
| pdhl_sweep|tgt=1R | 21,355 | 0.487 | -6.75 | 0.771 | 13,247 | 0.473 | -9.04 | -19.30 | 0.713 | -119,799 | -121,799 |
| pdhl_sweep|tgt=2R | 21,355 | 0.389 | -6.97 | 0.794 | 13,247 | 0.379 | -8.94 | -19.56 | 0.751 | -118,466 | -122,104 |

## C. Validation outcome per variant x instrument

| status | variant x instrument pairs |
|---|---|
| failed development | 483 |

### Best holdout rows (any status)

| variant | symbol | status | dev_trades | dev_mean_bps | dev_pf | dev_holm | hold_trades | hold_win | hold_mean_bps | hold_mean2x_bps | hold_pf | hold_p | hold_years_pos | hold_net_usd | hold_dd_usd |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| gap_fade|min=0.6% | XLE | failed development | 754 | -2.72 | 0.944 | 1.00 | 372 | 0.578 | 8.27 | 1.47 | 1.26 | 0.0349 | 3 | 3,076 | -724 |
| pdhl_sweep|tgt=2R | NVDA | failed development | 1001 | 1.72 | 1.03 | 1.00 | 560 | 0.452 | 6.21 | -2.19 | 1.14 | 0.122 | 2 | 3,477 | -2,321 |
| orb_retest|or=15m|stop=mid|tgt=EOD | NVDA | failed development | 959 | 2.91 | 1.05 | 1.00 | 572 | 0.418 | 5.03 | -1.97 | 1.09 | 0.211 | 3 | 2,876 | -3,883 |
| orb_retest|or=15m|stop=mid|tgt=2R | NVDA | failed development | 959 | 1.48 | 1.03 | 1.00 | 572 | 0.437 | 4.61 | -2.39 | 1.09 | 0.205 | 4 | 2,639 | -3,160 |
| orb_retest|or=5m|stop=retest|tgt=EOD | TSLA | failed development | 1012 | 3.49 | 1.07 | 1.00 | 596 | 0.252 | 4.43 | -2.57 | 1.09 | 0.236 | 2 | 2,642 | -3,317 |
| gap_fade|min=0.6% | GOOGL | failed development | 607 | -12.39 | 0.746 | 1.00 | 410 | 0.5 | 3.54 | -4.57 | 1.09 | 0.249 | 2 | 1,452 | -1,622 |
| gap_fade|min=0.3% | XLE | failed development | 1096 | -3.61 | 0.909 | 1.00 | 547 | 0.543 | 3.34 | -3.69 | 1.12 | 0.154 | 2 | 1,828 | -842 |
| orb_break|or=15m|tgt=EOD | NVDA | failed development | 1634 | 1.20 | 1.02 | 1.00 | 932 | 0.47 | 3.29 | -4.77 | 1.05 | 0.282 | 3 | 3,063 | -4,242 |
| orb_retest|or=5m|stop=mid|tgt=2R | TSLA | failed development | 1012 | -5.33 | 0.919 | 1.00 | 596 | 0.408 | 3.22 | -3.78 | 1.05 | 0.3 | 3 | 1,921 | -3,350 |
| gap_fade|min=0.6% | IWM | failed development | 531 | -7.36 | 0.839 | 1.00 | 375 | 0.541 | 3.14 | -0.25 | 1.10 | 0.23 | 3 | 1,176 | -1,019 |
| orb_break|or=30m|tgt=EOD | NVDA | failed development | 1457 | -0.27 | 0.996 | 1.00 | 826 | 0.484 | 3.00 | -4.71 | 1.05 | 0.302 | 2 | 2,478 | -3,959 |
| orb_retest|or=5m|stop=mid|tgt=EOD | TSLA | failed development | 1012 | 4.47 | 1.07 | 1.00 | 596 | 0.374 | 2.65 | -4.35 | 1.04 | 0.356 | 2 | 1,582 | -3,800 |
| noise_champion | QQQ | failed development | 1657 | 2.64 | 1.15 | 1.00 | 900 | 0.418 | 2.58 | -0.49 | 1.15 | 0.0738 | 3 | 2,323 | -1,144 |
| gap_fade|min=0.6% | QQQ | failed development | 543 | -11.27 | 0.754 | 1.00 | 353 | 0.507 | 1.97 | -1.37 | 1.06 | 0.336 | 3 | 694 | -732 |
| orb_break|or=15m|tgt=EOD | TSLA | failed development | 1645 | 7.79 | 1.10 | 1.00 | 918 | 0.468 | 1.90 | -6.15 | 1.02 | 0.39 | 3 | 1,744 | -6,935 |

### Best variant per instrument in the holdout (descriptive; chosen after the fact, NOT validated)

| symbol | variant | status | hold_trades | hold_win | hold_mean_bps | hold_pf | hold_net_usd | hold_dd_usd | hold_years_pos |
|---|---|---|---|---|---|---|---|---|---|
| AAPL | gap_fade|min=0.6% | failed development | 317 | 0.498 | 0.21 | 1.01 | 67.00 | -1,376 | 2 |
| AMD | pdhl_sweep|tgt=2R | failed development | 577 | 0.444 | 0.51 | 1.01 | 295 | -2,633 | 1 |
| AMZN | gap_fade|min=0.6% | failed development | 445 | 0.492 | -0.76 | 0.983 | -336 | -1,921 | 2 |
| BTCUSD | crt_fvg|15m/1m|tgt=range | failed development | 2384 | 0.178 | -28.02 | 0.188 | -66,794 | -66,746 | 0 |
| DIA | gap_fade|min=0.6% | failed development | 168 | 0.5 | -0.07 | 0.998 | -11.00 | -844 | 2 |
| ETHUSD | orb_break|or=30m|tgt=EOD | failed development | 1050 | 0.344 | -20.56 | 0.738 | -21,589 | -22,542 | 0 |
| GLD | orb_retest|or=15m|stop=mid|tgt=EOD | failed development | 587 | 0.337 | -2.75 | 0.852 | -1,615 | -1,929 | 0 |
| GOOGL | gap_fade|min=0.6% | failed development | 410 | 0.5 | 3.54 | 1.09 | 1,452 | -1,622 | 2 |
| IWM | gap_fade|min=0.6% | failed development | 375 | 0.541 | 3.14 | 1.10 | 1,176 | -1,019 | 3 |
| META | gap_fade|min=0.6% | failed development | 456 | 0.5 | 0.32 | 1.01 | 147 | -2,387 | 2 |
| MSFT | gap_fade|min=0.6% | failed development | 360 | 0.5 | -0.17 | 0.996 | -61.00 | -1,747 | 3 |
| NVDA | pdhl_sweep|tgt=2R | failed development | 560 | 0.452 | 6.21 | 1.14 | 3,477 | -2,321 | 2 |
| QQQ | noise_champion | failed development | 900 | 0.418 | 2.58 | 1.15 | 2,323 | -1,144 | 3 |
| SLV | pdhl_sweep|tgt=2R | failed development | 515 | 0.445 | 1.71 | 1.06 | 881 | -2,166 | 2 |
| SMH | noise_champion | failed development | 850 | 0.347 | 0.37 | 1.01 | 318 | -2,313 | 2 |
| SOLUSD | crt_fvg|60m/5m|tgt=2R | failed development | 496 | 0.335 | -27.99 | 0.554 | -13,883 | -14,202 | 0 |
| SPY | gap_fade|min=0.6% | failed development | 215 | 0.484 | 1.01 | 1.03 | 216 | -835 | 1 |
| TLT | orb_retest|or=15m|stop=retest|tgt=EOD | failed development | 590 | 0.219 | -4.12 | 0.707 | -2,433 | -2,665 | 0 |
| TSLA | orb_retest|or=5m|stop=retest|tgt=EOD | failed development | 596 | 0.252 | 4.43 | 1.09 | 2,642 | -3,317 | 2 |
| USO | pdhl_sweep|tgt=2R | failed development | 549 | 0.424 | -0.17 | 0.995 | -92.00 | -2,649 | 2 |
| XLE | gap_fade|min=0.6% | failed development | 372 | 0.578 | 8.27 | 1.26 | 3,076 | -724 | 3 |
| XLF | gap_fade|min=0.3% | failed development | 445 | 0.499 | -4.74 | 0.816 | -2,107 | -3,216 | 0 |
| XLK | noise_champion | failed development | 871 | 0.365 | -0.61 | 0.973 | -535 | -2,431 | 2 |

## D. Net $ by reporting window, pooled long-history instruments

| variant | 1 week | 1 month | 3 months | 6 months | 1 year | 5 years |
|---|---|---|---|---|---|---|
| crt_fvg|15m/1m|tgt=2R | -3,286 | -11,589 | -34,812 | -67,704 | -150,918 | -781,910 |
| crt_fvg|15m/1m|tgt=range | -2,931 | -9,541 | -26,285 | -56,510 | -117,612 | -583,590 |
| crt_fvg|60m/5m|tgt=2R | -1,145 | -3,849 | -9,829 | -18,649 | -36,184 | -146,836 |
| crt_fvg|60m/5m|tgt=range | -532 | -2,464 | -6,507 | -13,754 | -24,567 | -106,748 |
| gap_fade|min=0.3% | -2,184 | 2,679 | -2,648 | -14,789 | -44,342 | -226,012 |
| gap_fade|min=0.6% | -2,033 | 2,916 | -1,387 | -11,889 | -37,577 | -183,514 |
| noise_champion | -308 | 4,725 | -3,335 | -14,619 | -58,864 | -211,428 |
| orb_break|or=15m|tgt=1R | -555 | 763 | -14,048 | -30,321 | -64,187 | -303,373 |
| orb_break|or=15m|tgt=EOD | -448 | 7,607 | -12,620 | -30,620 | -59,711 | -246,748 |
| orb_break|or=30m|tgt=1R | -507 | 4,921 | -8,347 | -20,568 | -47,853 | -225,437 |
| orb_break|or=30m|tgt=EOD | -689 | 10,150 | -5,591 | -20,658 | -49,576 | -187,734 |
| orb_retest|or=15m|stop=mid|tgt=2R | -1,093 | 151 | -9,000 | -15,427 | -34,044 | -136,332 |
| orb_retest|or=15m|stop=mid|tgt=EOD | -1,086 | 260 | -9,376 | -17,432 | -33,879 | -105,771 |
| orb_retest|or=15m|stop=retest|tgt=2R | -1,262 | -2,373 | -9,564 | -14,067 | -34,751 | -154,156 |
| orb_retest|or=15m|stop=retest|tgt=EOD | -1,167 | 536 | -8,022 | -15,697 | -31,646 | -120,937 |
| orb_retest|or=5m|stop=mid|tgt=2R | 628 | -336 | -8,786 | -21,936 | -34,770 | -167,955 |
| orb_retest|or=5m|stop=mid|tgt=EOD | 1,475 | 654 | -9,566 | -22,689 | -36,009 | -134,099 |
| orb_retest|or=5m|stop=retest|tgt=2R | 68.00 | -1,743 | -10,426 | -18,904 | -36,928 | -174,722 |
| orb_retest|or=5m|stop=retest|tgt=EOD | 1,531 | 491 | -9,287 | -18,565 | -34,429 | -127,225 |
| pdhl_sweep|tgt=1R | -376 | -1,282 | -6,795 | -13,168 | -27,102 | -169,133 |
| pdhl_sweep|tgt=2R | 19.00 | 481 | -6,091 | -15,450 | -27,405 | -169,699 |

## E. Frozen Noise Champion on QQQ, 1 MNQ equivalent, Dec 2 cost model

| window | trades | win_rate | net_usd | pf | max_dd_usd |
|---|---|---|---|---|---|
| 1 week | 3.00 | 0.333 | -275 | 0.22 | -7.00 |
| 2 weeks | 4.00 | 0.25 | -282 | 0.21 | -345 |
| 1 month | 22.00 | 0.5 | 2,946 | 2.09 | -1,083 |
| 3 months | 63.00 | 0.508 | 5,147 | 1.97 | -1,083 |
| 6 months | 113 | 0.46 | 6,491 | 1.55 | -1,816 |
| 1 year | 232 | 0.427 | 7,488 | 1.35 | -1,875 |
| 2 years | 463 | 0.413 | 11,287 | 1.29 | -3,254 |
| 5 years | 1,179 | 0.439 | 24,798 | 1.33 | -3,254 |
| full | 2,557 | 0.409 | 34,511 | 1.31 | -3,254 |

Daily / weekly / monthly P&L (1 MNQ): daily: mean $21.7, 45% positive, worst $-710, best $2,429; weekly: mean $62.1, 54% positive, worst $-1,026, best $1,940; monthly: mean $261.5, 64% positive, worst $-1,626, best $2,681

## F. Adaptive selection (walk-forward, monthly)

| system | period | trades | win_rate | mean_bps | pf | net_usd | max_dd_usd | sharpe |
|---|---|---|---|---|---|---|---|---|
| adaptive_best_recent | dev | 5971 | 0.397 | -0.22 | 0.995 | -1,307 | -25,990 | -0.04 |
| adaptive_best_recent | holdout | 4257 | 0.383 | -3.49 | 0.916 | -14,847 | -18,773 | -0.79 |
| adaptive_best_recent | holdout_2x | 4257 | 0.369 | -9.50 | 0.791 | -40,428 | -41,566 | -2.12 |
| adaptive_regime | dev | 5832 | 0.4 | -1.25 | 0.973 | -7,308 | -23,440 | -0.25 |
| adaptive_regime | holdout | 4855 | 0.379 | -4.09 | 0.896 | -19,850 | -21,644 | -1.11 |
| adaptive_regime | holdout_2x | 4855 | 0.365 | -10.01 | 0.769 | -48,594 | -49,599 | -2.70 |

## G. Futures / FX / crypto, last ~30 days of 1-minute bars (Yahoo), current conditions only

| variant | trades | win_rate | mean_bps | pf | net_usd | max_dd_usd |
|---|---|---|---|---|---|---|
| orb_retest|or=5m|stop=mid|tgt=EOD | 66 | 0.364 | 17.47 | 1.56 | 1,153 | -1,511 |
| orb_retest|or=5m|stop=retest|tgt=EOD | 66 | 0.318 | 15.69 | 1.55 | 1,035 | -1,290 |
| orb_break|or=15m|tgt=EOD | 496 | 0.379 | 11.61 | 1.40 | 5,760 | -2,094 |
| orb_retest|or=5m|stop=mid|tgt=2R | 66 | 0.409 | 9.14 | 1.32 | 603 | -960 |
| orb_break|or=30m|tgt=EOD | 482 | 0.431 | 7.30 | 1.23 | 3,517 | -2,729 |
| orb_retest|or=15m|stop=mid|tgt=EOD | 67 | 0.343 | 6.67 | 1.17 | 447 | -1,624 |
| pdhl_sweep|tgt=1R | 65 | 0.446 | 2.18 | 1.11 | 142 | -618 |
| orb_break|or=15m|tgt=1R | 496 | 0.516 | 1.54 | 1.06 | 762 | -1,726 |
| orb_retest|or=5m|stop=retest|tgt=2R | 66 | 0.394 | 0.97 | 1.04 | 64.00 | -815 |
| pdhl_sweep|tgt=2R | 65 | 0.369 | 0.74 | 1.03 | 48.00 | -694 |
| orb_break|or=30m|tgt=1R | 482 | 0.512 | -0.63 | 0.978 | -306 | -2,603 |
| gap_fade|min=0.6% | 229 | 0.424 | -0.91 | 0.984 | -208 | -2,590 |
| gap_fade|min=0.3% | 307 | 0.446 | -1.97 | 0.959 | -604 | -2,769 |
| orb_retest|or=15m|stop=retest|tgt=EOD | 67 | 0.254 | -4.67 | 0.869 | -313 | -1,784 |
| orb_retest|or=15m|stop=mid|tgt=2R | 67 | 0.373 | -6.50 | 0.818 | -435 | -1,439 |
| crt_fvg|15m/1m|tgt=range | 238 | 0.261 | -14.46 | 0.342 | -3,442 | -3,087 |
| orb_retest|or=15m|stop=retest|tgt=2R | 67 | 0.328 | -15.18 | 0.527 | -1,017 | -1,412 |
| noise_champion | 129 | 0.225 | -15.75 | 0.454 | -2,032 | -2,165 |
| crt_fvg|60m/5m|tgt=range | 30 | 0.367 | -17.27 | 0.447 | -518 | -556 |
| crt_fvg|15m/1m|tgt=2R | 284 | 0.285 | -18.56 | 0.342 | -5,271 | -4,932 |
| crt_fvg|60m/5m|tgt=2R | 51 | 0.314 | -21.61 | 0.285 | -1,102 | -1,046 |

### Selected instruments, last 30 days

| symbol | variant | trades | win_rate | mean_bps | pf | net_usd |
|---|---|---|---|---|---|---|
| 6E_F | crt_fvg|15m/1m|tgt=2R | 8 | 0.25 | -2.95 | 0.377 | -24.00 |
| BTC-USD | crt_fvg|15m/1m|tgt=2R | 30 | 0.2 | -21.26 | 0.534 | -638 |
| CL_F | crt_fvg|15m/1m|tgt=2R | 8 | 0.125 | -24.71 | 0.155 | -198 |
| EURUSD_X | crt_fvg|15m/1m|tgt=2R | 9 | 0.222 | -2.05 | 0.511 | -18.00 |
| GC_F | crt_fvg|15m/1m|tgt=2R | 10 | 0.2 | -18.65 | 0.145 | -187 |
| MES_F | crt_fvg|15m/1m|tgt=2R | 9 | 0.556 | 1.71 | 1.22 | 15.00 |
| MNQ_F | crt_fvg|15m/1m|tgt=2R | 8 | 0.5 | 10.81 | 2.07 | 86.00 |
| NQ_F | crt_fvg|15m/1m|tgt=2R | 8 | 0.5 | 10.84 | 2.06 | 87.00 |
| 6E_F | gap_fade|min=0.3% | 3 | 0 | -5.60 | 0 | -17.00 |
| BTC-USD | gap_fade|min=0.3% | 23 | 0.391 | -21.72 | 0.662 | -500 |
| CL_F | gap_fade|min=0.3% | 16 | 0.375 | -21.53 | 0.673 | -345 |
| EURUSD_X | gap_fade|min=0.3% | 4 | 0.25 | -16.59 | 0.015 | -66.00 |
| GC_F | gap_fade|min=0.3% | 13 | 0.385 | -22.84 | 0.602 | -297 |
| MES_F | gap_fade|min=0.3% | 14 | 0.571 | 23.57 | 2.08 | 330 |
| MNQ_F | gap_fade|min=0.3% | 15 | 0.467 | 23.66 | 1.76 | 355 |
| NQ_F | gap_fade|min=0.3% | 15 | 0.467 | 23.71 | 1.76 | 356 |
| 6E_F | noise_champion | 9 | 0.111 | -7.07 | 0.134 | -64.00 |
| BTC-USD | noise_champion | 12 | 0.167 | -44.48 | 0.423 | -534 |
| CL_F | noise_champion | 4 | 0.25 | -18.12 | 0.261 | -72.00 |
| EURUSD_X | noise_champion | 13 | 0.308 | -3.12 | 0.345 | -41.00 |
| GC_F | noise_champion | 3 | 0 | -33.22 | 0 | -100 |
| MES_F | noise_champion | 2 | 0 | -22.77 | 0 | -46.00 |
| MNQ_F | noise_champion | 3 | 0.333 | -17.17 | 0.208 | -52.00 |
| NQ_F | noise_champion | 3 | 0.333 | -16.99 | 0.209 | -51.00 |
| 6E_F | orb_break|or=15m|tgt=EOD | 18 | 0.278 | -2.19 | 0.769 | -39.00 |
| BTC-USD | orb_break|or=15m|tgt=EOD | 27 | 0.333 | 17.30 | 1.30 | 467 |
| CL_F | orb_break|or=15m|tgt=EOD | 18 | 0.333 | 6.87 | 1.17 | 124 |
| EURUSD_X | orb_break|or=15m|tgt=EOD | 19 | 0.21 | -1.25 | 0.83 | -24.00 |
| GC_F | orb_break|or=15m|tgt=EOD | 18 | 0.444 | 13.03 | 1.50 | 235 |
| MES_F | orb_break|or=15m|tgt=EOD | 18 | 0.444 | 27.03 | 2.49 | 486 |
| MNQ_F | orb_break|or=15m|tgt=EOD | 17 | 0.529 | 28.65 | 1.76 | 487 |
| NQ_F | orb_break|or=15m|tgt=EOD | 17 | 0.529 | 28.80 | 1.76 | 490 |
| 6E_F | pdhl_sweep|tgt=1R | 2 | 0 | -21.48 | 0 | -43.00 |
| BTC-USD | pdhl_sweep|tgt=1R | 5 | 0.4 | -49.77 | 0.325 | -249 |
| CL_F | pdhl_sweep|tgt=1R | 1 | 0 | -8.75 | 0 | -9.00 |
| EURUSD_X | pdhl_sweep|tgt=1R | 3 | 0.333 | -3.91 | 0.452 | -12.00 |
| GC_F | pdhl_sweep|tgt=1R | 2 | 1.00 | 86.21 | inf | 172 |
| MES_F | pdhl_sweep|tgt=1R | 2 | 0.5 | 10.66 | 114 | 21.00 |
| MNQ_F | pdhl_sweep|tgt=1R | 1 | 1.00 | 17.29 | inf | 17.00 |
| NQ_F | pdhl_sweep|tgt=1R | 1 | 1.00 | 16.37 | inf | 16.00 |

## H. Rows with a 70%+ holdout win rate (>= 30 trades)

None.
