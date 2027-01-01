# Voice Patient Registration

An AI phone agent that registers new patients by voice. A caller dials a US phone number, talks naturally with
the agent, confirms their details, and is saved to a PostgreSQL database. A REST API and a small dashboard
show every registered patient and each call's transcript.

![CI](https://github.com/mahnooriqbal212/voice-patient-registration/actions/workflows/ci.yml/badge.svg)

> All data in this system is synthetic. Please do not give real personal or medical details on the call.

## Try it

> **Please wake the server first.** It runs on Render's free plan, which sleeps after 15 quiet minutes.
> Open the health link below and wait until it shows `{"status":"ok"}` (up to about a minute). Then call.

| What | Link |
|---|---|
| Phone number (US) | `+1 (XXX) XXX-XXXX` |
| Health check (wake-up) | `https://<api-host>/health` |
| Dashboard | `https://<api-host>/` |
| API base URL | `https://<api-host>` |
| Interactive API docs | `https://<api-host>/docs` |

**Suggested test calls**

1. **Happy path:** register as a new patient; give the details in any order; confirm the read-back.
2. **Corrections:** "Actually, my last name is spelled D-A-V-I-S."
3. **Invalid values:** a birth date in the future, a 9-digit phone number, a state like "XY".
4. **Start over:** say "Let's start over" halfway through.
5. **Returning caller:** call again from the same number; the agent recognizes you and offers to update.
6. **Check the result:** open the dashboard or `GET /patients?last_name=...`.

## Features

- Natural phone conversation (no menus), handles interruptions, corrections, out-of-order answers and "start over"
- Collects all required fields, then offers the optional ones (email, insurance, emergency contact, ...)
- Reads everything back and saves only after the caller confirms; a dropped call never leaves a half-saved record
- Server-side validation of every field: the AI cannot save invalid data
- Duplicate detection: a returning caller is recognized by phone number and offered an update
- Call transcripts saved and shown on the dashboard
- REST API with filters, partial updates and soft delete; every reply uses one `{data, error}` shape
- Final registration payload logged to stdout
- Dockerized; tests run in GitHub Actions; Render deploys only after the checks pass

## Architecture

```
 Caller ──phone──► Vapi  (speech-to-text · GPT-4o-mini · text-to-speech · system prompt)
                     │
                     │  tool calls + end-of-call report  (HTTPS, shared secret header)
                     ▼
            FastAPI (Docker on Render) ─────────► PostgreSQL (Neon)
            ├── POST /vapi/tools    find_patient_by_phone · register_patient · update_patient
            ├── POST /vapi/events   end-of-call report → transcript saved
            ├── /patients           REST API  {data, error}
            ├── /                   dashboard (server-rendered page)
            └── /health             wake-up / health check

 GitHub push ──► GitHub Actions (pytest + Postgres) ──checks pass──► Render auto-deploy
```

**One call, step by step**

1. Vapi answers the call and runs the conversation with the system prompt in [`vapi/system_prompt.md`](vapi/system_prompt.md).
2. At the start, the agent calls `find_patient_by_phone` with the caller's number to detect a returning patient.
3. After the read-back and the caller's "yes", it calls `register_patient` (or `update_patient`).
4. The backend validates every field with the same Pydantic rules as the REST API. If a field is invalid, the
   tool replies with a short sentence (for example "The date of birth cannot be in the future."), and the agent
   asks again for that field only.
5. On success the agent says goodbye by name; the backend logs the saved payload to stdout.
6. When the call ends, Vapi sends an end-of-call report; the transcript is stored with the call.

## Tech stack and why

| Part | Choice | Why |
|---|---|---|
| Voice platform | Vapi | Real US number, speech recognition, natural voices, interruption handling and turn-taking out of the box, so the work goes into the conversation and the data, not telephony plumbing |
| LLM | GPT-4o-mini (inside Vapi) | Fast replies on a live call, reliable tool calling, low cost |
| Agent design | Vapi assistant with tool calling | On a phone call every extra second feels broken. A separate agent framework (for example LangGraph) would add a network hop and latency without adding value for a single linear task |
| Backend | FastAPI (Python 3.12) | Typed, fast, automatic OpenAPI docs, Pydantic validation |
| Database | PostgreSQL on Neon, SQLAlchemy 2 + Alembic | Relational data with real constraints (CHECKs for state, ZIP, sex), survives restarts and redeploys, versioned migrations |
| Dashboard | Jinja2 page served by FastAPI + Pico.css | One service and one wake-up; fast, no separate frontend to host |
| Hosting | Render (Docker) | Same container locally and in production |
| CI/CD | GitHub Actions + Render "After CI Checks Pass" | Tests run against a real Postgres on every push; a failing test blocks the deploy |

## Design decisions

- **Validation lives in the backend, not only in the prompt.** The prompt guides the conversation; the API
  guarantees the data. The same rules serve the REST API and the voice tools.
- **Save only after confirmation.** Nothing is written during the conversation, so a dropped call or "start
  over" cannot leave a partial record.
- **Soft delete.** `DELETE` sets `deleted_at`; deleted patients are hidden from every read but kept for history.
- **Phone numbers stored as 10 digits.** "+1 (555) 123-4567", "555-123-4567" and "5551234567" are the same number.
- **Duplicates:** the same phone number on a new call leads the agent to ask whether the caller is that patient
  (family members can share a phone, so the number is not unique).
- **Dates:** the API accepts `MM/DD/YYYY` and `YYYY-MM-DD`, and always returns `YYYY-MM-DD`.
- **Webhook security:** every Vapi request must carry a shared secret header; anything else gets 401.
- **One reply shape:** `{"data": ..., "error": null}` on success, `{"data": null, "error": {"code", "message",
  "details"}}` on failure, including 404, 405, 422 and 500 (500s carry a reference id, never a stack trace).

## API

Base URL: `https://<api-host>`. Full interactive docs at `/docs`.

| Method | Path | Description | Success |
|---|---|---|---|
| GET | `/patients` | List patients; filters `last_name`, `date_of_birth`, `phone_number` | 200 |
| GET | `/patients/{patient_id}` | One patient | 200 / 404 |
| POST | `/patients` | Create a patient (validated) | 201 / 422 |
| PUT | `/patients/{patient_id}` | Partial update | 200 / 404 / 422 |
| DELETE | `/patients/{patient_id}` | Soft delete | 200 / 404 |
| GET | `/health` | Health check | 200 |

Example:

```bash
curl "https://<api-host>/patients?last_name=Davis"
```

```json
{
  "data": [
    {
      "patient_id": "4b1f...",
      "first_name": "Jane",
      "last_name": "Davis",
      "date_of_birth": "1990-05-14",
      "sex": "Female",
      "phone_number": "5551234567",
      "address_line_1": "12 Oak Street",
      "city": "Austin",
      "state": "TX",
      "zip_code": "78701",
      "created_at": "...",
      "updated_at": "..."
    }
  ],
  "error": null
}
```

## Running locally

Requirements: Docker Desktop.

```bash
git clone https://github.com/mahnooriqbal212/voice-patient-registration.git
cd voice-patient-registration
cp .env.example .env          # then fill in your own values
docker compose up -d --build  # app on http://localhost:8000, Postgres inside Docker
docker compose exec app pytest -q
```

Docker Compose always uses its own local Postgres, whatever `DATABASE_URL` says in `.env`, so local runs and tests
never touch the hosted database.

To test the voice flow locally, expose port 8000 with a tunnel (for example ngrok) and set the tunnel URL as
the assistant's server URL in Vapi.

## Environment variables

| Name | Purpose |
|---|---|
| `APP_ENV` | `development` or `production` |
| `DATABASE_URL` | PostgreSQL URL (`postgresql+psycopg://...`, `?sslmode=require` on Neon) |
| `VAPI_SECRET` | Shared secret Vapi sends with every webhook request |
| `LOG_LEVEL` | Logging level (default `INFO`) |

The OpenAI key and the phone number live in Vapi's dashboard, not in this app. See [`.env.example`](.env.example).

## Project structure

```
app/            FastAPI app: config, errors, database, models, schemas, services, routers, Vapi webhook, dashboard
alembic/        database migrations
vapi/           system prompt (commented), tool definitions, assistant settings
tests/          pytest suite (real Postgres test database)
.github/        CI workflow
render.yaml     Render Blueprint
```

## Testing

`pytest` runs against a real PostgreSQL test database (locally in Docker, in CI as a service container). It
covers field validation edge cases, every API endpoint and status code, soft delete, filters, the reply shape,
the Vapi webhook (secret check, each tool, validation errors read back as sentences, database failure) and
duplicate detection.

## Known limitations

- **Free hosting sleeps.** The first request after 15 quiet minutes waits up to about a minute; wake the server
  before calling. A paid instance or a keep-alive ping removes this.
- **The REST API has no authentication**, so reviewers can test it directly. A production system would require
  API keys or OAuth, role-based access and audit logging.
- **Not HIPAA-ready.** Synthetic data only; production would need a BAA with every vendor, encryption of
  sensitive fields at rest and access auditing.
- Speech recognition can mishear unusual names; the read-back and spelling corrections are the safeguard.
- English only.

## Next steps

- Appointment scheduling after registration
- Spanish (and other languages) with language detection at the start of the call
- Authentication and audit log for the API and the dashboard
- Field-level encryption for date of birth, phone and insurance details
- Call analytics: completion rate, average call length, fields most often corrected

## License

[MIT](LICENSE) © 2027 mahnooriqbal212
