# Architecture

## Overview

```mermaid
flowchart LR
    TMS[(Dellivery TMS<br/>sandbox API)] -- "poll open NDRs" --> POLL[Poller]
    POLL --> SVC[Service<br/>orchestrator]
    CUST[Customer chat<br/>web, WhatsApp-style] -- messages --> API[FastAPI]
    API --> SVC
    SVC --> SM[Agent<br/>state machine + language rules]
    SM -- "decision" --> SVC
    SVC -- "idempotent writes<br/>retry + rate limit" --> TMS
    SVC <--> DB[(MongoDB Atlas)]
    OPS[Ops console<br/>React] -- "list, takeover, reply, metrics" --> API
    WORKER[Background worker<br/>30 s] -- "reminders, pending retries" --> SVC
```

One FastAPI process serves the API and the built React console. State lives in MongoDB, so a restart loses nothing.

## The main idea

**The agent only decides. The service does the work.**

- `app/agent/` is plain Python with no network, database or model calls. Given the conversation so far and one customer message, it returns replies and, at most, one **action** for the service to carry out. That makes it easy to test: it runs against the 300 sample conversations with no mocks.
- `app/service.py` does everything with side effects: the TMS writes, the database, the timeline, locking and retries.

## Code map

| File | Job |
|---|---|
| `app/agent/machine.py` | State machine: states, `start`, `step`, `write_result`, `write_rejected`, `on_silence` |
| `app/agent/nlu.py` | Language rules: opt-out, abuse, discount asks, yes/no, dates, slots, pincodes, addresses |
| `app/agent/replies.py` | Fixed reply templates in English, Hinglish, Hindi and Tamil |
| `app/tms/client.py` | TMS client: retries, backoff, per-key rate limit, pagination, idempotency keys |
| `app/service.py` | Orchestrator: start conversations, handle messages, perform writes, polling, worker jobs, takeover, metrics |
| `app/store.py` | MongoDB store, and an in-memory store for tests |
| `app/pii.py` | Masking and hashing helpers, log filter |
| `app/main.py` | HTTP routes, login, background tasks, serves `frontend/dist` |
| `eval_samples.py` | Runs the sample conversations through the agent and reports outcome accuracy |
| `frontend/` | React, Vite and Tailwind ops console and customer chat view |

## Conversation states

`collecting` (needs a detail) → `confirming` (reads the choice back) → `writing` (TMS write in flight or unconfirmed) → `resolved`.

Other ends: `opted_out` (STOP), `closed` (abuse or refusal), `ops` (handed to a person), `human` (an ops user has taken over, so the agent is silent).

Intents: re-attempt, address update, switch to prepaid, return (RTO), opt-out. The customer can type a day, an address or a choice in their own words, or send a number from the menu. **The agent never writes before the customer says yes to a read-back.**

**Where a person takes over.** The chat is handed to ops when: the customer sends two messages in a row the rules cannot understand, gives three wrong pincodes in a row, picks "talk to our team", or the TMS cannot confirm a write after about 5 minutes. Ops can also take over at any time from the console.

**The agent never states what it does not know.** After a booking it repeats the date it wrote to the TMS. For anything else ("by when?" after a return), it says it has no exact date and offers the team.

## Data model (MongoDB)

| Collection | Key fields |
|---|---|
| `conversations` | `_id`, `tenant` (hash of the TMS key), `awb`, `ndr_id`, `brand`, `reason`, `city`, `customer_name` (first name), `phone_masked`, `phone_hash`, `owner` (`bot` or `human`), `state`, `outcome`, `pending` (unconfirmed write), `pending_tries`, `conv` (the agent's saved state: language, intent, slots, change counter, flags), timestamps |
| `messages` | `conv_id`, `role` (bot, customer, human), `text` (phone numbers and emails masked), `at` |
| `events` | `conv_id`, `awb`, `event`, `detail`, `at`. This is the per-shipment timeline |
| `opt_outs` | `hash` (salted phone hash), `at` |

A unique index on `(tenant, awb, ndr_id)` means one NDR can never start two conversations. A per-NDR lock stops the poller and a chat request from starting the same one at once. A unique index on `opt_outs.hash` keeps the opt-out list a set.

Timeline events: `CONVERSATION_STARTED`, `CUSTOMER_MESSAGE`, `BOT_REPLY`, `STATE_CHANGED`, `REMINDER_SENT`, `TMS_WRITE_OK`, `TMS_WRITE_UNKNOWN`, `TMS_WRITE_REJECTED`, `TMS_WRITE_GAVE_UP`, `OPTED_OUT`, `HUMAN_TAKEOVER`, `HUMAN_MESSAGE`, `HUMAN_RELEASED`, `NO_REPLY_HANDOFF`, `PINCODE_CHECK_SKIPPED`.

## Handling one customer message

1. Take the per-conversation lock, so two messages never run at once.
2. Store the message with phone numbers masked, and log a `CUSTOMER_MESSAGE` event (length only).
3. If the text has a six-digit pincode, ask the TMS whether it is valid and served.
4. Run `machine.step`. It returns replies and maybe one action.
5. If there is an action, perform the TMS write (below), then turn the result into a reply.
6. Store replies, log state changes, save the conversation, release the lock.

The eval endpoint returns only after step 5, so the replies include the outcome of the write.

## Intake from the TMS

`poll_new` walks the open NDRs and starts a conversation for each one that has none yet, up to `POLL_MAX_NEW` per run. It runs every `POLL_MINUTES` (0 means off). The ops console's **+ Trigger NDR** button calls the same intake code for one more NDR, as a manual pull.

## TMS integration and idempotency

What I learned by probing the sandbox (`docs/tms-findings.md`):

- Same `Idempotency-Key`, same body: replayed, no second write.
- **New key, same body: booked twice.** So a retry must reuse its key.
- Same key, different body: silently returns the first result.

The design that follows:

- Key = hash of AWB, NDR id, action, payload, and a per-conversation change counter (`seq`). The key is computed once, **before** the retry loop, so every retry of one write sends the same key. A later change of mind (A, then B, then A) gets a new counter, so the final choice is not swallowed by the first key.
- Retries: network errors, timeouts and 5xx retry with exponential backoff (0.5 s doubling, capped at 8 s) plus jitter. A 429 waits for `Retry-After`. A 4xx is never retried.
- Rate limit: a sliding window of 28 calls per minute **per API key**, kept in memory under a hash of the key, because the test hooks bring their own key. The limit is 30, and I leave a margin.
- Pagination: `iter_ndrs` follows `next_page` until it is null.

### When a write fails

| What the TMS does | What the customer sees | What happens |
|---|---|---|
| 200 | "Done" message | `TMS_WRITE_OK`, outcome saved |
| 4xx (for example `SUNDAY`, `BAD_DATE`, `BAD_PINCODE`) | Asked for a different date or pincode | `TMS_WRITE_REJECTED`; unknown codes go to ops |
| 5xx or timeout after retries | "We're still confirming this" | `TMS_WRITE_UNKNOWN`. The action is kept as `pending` |

While the customer is waiting, the client makes 2 retries. A pending write is then retried by the worker every 30 seconds with the **same key**, so it is safe even if the first attempt landed and only the response was lost. After 10 rounds (about 5 minutes) the chat goes to ops and `TMS_WRITE_GAVE_UP` is logged, so a person checks the TMS. The customer is never told something is done before the TMS has confirmed it. While a write is in flight, repeated messages ("yes", "ok") get a holding reply and cause no second write.

## Safety (M6)

- **STOP:** an exact stop word or a clear "stop messaging me" phrase opts the customer out. The phone's salted hash goes into `opt_outs` first, then the TMS opt-out call is made on a best-effort basis. A later NDR for the same phone is never contacted.
- **Abuse is not an opt-out.** "Stop wasting my time" closes the chat politely and does not opt the customer out.
- **No promises:** replies are fixed templates. A discount or refund request gets "I can't offer discounts or refunds" and the offer of a re-attempt or return.
- **PII:** the agent calls no model, so nothing personal is sent to one. Phone numbers are removed before any parsing and masked in stored chat text. The phone is kept as a salted hash plus its last four digits. A log filter masks phone numbers, emails and long digit strings, and message bodies are never logged. `pii.mask_for_llm` is ready if a model fallback is added later. Addresses stay in the database as the system of record, and are visible to ops.

## Frontend

A single page: login, a top bar with live counters (rescued, ₹ saved, rate, average time to resolve), a filterable order list, a WhatsApp-style chat with quick replies, takeover controls, and a collapsible "Behind the Scenes" panel with the write-back summary and the per-shipment timeline. The list refreshes every 5 seconds and the open chat every 3 seconds. The ops API uses HTTP Basic auth, and the password is kept in memory only.

## Deployment

- Render free web service, root `backend`. Build: `pip install -r requirements.txt`. Start: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`.
- MongoDB Atlas free cluster.
- The built frontend (`frontend/dist`) is committed, so the server needs no Node build.
- A monitor pings `/api/health` every 5 minutes so the free instance stays awake and the background worker keeps running.

## Trade-offs

| Decision | Why | Cost |
|---|---|---|
| Rule-based agent, no LLM | Predictable, testable, free, and nothing personal leaves the server. The outcomes are structured | Wording outside the rules gets a clarifying question, then a hand-over to a person. A model fallback with masking is the next step |
| Polling, not a webhook | The app has no stable public address for the TMS to call during the pilot | Up to one polling interval of delay |
| One process, in-memory locks | Simple, and enough for a pilot | Cannot run several instances without a shared lock |
| Per-key rate limit in memory | The test hooks use their own keys | Resets on restart |
| TMS key stored with the conversation | The worker needs it to retry a write later | Should move to a secrets store before production |
| Fixed multilingual templates | No risk of invented promises | Replies feel less natural. Hindi and Tamil need a native review |
| Pincode checked for validity and service only | The TMS endpoint does not return a city | A real pincode from another city passes, but the customer confirms the whole address before anything is written |
| Hand over to a person at the dead ends I found | A stuck customer is worse than a slower answer | More work for the desk, which the metrics will show |
| "Rescued" means the TMS accepted a fix | Delivery is not known yet | The honest number comes from re-attempt outcomes in week 1 |

## What I would measure in week 1 of a real rollout

1. **Reach:** the share of NDRs where the customer replied at all, compared with what the desk reaches by phone today.
2. **Rescue rate:** the share of contacted shipments that end as a re-attempt, address update or prepaid, compared with RTO.
3. **Re-attempt success:** shipments actually delivered on the booked re-attempt, which is the number that proves the rescue was real.
4. **Wrong writes:** reschedules or address changes the ops desk had to undo, with the timeline for each.
5. **Unrecognised messages:** what customers said that the rules did not understand, reviewed weekly to improve them.
6. **Time to first reply and time to resolve**, and the share handed to ops, with the reasons.
7. **Opt-outs and complaints**, which warn that contact is too aggressive.
8. **Cost per rescue**, once real channel fees are known.
