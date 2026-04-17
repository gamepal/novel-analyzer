# Novel Analyzer System Design

Novel Framework Extraction & Structure Reorganization System (小说框架提取与结构重组系统)

**Design Doc v3.0 — 2026-04-17**

---

## 1. Overview

A system that batch-uploads completed novel TXT files to the cloud, where LLMs automatically extract frameworks, reorganize structure, and output 60-chapter outlines as downloadable plain text. Internal use only.

**Core goal:** Convert ~5,000 completed novels into standardized 60-chapter outline assets, processing 20–80 novels/day.

**Input:** Local TXT, single file ≤ 5MB, 5,000–1,000,000 characters, chapter count variable, may have no chapter markers.

**Output:** One TXT per novel containing style analysis, story framework, character network, world settings, main plot threads, stage division, and chapters 01–60 summaries.

---

## 2. Tech Stack

| Component | Technology |
|---|---|
| Backend | Python 3.12 + FastAPI |
| Frontend | Next.js (React) + Tailwind CSS |
| Database | PostgreSQL 16 |
| Queue/Cache | Redis 7 (Streams + Pub/Sub) |
| LLM Providers | Anthropic, Moonshot (Kimi), Google (Gemini) — direct API keys |
| Auth | JWT (access + refresh tokens) |
| File Storage | Local filesystem (Docker volume) |
| Deployment | Docker Compose on a single VPS |
| Migrations | Alembic |

---

## 3. Project Structure

```
novel-analyzer/
├── docker-compose.yml
├── .env.example
├── backend/
│   ├── Dockerfile
│   ├── pyproject.toml
│   ├── alembic/                  # DB migrations
│   │   └── versions/
│   ├── app/
│   │   ├── main.py               # FastAPI app entry
│   │   ├── config.py             # Settings (env-based, pydantic-settings)
│   │   ├── models/               # SQLAlchemy ORM models
│   │   │   ├── user.py
│   │   │   ├── task.py
│   │   │   ├── slice_unit.py
│   │   │   ├── node_card.py
│   │   │   ├── model_plan.py
│   │   │   ├── task_analysis.py
│   │   │   ├── beat_sheet.py
│   │   │   ├── chapter_version.py
│   │   │   ├── global_constant.py
│   │   │   ├── token_log.py
│   │   │   └── audit_log.py
│   │   ├── schemas/              # Pydantic request/response schemas
│   │   ├── api/                  # HTTP route handlers
│   │   │   ├── auth.py           # Login, JWT refresh, signout
│   │   │   ├── tasks.py          # Upload, list, status, restart
│   │   │   ├── chapters.py       # Review, regenerate, adopt, rollback
│   │   │   ├── admin.py          # User mgmt, model plans
│   │   │   └── download.py       # On-demand F-stage assembly
│   │   ├── ws/                   # WebSocket handlers
│   │   │   └── progress.py       # Per-task progress push
│   │   ├── worker/               # Pipeline worker
│   │   │   ├── consumer.py       # Redis Stream consumer loop
│   │   │   └── stages/
│   │   │       ├── stage_b.py    # Hierarchical summarization
│   │   │       ├── stage_c.py    # Skeleton reconstruction
│   │   │       ├── stage_d.py    # Beat sheet generation
│   │   │       ├── stage_e.py    # Chapter expansion
│   │   │       └── stage_f.py    # Plain text assembly
│   │   ├── llm/                  # LLM adapter layer
│   │   │   ├── adapter.py        # Unified protocol + factory
│   │   │   ├── anthropic.py
│   │   │   ├── moonshot.py
│   │   │   └── gemini.py
│   │   ├── services/             # Business logic
│   │   │   ├── slicer.py         # Text slicing (chapter-aware + fixed-size)
│   │   │   ├── validator.py      # Word count, name check, consistency
│   │   │   ├── allocator.py      # D-stage 60-chapter allocation algorithm
│   │   │   ├── assembler.py      # F-stage TXT assembly (download-mode)
│   │   │   └── token_counter.py  # Token accounting + limit checking
│   │   └── infra/                # Infrastructure layer
│   │       ├── rate_limiter.py   # Token bucket per provider (Redis + Lua)
│   │       ├── retry.py          # HTTP retry with exponential backoff
│   │       └── redis_client.py   # Redis connection + Stream/Pub/Sub helpers
│   └── tests/
├── frontend/
│   ├── Dockerfile
│   ├── package.json
│   └── src/
│       ├── app/
│       │   ├── login/
│       │   ├── dashboard/
│       │   ├── tasks/
│       │   │   ├── new/
│       │   │   └── [id]/
│       │   │       └── chapters/
│       │   │           └── [ch]/
│       │   └── admin/
│       │       ├── users/
│       │       └── model-plans/
│       ├── components/
│       ├── hooks/
│       │   └── useTaskWebSocket.ts
│       └── lib/
│           └── api.ts            # API client
├── nginx/
│   └── nginx.conf
└── uploads/                      # Docker volume mount point
```

---

## 4. Docker Compose Services

| Service | Image | Purpose | Ports |
|---|---|---|---|
| `postgres` | postgres:16 | Database | 5432 (internal) |
| `redis` | redis:7 | Streams + Pub/Sub + rate limiter state | 6379 (internal) |
| `api` | backend/ | FastAPI HTTP + WebSocket (uvicorn) | 8000 (internal) |
| `worker` | backend/ (entrypoint: `python -m app.worker.consumer`) | Redis Stream consumer, runs pipeline | — |
| `frontend` | frontend/ | Next.js (`next start`) | 3000 (internal) |
| `nginx` | nginx:alpine | Reverse proxy | 80, 443 (external) |

**Routing (nginx):**
- `/` → `frontend:3000`
- `/api/*` → `api:8000`
- `/ws/*` → `api:8000` (WebSocket upgrade)

Workers scale via `docker compose up --scale worker=2`.

---

## 5. Data Model

Adopts the PRD's 10-table DDL (Appendix A) with PostgreSQL adaptations, plus one additional `users` table.

### 5.1 PostgreSQL Adaptations

| PRD (MySQL) | PostgreSQL |
|---|---|
| `VARCHAR(36)` for IDs | `UUID` with `gen_random_uuid()` default |
| `ENUM(...)` inline | Named `ENUM` types (e.g., `task_status_enum`) |
| `LONGTEXT` | `TEXT` |
| `JSON` | `JSONB` |
| `ON UPDATE CURRENT_TIMESTAMP` | Application-level or trigger |

### 5.2 Additional Table: `users`

| Column | Type | Description |
|---|---|---|
| `id` | UUID (PK) | |
| `email` | VARCHAR(255) UNIQUE | |
| `password_hash` | VARCHAR(255) | bcrypt |
| `role` | ENUM('admin','user') | |
| `created_at` | TIMESTAMP | |

### 5.3 Foreign Keys

- `tasks.model_plan_id` → `model_plans.id`
- `tasks.user_id` → `users.id`
- `node_cards.task_id` → `tasks.id`
- `node_cards.slice_id` → `slice_units.id`
- `task_analysis.task_id` → `tasks.id`
- `beat_sheets.task_id` → `tasks.id`
- `chapter_versions.task_id` → `tasks.id`
- `token_logs.task_id` → `tasks.id`
- `audit_logs.task_id` → `tasks.id`
- `audit_logs.operator_id` → `users.id`

### 5.4 Additional Columns (not in PRD DDL)

- `tasks.user_id` (`UUID NOT NULL`, FK → `users.id`) — tracks task ownership for per-user listing and access control.

### 5.5 Special Cases

- `slice_units.id` remains `VARCHAR(64)` — content-addressable format `{file_hash[:8]}-{start_byte}-{end_byte}`, not UUID, for cross-task reuse by `file_hash`.
- `chapter_versions.is_active` has no default value; must be explicitly set on insert.
- All other PRD constraints preserved exactly.

---

## 6. API Design

### 6.1 Auth

| Method | Path | Description |
|---|---|---|
| `POST` | `/api/auth/login` | Email + password → JWT access + refresh tokens |
| `POST` | `/api/auth/refresh` | Refresh token → new access token |
| `POST` | `/api/auth/signout` | Invalidate refresh token |

### 6.2 Tasks (User)

| Method | Path | Description |
|---|---|---|
| `POST` | `/api/tasks` | Upload TXT + select model plan → create task |
| `GET` | `/api/tasks` | List user's tasks (paginated, filterable by status) |
| `GET` | `/api/tasks/:id` | Task detail — status, progress, stats |
| `GET` | `/api/tasks/:id/download` | On-demand download-mode F assembly → TXT file |

### 6.3 Chapter Review (User)

| Method | Path | Description |
|---|---|---|
| `GET` | `/api/tasks/:id/chapters` | List 60 chapters with active version and flags |
| `GET` | `/api/tasks/:id/chapters/:ch/versions` | All versions for a chapter |
| `POST` | `/api/tasks/:id/chapters/:ch/regenerate` | Trigger single-chapter regeneration |
| `POST` | `/api/tasks/:id/chapters/:ch/adopt` | Adopt a specific version as active |
| `POST` | `/api/tasks/:id/chapters/:ch/rollback` | Switch active to a previous version |

### 6.4 Admin

| Method | Path | Description |
|---|---|---|
| `GET/POST` | `/api/admin/users` | List / create users |
| `GET/POST/PUT` | `/api/admin/model-plans` | CRUD model plans |
| `POST` | `/api/admin/tasks/:id/restart` | Manual restart (terminal status only) |

### 6.5 WebSocket

| Path | Description |
|---|---|
| `/ws/tasks/:id` | Per-task progress — stage transitions, slice/chapter counts |

Client fallback: poll `GET /api/tasks/:id` every 5s on disconnect.

### 6.6 Upload Flow

1. Frontend sends multipart `POST /api/tasks` with TXT file + `model_plan_id`
2. Backend validates: size ≤ 5MB, encoding → UTF-8, word count 5k–1M
3. Saves file to `uploads/{task_id}.txt`, computes SHA-256 `file_hash`
4. Inserts `tasks` row with `status=UPLOADED`
5. Publishes `{task_id, stage: "B"}` to Redis Stream
6. Returns `task_id` to frontend

---

## 7. Worker Pipeline & Redis Streams

### 7.1 Stream Topology

Single Redis Stream `novel:pipeline` with consumer group `novel-workers`. Each message:

```json
{"task_id": "uuid", "stage": "B"}
```

### 7.2 Worker Lifecycle

```
consumer.py loop:
  1. XREADGROUP (block 5s)
  2. Decode message → route to stage handler
  3. Stage handler runs (with DB checkpointing throughout)
  4. On success: XACK + publish next stage message
  5. On terminal failure: XACK + set task terminal status
  6. On crash (no ACK): Redis auto-redelivers → another worker picks up → checkpoint resume
```

### 7.3 Stage Flow & Checkpoints

| Stage | Entry Status | Work | Checkpoint | Exit |
|---|---|---|---|---|
| B | `PROCESSING_B` | Slice text → generate node cards | Per-slice: skip existing `node_cards(task_id, slice_id)` | All slices covered → publish C |
| C | `PROCESSING_C` | Build `global_constants` + `task_analysis` | Idempotent: delete old, regenerate | Publish D |
| D | `PROCESSING_D` | Allocate 60 chapters → generate beat sheets | Idempotent: delete old, regenerate | Publish E |
| E | `PROCESSING_E` | Generate chapter versions in 2 groups (1–30, 31–60) | Per-group via `e_group_done` | Publish F |
| F | `PROCESSING_F` | Empty chapter backfill → terminal status | Idempotent | Set terminal status |

### 7.4 Token Accounting

Each LLM call logs to `token_logs` with `run_no` and `stage`. Before each call, worker sums current `run_no` tokens and checks against limits:
- Short novels: 500K tokens
- Standard novels: 2M tokens
- Exceeds → `OVERLIMIT`, preserve existing work

### 7.5 Concurrency Control

- **Global:** Token bucket per LLM provider (TPM/RPM), Redis + Lua scripts, unified FIFO queue
- **Per-task:** B-stage max 10 concurrent slice calls (asyncio semaphore)
- **Cross-task:** Naturally limited by worker count (2–4)

### 7.6 WebSocket Notifications

Workers publish progress events to Redis Pub/Sub channel `task:{task_id}:progress`. API server subscribes and forwards to connected WebSocket clients. Events: stage transitions, slice completion (B), chapter completion (E).

---

## 8. LLM Adapter Layer

### 8.1 Unified Interface

```python
class LLMAdapter(Protocol):
    async def generate(self, system: str, user: str, max_tokens: int) -> LLMResponse

@dataclass
class LLMResponse:
    content: str
    input_tokens: int
    output_tokens: int
    model_name: str
    request_id: str
```

Three implementations: `AnthropicAdapter`, `MoonshotAdapter`, `GeminiAdapter` — each wrapping the provider's official Python SDK.

### 8.2 Rate Limiting (Infrastructure)

Token bucket per provider stored in Redis. Before each call:
1. Check bucket capacity (TPM/RPM)
2. If insufficient, enqueue in FIFO wait queue
3. Acquire tokens → call LLM → return

Implemented with Redis Lua scripts for atomicity. Single-task calls never preempt the queue.

### 8.3 HTTP Retry (Infrastructure)

Wraps every LLM call. On 429/502/503:
- Exponential backoff: 1s → 2s → 4s → 8s → 16s → 32s (capped 60s)
- Max 6 retries
- Invisible to business logic (PRD P5)
- Exhausted → raise `LLMNetworkError`

### 8.4 Business Retry (Stage Layer)

Each stage implements its own retry strategy per PRD. Example for B-stage:

| Round | Strategy | Result |
|---|---|---|
| retry_1 | Add "strict JSON output" hint | 4-field normal if valid |
| retry_2 | Truncate to 3,000 tokens, request only `event_main` | Degraded card |
| retry_3 | Fallback model + full slice | Judge by actual fields |
| All fail | Generate degraded card, continue | Degraded card |

### 8.5 Model Plan Resolution

At task start, the frozen `model_plan_id` determines models per stage. Adapter layer reads `model_plans` once at stage entry and resolves primary + fallback.

---

## 9. Text Slicing Service

Pure backend rules, no LLM calls (PRD P6).

### 9.1 Standard Novels (> 50k chars)

- **With chapter markers:** Regex detect chapter headings (`第X章`, `Chapter X`, etc.), aggregate adjacent chapters targeting 8,000–12,000 chars per slice.
- **Without chapter markers:** Fixed-size slicing, search ±500 chars around cut point for paragraph break (`\n\n`, `\n`, `。`) to align.

### 9.2 Short Novels (≤ 50k chars)

| Total chars | Target slice size | Min slices |
|---|---|---|
| 5,000–8,000 | 250–400 | 20 |
| 8,001–20,000 | 400–800 | 20 |
| 20,001–50,000 | 800–1,500 | 20 |

Search window: ±200 chars. If slice count < 20, shrink target size and re-slice.

### 9.3 Slice ID

`{file_hash[:8]}-{start_byte}-{end_byte}` — deterministic, content-addressable. `slice_units` rows are immutable and reusable across tasks with the same `file_hash`.

### 9.4 Encoding

Attempt UTF-8 → fallback chardet detection → convert. Failure → reject at upload.

---

## 10. Validation Service

Pure rules, no LLM calls (PRD P6).

### 10.1 Word Count Check (E/F Stages)

Per PRD 4.2 thresholds by task tier (short/standard).

### 10.2 Name Check (E Stage)

Tokenize chapter text (jieba preferred, fallback 2–4 char sliding window) → match against `char_whitelist` → names not in whitelist and not in `name_blacklist` → flag `new_character`.

### 10.3 Consistency Check (D Stage)

String comparison: chapter N `input_state` vs chapter N-1 `output_state` for character name contradictions → set `consistency_flag = true`, no auto-fix.

### 10.4 Circuit Breaker (E Stage)

After each chapter: count total flagged for task. If `flagged >= 31` → `QUALITY_ERROR`.

---

## 11. D-Stage Allocation Algorithm

Pure rules. Key turning chapters fixed at 6/12/18/24/30/36/42/48/54/60.

**M ≥ 60:** Base = `M ÷ 60` (floor), remainder R distributed to 10 key chapters first (round-robin), then chapters 1→60.

**M < 60:** Each card gets at least 1 chapter. Supplement `60 - M` chapters by splitting eligible cards: prefer `normal` quality with `event_main ≥ 150` chars → sample evenly by `seq_order` → fall back to splitting degraded cards. No per-card split limit; low density handled by E-stage flagging.

---

## 12. Frontend

### 12.1 Pages

| Route | Description |
|---|---|
| `/login` | Email + password login |
| `/dashboard` | Task list — filter by status, sort, paginate |
| `/tasks/new` | Upload TXT + select model plan |
| `/tasks/[id]` | Task detail — status, progress, stage indicator, stats |
| `/tasks/[id]/chapters` | 60-chapter review — flags highlighted |
| `/tasks/[id]/chapters/[ch]` | Chapter detail — versions, regenerate/adopt/rollback |
| `/admin/users` | User management |
| `/admin/model-plans` | Model plan CRUD |

### 12.2 Real-Time Updates

- Task detail page: WebSocket `/ws/tasks/:id` on mount
- Fallback: poll `GET /api/tasks/:id` every 5s on disconnect
- Dashboard: periodic poll (no WebSocket for list view)

### 12.3 Key Behaviors

- Upload: drag-and-drop or file picker, client-side validation (extension, size ≤ 5MB), model plan dropdown
- Chapter review: side-by-side diff for version comparison, flag reasons as badges
- Download button: visible only for `DONE` / `DONE_DEGRADED`
- Restart button (admin): visible only for `FAILED` / `OVERLIMIT` / `QUALITY_ERROR`
- Task stats: elapsed time, word count comparison, chapter count, token consumption per stage, degraded/flagged counts

### 12.4 Styling

Tailwind CSS. Clean, functional admin-tool aesthetic.

---

## 13. Security

| Red Line | Implementation |
|---|---|
| S-01: No cross-book contamination | Each LLM call is stateless — no conversation history, no shared prompt, no cross-task caching. Worker isolates by `task_id`. |
| S-02: Minimize fabrication | Short novel system prompt constrains to actual content. Node card source IDs anchor chapters to real text. |
| S-03: No gaps | B-stage completion gate: count `node_cards` vs `slice_units`. Mismatch → block downstream stages. |
| S-04: Worker never waits | All exception paths degrade-and-continue or write terminal status. No user-blocking I/O. |
| S-05: Never trust model format | All JSON parsing has fallback: failure → raw text into `event_main`, mark degraded. |
| S-06: F-stage no LLM | F-stage code has no LLM adapter import. DB reads + string assembly only. |

---

## 14. Error Handling

- **Worker crash:** Unacked Redis Stream message auto-redelivered → another worker picks up → checkpoint resume skips completed work.
- **DB connection lost:** Worker retries with backoff. Unrecoverable → clean exit, Docker restarts.
- **LLM provider down:** HTTP retry (6 attempts, exponential backoff) → business retry with fallback model → degrade or terminal status per stage rules.

---

## 15. Deployment

### 15.1 Docker Compose

```yaml
services:
  postgres:    # postgres:16, volume for data persistence
  redis:       # redis:7, AOF persistence
  api:         # backend/, uvicorn, port 8000
  worker:      # backend/, python -m app.worker.consumer, scale=2
  frontend:    # frontend/, next start, port 3000
  nginx:       # reverse proxy, ports 80/443
               # / → frontend:3000
               # /api → api:8000
               # /ws → api:8000 (WebSocket upgrade)
```

### 15.2 Environment

`.env` file (not committed): DB credentials, Redis URL, LLM API keys (3 providers), JWT secret, upload path.

### 15.3 Startup Checklist

1. All containers healthy
2. DB migrations applied (Alembic)
3. At least one active model plan exists
4. Redis Stream + consumer group created
5. Worker ≥ 2 instances running
6. WebSocket connection test passes
