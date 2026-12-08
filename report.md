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
2. **Thao #3 ↔ #10: strong; #10 ↔ attacker: moderate.** #3 (D.C. GPS) and #10 share device `BC:3D:85:22:19:BC`, so the same phone made both. #10's IP `156.33.241.10` is in the range that was used together with the attacker's device on #2, which links #3 to the attacker even though #3's own IP is different. An IP range alone is weak, so I rate this second step moderate. #3 is fraud either way (White House GPS, unknown device, 1,524 km/h from #2).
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

**Why "confirmed fraud" from customer reports misleads.** Labels only exist where a customer complained. Lan reported #20 but not #17–#19: a rule that flags those tiny charges is scored as a **false positive** (precision looks worse than it is), and fraud nobody reports never enters the 200 (recall looks better than it is). Thao's vague "a huge amount" goes the other way: a blanket dispute can label her legit #1 as fraud. Labels are biased toward large, noticed amounts, so rules tuned on them learn to miss card testing.

**New signal: micro-transaction burst (card testing)** — `src/signals.py::card_testing_burst`. Flags ≥3 charges of ≤50,000 VND on the same customer + device within 15 minutes (all parameters configurable). On our data it flags exactly Lan #17–#19, which B misses (amounts are tiny) and A misses whenever the attacker's IP geolocates to the same country as the spoofed GPS; catching them gives a warning **14 minutes before** the 4.8M cash-out #20. Tested in `tests/test_signals.py`.

- *Wrongly flags:* gamers buying several in-game items, transit/parking taps, split bills or app-store micro-purchases. Mitigation: escalate only if the device is new for the customer or a large charge follows.
- *How a ring adapts:* spread tests over hours, test with amounts just above 50k, or test each stolen card once from a different device. Counter: count small charges *per device across customers* and use longer windows, which leads back to the cross-account device link from Part 1.

## Part 3 — AI investigation agent

### 3.1 Review of the summary for Lan #20

**Verdict right (fraud), reasoning almost entirely wrong.** I would not sign this summary.

| Sentence | Accept? | Why |
|---|---|---|
| "FRAUD (confidence 98%)" | Verdict yes, number no | Fraud is correct, but 98% is not earned by the evidence cited, most of which is false |
| "Washington, D.C. at 8:50 PM local time" | **Reject** | 20:50 is **GMT+7**. In D.C. (EDT, UTC−4) that is **9:50 AM**. Also the GPS is probably spoofed, so "made in D.C." is unproven |
| "an unusual hour for this customer" | **Reject** | Lan has 2 prior transactions; there is no baseline for "usual hour" |
| "Device … never been seen on any account before" | **Reject, and inverted** | The device was used on Thao #2, #8 and Lan #17–#19. Being seen before is the strongest evidence |
| "IP 156.33.242.9 is a known VPN address" | **Reject** | #20's IP is `156.33.242.12` (`.9` is Thao #8). "Known VPN" cites no source |
| "history of chargebacks" | **Reject** | Lan disputed one transaction, this one. Fabricated, and it blames the victim |
| "block the device and close the customer's account" | Half | Block the device: yes. Closing the victim's account: harmful. Should be: reissue Lan's card, refund #20, review #17–#19, link to Thao's case |

**Missing evidence:** card-testing #17–#19 minutes before; the device shared with Thao (one attacker, two victims); impossible travel to #21 on Lan's usual device in Hanoi; #20 is not on her usual device `D8:BB:…`.

### 3.2 Flow

```mermaid
flowchart TD
  A[Dispute received: tx_id] --> B[get_transaction_and_customer]
  B --> V{Data valid?<br/>lat/lon, IP, device}
  V -- invalid field --> V2[Mark field 'unknown',<br/>never infer it]
  V --> C[Call evidence tools:<br/>device cross-account, geo & local time,<br/>IP reputation, velocity window]
  V2 --> C
  C --> D[LLM drafts summary<br/>ONLY from tool JSON, every claim cites a tool]
  D --> G{Grounding check<br/>deterministic}
  G -- claim not in tool output --> R[Return to LLM once<br/>with the failed claims]
  R --> G
  G -- passes --> H{Hand to human?}
  H -- "conflicting evidence, invalid key field,<br/>amount above limit, action = freeze or close,<br/>2nd grounding failure, confidence below 0.8" --> HU[needs_human:<br/>analyst gets draft + evidence]
  H -- no --> OUT[Return verdict + evidence + allowed action<br/>analyst approves before any action]
```

The agent never takes an action itself: it only *recommends* from a fixed list.

### 3.3 Tools (all deterministic code, no LLM inside)

| Tool | Input → returns | Prevents |
|---|---|---|
| `get_transaction_and_customer` | tx_id → exact row, customer profile, usual device, dispute history | Wrong IP (`.9` vs `.12`); fake "chargeback history" |
| `check_device_cross_account` | device_id, lookback_days → every customer and tx_id that used it | "Never seen on any account before" |
| `compute_geo_and_local_time` | tx_id → distance/speed from previous valid tx and from home, local time at GPS, data-quality flags | "8:50 PM local time"; missed impossible travel to #21 |
| `check_ip_reputation` | ip → valid?, ASN/owner, VPN/proxy flag *with source*, other customers on this IP | Unsourced "known VPN" claim; using an invalid IP like #9 |
| `get_velocity_window` | customer, device, time, minutes → transactions around it + burst flag | Missing card-testing #17–#19 |

**Why the agent must never do distance or time maths.** LLMs predict text, they don't calculate: the sample shows the exact failure (it read 20:50 as local time and ended up 11 hours off). Time zones, daylight saving and haversine are trivial in code and error-prone in prose; a wrong number then looks authoritative. Code is also testable and gives the same answer every run, which an analyst and an auditor can check.

### 3.4 Grounding check

After drafting, code (not another LLM) extracts every **checkable entity** from the summary: IPs, device IDs, tx_ids, amounts, times, counts and history claims ("never seen", "history of chargebacks"), and requires each to match a field in that case's tool outputs. The output format forces each evidence line to carry a `tool` + `field`; any line without one, or whose value differs from that field, fails. Recommended actions must come from an allowed enum.

*On the #20 summary it would flag:* IP `156.33.242.9` ≠ tool value `.12`; "never seen" vs device tool returning 5 earlier tx; "history of chargebacks" vs dispute count 1; "8:50 PM local" vs tool local time 09:50 EDT; "known VPN" with no reputation result; "close account" not in the action enum.
*It could still miss:* reasoning that is grounded but wrong (true facts, bad inference, e.g. "unusual hour" from 2 data points), important evidence the agent simply **left out** (#17–#19), and a well-calibrated-looking but unjustified confidence number. Omissions are covered by making the evidence tools mandatory and checking that each tool's key finding appears in the summary.

### 3.5 System prompt (≤300 words)

> You are a fraud investigation assistant for GeoTech analysts. You prepare a case summary for one disputed transaction. You do not decide or act; an analyst does.
>
> **Process.** Call `get_transaction_and_customer` first, then all of: `check_device_cross_account`, `compute_geo_and_local_time`, `check_ip_reputation`, `get_velocity_window`. Use only facts returned by these tools in this case.
>
> **Output (JSON):**
>
> - `verdict`: `fraud` | `legit` | `needs_human`
> - `confidence`: 0–1
> - `evidence`: list of `{claim, tool, field, value}`; copy values exactly as returned
> - `contradicting_evidence`: same format; never leave out evidence that weakens your verdict
> - `related_transactions`: tx_ids the tools linked to this case
> - `recommended_action`: one of `none`, `block_device`, `reissue_card`, `refund`, `step_up_auth`, `escalate_to_analyst`
>
> **Never:**
>
> - compute distances, speeds, time zones or local times yourself; use the tool value;
> - state a fact not in a tool output (no "known VPN", "history of…", "unusual for this customer" unless a tool returned it);
> - guess or repair an invalid value (e.g. an IP with an octet above 255); report it as invalid and unknown;
> - recommend closing, freezing or penalising the customer's account;
> - treat a shared IP alone as proof of a link; device, timing and location together are needed.
>
> **Return `needs_human` when:**
>
> - a key field (device, IP, location) is invalid or missing;
> - strong evidence points in both directions;
> - a tool fails or returns nothing;
> - the amount exceeds 10,000,000 VND or the case links more than one customer;
> - your confidence is below 0.8.
>
> State uncertainty plainly. "Can't tell" with reasons is a correct answer.

### 3.6 Trusting it

**Test cases** (each with an analyst-agreed expected output):

1. **Lan #20 → fraud.** Must cite the shared device, card testing #17–#19 and impossible travel to #21; must use IP `.12`; must not recommend closing the account.
2. **Minh #15 → legit.** Shared IP with Thao must be listed as weak/contradicting evidence, not a reason to freeze. Tests the false-positive trap.
3. **Thao #9 → needs_human (can't tell).** Invalid IP must be reported as invalid, not "corrected" to the attacker range; home GPS vs unknown device must both appear.

**Measures to track:** (1) **Grounding accuracy**: share of evidence claims that match tool outputs exactly (target ~100%; any failure is a bug). (2) **Analyst override rate**: share of verdicts or actions analysts change, split by verdict, plus how often `needs_human` was the right call. A rising override rate is the earliest sign the agent should not be trusted.

## AI tools used

I used an AI coding assistant (Claude) heavily: it transcribed the PDF tables, wrote most of the code and tests, and drafted most of this report. My role was to review it: I re-ran every script, checked the numbers against the raw rows, and made sure I can explain and defend each verdict. **One place I disagreed**: the AI's planning notes claimed that a shared-device signal "catches #2". It doesn't in real time: on Sep 5 the device had only been seen on Thao's account, and it reached Lan two weeks later. So the link only explains #2 in hindsight, which is why I chose the card-testing signal for Part 2, because it fires before the cash-out.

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
