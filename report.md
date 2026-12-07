# Account Takeover at GeoTech — Write-up

All times are GMT+7 as recorded. Numbers come from the scripts in `src/` (see README). Full per-transaction verdicts are in the **Appendix**.

## Part 1 — Read the evidence

**Bottom line.** Thao's account was taken over: 8 of her 10 transactions are fraud, 1 is legit (#1) and 1 is *can't tell* (#9). Lan was hit by **the same attacker**: she disputed only #20, but #17–#19 are unreported card-testing charges from the same device. **Minh is not a fraud victim; all 5 of his transactions are legit and the bank was wrong to freeze his card.**

**Data errors (not fraud signals).**

| # | Value | Problem | Changes verdict? |
|---|---|---|---|
| 7 | lat `-92.253425` | outside [-90, 90] → GPS treated as missing | No. Unknown device, unrelated IP, 3.5M VND at Chanel at 23:40 still say fraud (medium) |
| 9 | IP `156.33.341.9` | octet 341 > 255 | Yes, it lowers confidence. *Assumption:* it is a typo of the attacker's `156.33.24x.9`, but I don't treat that as evidence → **can't tell** |
| 6 | `-30.42, -131.57` | valid number, but open South Pacific | Warning only: spoofed GPS, consistent with fraud |
| 3 | IP `13.32.32.0` | ends in `.0` but **is** a valid host inside a larger block | Not an error; the code accepts it on purpose |
| — | MAC vs UUID device IDs | two ID formats (Android/iOS style) | Not corruption |

**Connections, ranked.**

1. **Thao ↔ Lan: strong (same attacker).** The SQL query returns one device used by two customers: `A8:20:66:58:8D:41` (Thao #2, #8; Lan #17–#20). On Sep 19 it hit Lan at 20:31–20:36, Thao at 20:42 and Lan again at 20:50, all within 19 minutes. The same sessions share the `156.33.241–242.x` IP range and identical Washington D.C. GPS (`38.897, -77.037`, i.e. the White House, a typical spoofing default). A device ID can be spoofed, but device + IP range + GPS + timing together are hard to explain any other way.
2. **Inside Thao's case: strong.** Device `BC:3D:85:22:19:BC` appears on #3 (D.C. GPS) and #10 (attacker IP `156.33.241.10`), which ties #3 to the attacker even though its own IP is different.
3. **Thao #4/#6 ↔ attacker: weak.** Both use unknown devices and `173.166.x` IPs, but share no device or exact IP with the 156.33 sessions. Likely the same ring, not proven.
4. **Thao ↔ Minh: weak (false-positive trap).** Minh #15 (Netflix, 260k) shares exact IP `173.166.164.121` with Thao #4. Shared IPs are normal for VPN exit nodes and NAT pools, and Minh says he uses a company VPN. Everything else about #15 is his: usual device, home GPS, a small subscription charge. *Can't fully rule out* that the VPN is a commercial one also used by the attacker; I'd ask Minh which VPN he uses.

**Was the bank right to freeze Minh's card on Sep 12?** No. Every Minh transaction is on his usual device; his trip HCMC → Singapore (91 km/h) → Tokyo (509 km/h, an overnight flight) → HCMC is physically possible; the foreign/VPN IPs match his known travel and VPN use. The freeze was probably triggered by #15 (Sep 12, VPN IP vs Vietnam GPS), which is exactly the IP-country ≠ GPS-country pattern of Rule A below.

**What the code adds.** `geo_analysis` confirms impossible travel #20 → #21 (13,345 km in 11.4 h = 1,169 km/h), so #20 and #21 can't both be Lan, and only #21 is on her usual device. Caveat: in a hijacked account, speed from the *previous* transaction mixes attacker and victim (Thao #9 shows "impossible" only because #8 was the attacker), so speed is supporting evidence, not a verdict on its own.

## Part 2 — Detection design

| Rule | Precision | Recall | False positives/day | Recall with 300 reviews/day (unranked) |
|---|---|---|---|---|
| A: IP country ≠ GPS country | 150/1,500 = **10%** | 150/200 = **75%** | 1,350 | 300 × 10% = 30 → **15%** |
| B: new device + new vendor + >3× avg | 90/250 = **36%** | 90/200 = **45%** | 160 | all 250 reviewed → **45%**, 50 slots spare |

**Decision: deploy B to the analyst queue now; do not deploy A as a blocking or review rule.** A's 75% recall only exists on paper: analysts can open 1 in 5 of its flags, so real recall falls to 15%, and auto-blocking instead would freeze ~1,350 innocent customers a day, travellers on VPNs like Minh. A is still useful as a cheap *feature* (e.g. trigger an OTP step-up, or rank B's spare 50 slots). `python -m src.signals` reproduces these numbers.

**What could change my answer.** (1) **Overlap A∩B**: if most of B's 90 are also in A, the 50 spare slots should go to A∩(new signal) flags, which may be very precise. (2) **Loss in VND**, not counts: if A's extra 60 frauds are large cash-outs and B's are small, the trade-off flips; I don't know which. (3) **Cost of a false positive** (support calls, churn of high-value customers like Minh) vs cost of a missed fraud. (4) Whether flags can be **scored and ranked**: a ranked A queue would beat 15%.

**Why "confirmed fraud" from customer reports misleads.** Labels only exist where a customer complained. Lan reported #20 but not #17–#19: a rule that flags those tiny charges is scored as a **false positive** (precision looks worse than it is), and fraud nobody reports never enters the 200 (recall looks better than it is). Thao's vague "a huge amount" goes the other way: a blanket dispute can label her legit #1 as fraud. Minh never complained, so his freeze is invisible in these metrics. Labels are biased toward large, noticed amounts, so rules tuned on them learn to miss card testing.

**New signal: micro-transaction burst (card testing)** — `src/signals.py::card_testing_burst`. Flags ≥3 charges of ≤50,000 VND on the same customer + device within 15 minutes (all parameters configurable). On our data it flags exactly Lan #17–#19, which A misses (IP and GPS agree) and B misses (amounts are tiny); catching them gives a warning **14 minutes before** the 4.8M cash-out #20. Tested in `tests/test_signals.py`.
- *Wrongly flags:* gamers buying several in-game items, transit/parking taps, split bills or app-store micro-purchases. Mitigation: escalate only if the device is new for the customer or a large charge follows.
- *How a ring adapts:* spread tests over hours, test with amounts just above 50k, or test each stolen card once from a different device. Counter: count small charges *per device across customers* and use longer windows, which leads back to the cross-account device link from Part 1.

<!-- PART3 -->

---

## Appendix A — Verdict for every transaction

Confidence: H = high, M = medium, L = low. "Attacker infra" = device `A8:20:66:58:8D:41` / `BC:3D:85:22:19:BC` or IP range `156.33.241–242.x`.

| # | Cust. | Amount (VND) | Verdict | Conf. | Evidence relied on most |
|---|---|---|---|---|---|
| 1 | Thao | 1,000,000 | legit | H | Usual device, home GPS (HCMC), Vietnamese IP, local merchant (Tiki) |
| 2 | Thao | 2,000,000 | fraud | H | Attacker device A8:20 (later used on Lan), IP 156.33.241.5; GPS Hai Phong, not home |
| 3 | Thao | 3,000,000 | fraud | H | D.C. spoofed GPS; device BC:3D reappears on #10 with attacker IP; 1,524 km/h from #2. `.0` IP is valid, not a signal |
| 4 | Thao | 3,000,000 | fraud | M | Unknown device, GPS in Ukraine 8,200 km from home; no direct link to attacker infra. IP shared with Minh #15 is weak |
| 5 | Thao | 3,000,000 | fraud | H | D.C. GPS, attacker IP 156.33.241.8, unknown device |
| 6 | Thao | 3,200,000 | fraud | M | GPS in open South Pacific (spoofed), unknown device, IP in same 173.166.x range as #4 |
| 7 | Thao | 3,500,000 | fraud | M | **Data error:** lat −92.25 → GPS ignored. Unknown device, unrelated IP, luxury buy at 23:40 |
| 8 | Thao | 2,000,000 | fraud | H | Attacker device A8:20 used on Lan 6 min before and 8 min after; D.C. GPS; 156.33.242.9 |
| 9 | Thao | 5,000,000 | **can't tell** (leans fraud) | L | **Data error:** IP 156.33.341.9 invalid. For fraud: unknown device, largest amount, IP *looks like* attacker range. For legit: GPS at home. Need: ask Thao, merchant delivery address, device login history |
| 10 | Thao | 2,500,000 | fraud | H | Device BC:3D (same as #3), attacker IP 156.33.241.10, Melbourne GPS at 03:56 |
| 11 | Minh | 350,000 | legit | H | Usual device, home GPS, home IP |
| 12 | Minh | 1,800,000 | legit | H | Usual device; Changi airport, 91 km/h from #11; company-VPN IP |
| 13 | Minh | 4,500,000 | legit | H | Usual device; Tokyo, 509 km/h from #12 (overnight flight); same VPN IP as #12 |
| 14 | Minh | 600,000 | legit | H | Usual device, back home, home IP |
| 15 | Minh | 260,000 | legit | M-H | Usual device, home GPS, small subscription charge. Only oddity: IP shared with Thao #4 (weak, VPN/NAT) |
| 16 | Lan | 85,000 | legit | H | Usual device, home GPS (Hanoi), home IP |
| 17 | Lan | 10,000 | fraud | H | Card-testing burst (3 micro-charges in 5 min) on attacker device, D.C. GPS. Not reported by Lan |
| 18 | Lan | 10,000 | fraud | H | Same as #17 |
| 19 | Lan | 20,000 | fraud | H | Same as #17 |
| 20 | Lan | 4,800,000 | fraud | H | Attacker device shared with Thao, cash-out 14 min after testing, impossible travel to #21. Disputed by Lan |
| 21 | Lan | 55,000 | legit | H | Usual device, home GPS and IP; the "impossible" leg is caused by #20, not by #21 |
