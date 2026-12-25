# Discovery note: NDR rescue pilot

Sources: client brief (Ritu Malhotra, Head of Last-Mile Operations) and the kick-off call with Ritu, Karan (TMS engineer) and Fatima (NDR desk lead).

## 1. Problem

About 18% of cash-on-delivery (COD) shipments fail on the first attempt. Each return to origin (RTO) costs the brand ₹150 to ₹200 in two-way freight, and brands are leaving over RTO rates.

## 2. Users

| User | Needs |
|---|---|
| Customer | A quick fix in their own language: English, Hinglish, Hindi script or Tamil. No spam, and a way to say STOP |
| NDR desk (40 people, Gurugram), led by Fatima | See every conversation, take over, receive the cases the bot cannot solve |
| Ritu (ops head) | Number of shipments rescued and cost per rescue |
| Karan (TMS) | A client that respects limits and never double-books |
| Brands | Fewer RTOs, and no promises made in their name |

## 3. Today's process

1. A delivery fails and the TMS raises a non-delivery report (NDR).
2. The desk calls the customer from a spreadsheet.
3. The desk reaches about 35% of customers, usually after the courier has already marked the shipment for return.

The pilot targets two gaps: **reach** (only 35%) and **speed** (too late to act).

## 4. Success metrics

| Metric | Definition | Baseline | Target (4 weeks) |
|---|---|---|---|
| RTO rate, pilot brands | RTO shipments / shipments with an NDR | 31% | below 24% |
| Re-attempt success | delivered on the re-attempt / re-attempts booked | not known | above 70% |
| Median time to resolve | NDR raised to confirmed TMS write | not known | under 2 hours |
| Time to first contact | NDR raised to first message | not known | within 30 minutes |
| Cost per rescued shipment | total running cost / rescued shipments | not known | ₹10 or less |

"Rescued" in the console means a confirmed re-attempt, address correction or prepaid switch. It is not proof of delivery. Real re-attempt success needs delivery results from the TMS.

**Week 1 of a real rollout, measure:** share of NDRs contacted within 30 minutes, reply rate, confirmed outcomes per contact, hand-overs to the desk and their causes, wrong or disputed writes (target zero), failed or unknown TMS writes, and opt-outs.

## 5. Scope

**In the pilot**
- TMS client: retries, rate limit per key, pagination, idempotent writes.
- Chat agent for the five failure reasons, in four language styles.
- Outcomes: new slot, corrected address with pincode check and landmark, prepaid switch, RTO, opt-out.
- Confirmation before every write, except STOP, which takes effect at once.
- One reminder, then the desk. Polite close on abuse.
- Ops console with live list, filters, conversation view, take over and metrics.

**Not in the pilot, and why**

| Left out | Reason |
|---|---|
| Real WhatsApp Business integration | A web chat proves the workflow without approval delays |
| Free-form AI replies | Fixed templates cannot invent a discount or refund |
| AI model reading customer text | Legal bars numbers and addresses in third-party AI logs; rules run on our server |
| Discounts, refunds, free delivery | Never allowed |
| Arguing with "I never ordered this" | If the customer insists, record the return |
| Outbound voice calls | Bonus, after the mandatory items work |

## 6. Operating rules

- Re-attempts: today to 3 days ahead in IST, no Sundays; morning, afternoon or evening.
- Poll the TMS even if a webhook exists, because the webhook drops events. It returns 50 events per page and allows 30 requests per minute per key.
- Check the pincode before writing an address.
- Send an `Idempotency-Key` on every write and reuse it on retries.
- STOP: call the opt-out endpoint and never message that customer again.

## 7. Risks

| Risk | Effect | Mitigation | Remaining gap |
|---|---|---|---|
| A write succeeds but the response is lost | Courier gets the shipment twice | Same key on every retry; unknown writes are retried, not reported as done | Depends on the TMS honouring the key |
| Rules misread a message | Wrong booking or return | Confirm before writing; menu, then hand-over after two misses | New phrasings will be missed |
| Customer data leaks | Legal breach | Phone numbers and emails masked in stored chat; no third-party AI | Addresses are stored in our database; access control and retention rules needed |
| Slow contact | Shipment already marked RTO | Automatic polling | Polling is capped per round, so a large backlog takes longer than 30 minutes; a sleeping free host does not poll |
| TMS outage or rate limit | Delayed writes | Retries with backoff; polling leaves room for writes | A long outage needs a desk alert |
| Bot and human both reply | Confused customer | Bot stays silent after take over | Desk needs a clear release rule |
| Desk overloaded by hand-overs | Cases go stale | Track hand-over causes and fix the common ones | No service-time target agreed |

## 8. Open questions for the client

1. Which brands are in the pilot, and what is their current weekly NDR volume?
2. Does the ₹10 cost limit include messaging fees and desk time?
3. What hours may customers be messaged?
4. How long may conversations and addresses be kept?
5. Can the TMS give delivery results for re-attempts?
6. Who handles hand-overs outside desk hours?
