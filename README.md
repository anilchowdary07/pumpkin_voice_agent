# pumpkin_voice_agent

An India-first, multi-tenant **AI Business Voice Agent Platform** for real-time inbound and outbound customer phone calling, powered by **Google Gemini Live API** (`google-genai`) and Indian cloud telephony (**Exotel AgentStream**, **Plivo India**, and **Vobiz**).

---

## Key Capabilities

### 1. Real-Time Inbound & Outbound Voice Calls
- **Native Speech-to-Speech Streaming:** Uses `gemini-3.8-live` (`v1alpha` `BidiGenerateContent` WebSocket) for low-latency, full-duplex conversations with native barge-in interruption handling (`clear` carrier playback buffer on caller speech).
- **Long-Call Reliability:** Configured with `ContextWindowCompressionConfig` (`SlidingWindow`) and `SessionResumptionConfig` (`GoAway` reconnect handling) plus silence watchdog & clean hangup lifecycle.
- **Deterministic Business Tools:** The AI voice representative can only confirm actions after deterministic backend execution (`lookup_business_info`, `capture_customer_details`, `schedule_callback_request`, `escalate_to_human`, `record_customer_opt_out`, `end_call_politely`), with full `AuditLog` tracking.
- **Indian Multilingual Support:** Configured for `en-IN`, `hi-IN`, `ta-IN`, `te-IN`, `kn-IN`, `ml-IN`, `bn-IN`, `mr-IN`, `gu-IN`, `pa-IN`, and natural Hinglish code-switching.

### 2. India Telephony & TRAI Compliance Guardrails
- **Pluggable Carrier Adapters (`backend/app/telephony/`):**
  - **Exotel** (`AgentStream` / Voicebot Applet WebSockets + `Calls/connect.json`)
  - **Plivo India** (`audio/x-l16;rate=16000` bidirectional `<Stream>` XML + REST Call API)
  - **Vobiz** (India SIP / WebSocket media streaming)
- **Audio Pipeline (`audio.py`):** Pure-NumPy PCM resampling (`16 kHz` ↔ `24 kHz` / `8 kHz`) and G.711 μ-law ↔ 16-bit linear PCM conversion (Python 3.14 compatible).
- **TRAI TCCCPR & IST Controls (`compliance.py`):**
  - `+91` E.164 phone normalization & validation
  - Explicit opt-in consent requirement & instant opt-out enforcement
  - `registered_dnd` blocking on promotional calls (`140` vs `1600`/`1601` service series checks)
  - `Asia/Kolkata` (`09:00–20:00 IST`) outbound calling window
  - Duplicate-call cooldown, daily tenant call limits, and bounded retries for `busy`/`no_answer`/`failed` calls

### 3. Feedback Intelligence & Excel Reports
- Post-call structured analysis powered by `gemini-3.8-flash` (`response_schema`), capturing **positive, mixed, neutral, and negative** sentiment, liked/disliked points, main complaint, improvement suggestions, topics, urgency, and human follow-up flags.
- One-click multi-sheet **Excel (`.xlsx`)** export (`Call & Feedback Report` + `Summary`).

### 4. Multi-Tenant Operations Dashboard (`frontend/`)
- Next.js 15 + TypeScript + Tailwind CSS console with JWT + RBAC (`owner`, `admin`, `operator`, `viewer`), strict `business_id` isolation, CSV/Excel customer import, transcript & feedback drawer, and IST / INR (`₹`) formatting.

---

## Project Structure

```text
pumpkin_voice_agent/
├── .env.example                 # Environment variable template (never commit .env)
├── backend/
│   ├── pyproject.toml           # Python 3.11+ dependencies managed via uv
│   ├── seed_demo.py             # Optional [DEMO] India clinic workspace seeder
│   ├── app/
│   │   ├── main.py              # FastAPI entrypoint + DB-backed background worker
│   │   ├── config.py            # Pydantic settings
│   │   ├── database.py          # SQLite WAL (local) / PostgreSQL (production)
│   │   ├── models.py            # Multi-tenant ORM schema
│   │   ├── auth.py              # PBKDF2 hashing, JWT, RBAC guards
│   │   ├── api/                 # Auth, business, customer, call, analytics, telephony, demo routes
│   │   ├── telephony/           # Exotel, Plivo India, Vobiz adapters + audio resampling
│   │   ├── voice_engine/        # Gemini Live session, WS bridge, prompts, deterministic tools
│   │   ├── intelligence/        # Structured feedback analyzer + openpyxl .xlsx export
│   │   └── workers/             # India compliance guardrails + async job runner
│   └── tests/                   # Pytest unit & integration test suite
└── frontend/
    └── src/app/                 # Overview, Calls, Outbound, Customers, Feedback, Settings, Login
```

---

## Local Setup

### Prerequisites
- Python `3.11+` (tested on `3.14`) and [`uv`](https://docs.astral.sh/uv/)
- Node.js `20+` and `npm`
- A Google Gemini API key from [Google AI Studio](https://aistudio.google.com/)
- An India telephony account (**Exotel Developer Trial**, **Plivo India**, or **Vobiz**) and [`ngrok`](https://ngrok.com/) for live PSTN calls

### 1. Configure Environment Variables

```bash
cp .env.example .env
```

Update `.env` with:
- `GEMINI_API_KEY`: Your Google Gemini API key
- `JWT_SECRET_KEY`: Random hex secret (`python3 -c "import secrets; print(secrets.token_hex(32))"`)
- `PUBLIC_BASE_URL`: Your `https://...` ngrok URL when testing live carrier webhooks
- Carrier credentials for `exotel`, `plivo`, or `vobiz`

### 2. Run the Backend

```bash
cd backend
uv sync --extra dev
uv run uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Run the backend test suite:

```bash
cd backend
uv run pytest -v
```

### 3. Run the Frontend

```bash
cd frontend
npm install
npm run dev
```

Open `http://localhost:3000/login` to create an isolated business workspace (or optionally run `cd backend && uv run python seed_demo.py` to seed a clearly labeled `[DEMO]` India workspace).

### 4. Connect a Real Indian Phone Number (PSTN)

1. Start a tunnel: `ngrok http 8000`
2. Set `PUBLIC_BASE_URL=https://<your-subdomain>.ngrok-free.app` in `.env` and restart the backend.
3. Add your Indian DID in **Settings → India phone numbers (DIDs)**.
4. Point your carrier's inbound webhook URL to:
   - **Exotel:** `https://<your-ngrok>/api/telephony/exotel/inbound`
   - **Plivo India:** `https://<your-ngrok>/api/telephony/plivo/inbound`
   - **Vobiz:** `https://<your-ngrok>/api/telephony/vobiz/inbound`
5. Status callback URL: `https://<your-ngrok>/api/telephony/{provider}/status`

---

## Security & Compliance Notes
- Never commit `.env` or `*.db` files (both are ignored via `.gitignore`).
- Google AI Studio Free Tier data may be used by Google to improve products; use Paid Tier or Vertex AI (`asia-south1`) before processing production customer PII under India's DPDP Act.
- For production outbound calling in India, register as a Principal Entity on operator DLT, declare A2P/AI CLIs with your telecom provider, and use `140xx` numbers for promotional calls and `1600xx`/`1601xx` numbers for service/feedback calls.
