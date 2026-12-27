# Delivery-NDR: Dellivery NDR Rescue

An agent that reaches customers of failed cash-on-delivery (COD) shipments on a WhatsApp-style chat, in their language, fixes the problem (new slot, corrected address, switch to prepaid, or return), and writes the result back to Dellivery's transport system (TMS). An ops console lets the NDR desk watch every chat, take over, and see rescue metrics.

- **Live app:** https://delivery-ndr-rrxx.onrender.com (the free instance can take about 50 seconds to wake up)
- **Repo:** https://github.com/DebugDyanmo/Delivery-NDR
- **Docs:** [docs/discovery.md](docs/discovery.md) (M1), [ARCHITECTURE.md](ARCHITECTURE.md), [docs/tms-findings.md](docs/tms-findings.md) (what I learned by probing the sandbox)

## Test logins

| Where | Login |
|---|---|
| Ops console | username `ops`, password `123456` |
| Customer side | No login. In the console, open an order and type as the customer, or use the quick-reply chips |
| Automated test hooks | `POST /api/eval/conversations` and `POST /api/eval/conversations/{id}/messages`, enabled with `EVAL_HOOKS=1` on this deployment |

## Try it in two minutes

1. Open the live app and sign in as `ops`.
2. Click an order with status **Waiting**, then a delivery-day chip (for example "Deliver Tuesday evening"), then **Yes**. The status becomes **Rescued** and the TMS write shows under **Behind the Scenes**.
3. Click **Take over**, reply as Ops, then **Hand back to agent**. While Ops has the chat, the agent stays silent.
4. Type `STOP` in another chat: the customer is opted out and gets no further messages.

Customers can answer in their own words or send a number: 1 new delivery time, 2 change address, 3 pay online, 4 return order, 5 talk to our team.

## Feature status

| Item | Status | Notes |
|---|---|---|
| M1 Discovery note | Done | `docs/discovery.md` |
| M2 TMS integration | Done | Retries with backoff, per-key rate limit, pagination, idempotent writes. Unit-tested and probed against the sandbox |
| M3 Conversation agent | Done | Five failure reasons, four languages, confirm-before-write, one reminder, polite close on refusal or abuse, hand-over to a person when it cannot understand. 300 of 300 on the sample conversations |
| M4 Write-back and timeline | Done | Re-attempt, address update, switch to prepaid and return are all confirmed in the sandbox, each recorded exactly once. Every step is in the per-shipment timeline |
| M5 Ops console | Done | Live list (5 s refresh), filters, conversation view, takeover, reply, hand back, metrics, per-shipment timeline |
| M6 Safety | Done | No model is called, so no prompt carries personal data. Phone numbers and emails are masked in stored chats and logs. No refund or discount promises. STOP opts out |
| G1 Eval harness | Done | `backend/eval_samples.py`. Cost note below |
| G2 Per-brand config | Not built | Cut for time. Listed under next steps |
| Bonus: pincode serviceability | Working live | Asks the TMS whether a pincode is valid and served |
| Bonus: Hindi and Tamil script | Working live | Replies in Devanagari and Tamil script |
| Bonus: voice call | Not built | Cut for time and risk |

**"Rescued"** means the customer chose a fix (re-attempt, address update or prepaid) and the TMS accepted it. It does not yet mean delivered. Delivery success after a re-attempt is the first number I would measure in week 1. The console's counters include my own test conversations.

## Run it locally

Backend (Python 3.12):

```bash
cd backend
python -m venv .venv
source .venv/Scripts/activate        # Windows Git Bash. On Mac or Linux: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env                 # then fill in the values below
uvicorn app.main:app --reload
```

Frontend (only needed if you change it; the built site is already in `frontend/dist` and the backend serves it):

```bash
cd frontend
npm install
npm run dev          # http://localhost:5173, proxies /api to the backend on port 8000
npm run build        # then commit frontend/dist
```

Tests and evaluation:

```bash
cd backend
python -m pytest -q
python eval_samples.py ../data/sample_conversations.jsonl   # put the pilot pack's file in data/ first
```

Developer tools in `backend/`:

- `chat.py`: a terminal chat against a running server.
- `run_tests.py`: chat checks against a deployment (`python run_tests.py https://your-app`). It books real shipments in the sandbox.

Neither contains secrets. Both read `backend/.env`.

## Environment variables (`backend/.env.example`)

| Name | Purpose |
|---|---|
| `TMS_BASE_URL` | TMS sandbox address |
| `TMS_API_KEY` | Default sandbox key (ops sync, polling, web chat) |
| `MONGODB_URI` | MongoDB Atlas connection string. Empty means an in-memory store (local use only) |
| `EVAL_HOOKS` | `1` enables the automated test endpoints |
| `OPS_USER`, `OPS_PASSWORD` | Ops console login |
| `PII_SALT` | Salt for hashing phone numbers |
| `REMINDER_AFTER_SECONDS` | Silence before the single reminder (default 900) |
| `POLL_MINUTES`, `POLL_MAX_NEW` | Automatic intake from the TMS (0 means off), and the most new chats per poll |

Never commit `.env`. It is in `.gitignore`.

Polling is set to 1 new conversation per hour on this demo deployment, so unanswered chats do not drown the metrics.

## Cost per rescued shipment (G1)

- **Model cost: ₹0.** The agent is rule-based, with fixed multilingual templates, so there is no per-message model charge.
- **Channel cost:** this build uses a web chat, which costs nothing here. A real WhatsApp Business rollout adds a per-conversation fee that depends on the provider's current price list, which I have not assumed.
- **Formula:** cost per rescue = (conversations started × channel cost per conversation) ÷ shipments rescued.
- **Value:** each rescued shipment avoids an RTO costing ₹150 to ₹200 (the brief). The console's "₹ Saved" counter uses ₹175, the midpoint.

## AI usage log

I used Claude (Anthropic) throughout.

**What I did myself**

- Read the brief and the kick-off material, decided what to build, and set the requirements. I changed the specification as I tested, for example adding a number menu, a hand-over to ops after repeated misses, and honest "I don't know the date" answers.
- Wrote the prompts that told Claude what to build: the TMS client, the conversation agent, the API and the console.
- Set up the backend environment myself: the Python environment, the MongoDB Atlas database, the Render deployment, the environment variables, and the GitHub repository and commits.
- Wrote the frontend specification (layout, behaviours, what to include and what to drop) and designed code for it. I connected it to my live backend and checked every screen in the browser.
- Probed the TMS sandbox by hand (idempotency, dates, pincodes) and tested every flow on the deployed app in English, Hinglish, Hindi and Tamil.
- Found bugs through live testing and reported them: the pincode loop, "payonline" not understood, a date read as an address, "ji" not counted as yes, and "by when?" getting no answer. Each one led to a fix.
- Designed the small patch scripts, ran the tests, then committed and pushed it.

**What the AI did**

| Area | AI's part |
|---|---|
| TMS client | Drafted the retries, rate limiter and idempotent writes |
| Conversation agent | Reviewed the state machine, language rules and reply templates |
| Orchestrator, storage, API | Drafted |
| Ops console | Generated the React and Tailwind code from my specification |
| Fixes | Reviewed the small patch script from the failures I reported |
| README and ARCHITECTURE | Drafted, then edited by me |

## Known limits and next steps

- Per-brand configuration (tone, allowed actions, languages) and the outbound voice call are not built.
- After an address update the agent does not book the re-attempt. That is a separate write, and a next step.
- Intake is by polling. A webhook is better once Dellivery can reach the app.
- Hindi and Tamil wording should be reviewed by a native speaker before a rollout.
- A pincode is checked for validity and service, not for whether it matches the customer's city.
- The agent runs as a single process, so the per-conversation lock is in memory.
- Messages the rules do not understand get a clarifying question, then a hand-over to a person. A model fallback with masked text is the next step.
