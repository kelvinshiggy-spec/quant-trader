# Prop-firm 50K rules used (read 2026-12-02)
Topstep: official help pages (payout policy, XFA parameters, XFA rules page dated 2025-06-26) + third-party Combine summaries
(tradeharbor 2026-10-01, proea 2026-11-26). Tradeify and Apex: third-party only (tradeharbor, tradecovex, mytradeedge); NOT verified.

| | Topstep 50K | Tradeify Select 50K | Apex 50K EOD |
|---|---|---|---|
| Target | $3,000 | $3,000 | $3,000 |
| Max loss | $2,000 EOD trailing, locks at start; real-time breach counts | $2,000 EOD trailing (lock conflicting) | $2,000 EOD trailing |
| Daily loss | optional $1,000, ends the day | none | $1,000, pauses the day |
| Consistency | best day <= 55% (raises target) | best day <= 40% (raises target) | none in eval |
| Min days | 2 | 3 | none (30 days to pass) |
| Max size | 50 MNQ | 40 MNQ | 6 |
| Fee | $49/month + $149 activation | $165 one-time | not stated |
| Automation | "yes, with conditions" (official) | allowed if you own the strategy (3rd party) | reportedly prohibited (3rd party) |
| Funded payout | 5 days >= $150, 50% of balance, cap $2,000, 90/10; loss floor resets to $0 after payout | 5 days >= $150, 50%, cap $2,500, 90/10; floor locks at +$100 | not modelled |
Open conflicts: Topstep payout caps ($2,000 vs $5,000), Tradeify eval lock, Apex automation. Verify on the firms' own help centers before buying.
