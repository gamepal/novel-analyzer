# Novel Analyzer System Design

Long Novel Structure Editing & Outline Planning System (长篇小说结构编辑与大纲策划系统)

## Overview

A web application that processes long-form novels (up to ~1M characters each) through an AI pipeline, producing structured 60-chapter outline summaries. Designed for a small team with invite-only access, targeting >=50 novels/day throughput.

## Tech Stack

- **Frontend:** Next.js (hosted on Vercel), Tailwind CSS
- **Backend:** Supabase (DB, Auth, Storage, Edge Functions, Realtime)
- **LLM Providers:** Moonshot (Kimi), Anthropic (Claude), Google (Gemini) — flexible, swappable

## Architecture

```
User Browser (Next.js on Vercel)
    |
    +-- Upload TXT files ----------> Supabase Storage (novels bucket)
    +-- Create job -----------------> Supabase DB (jobs table)
    +-- View progress <------------- Supabase Realtime (subscribe to novel updates)
    +-- Download results <---------- Supabase Storage (results bucket)

Supabase Backend:
    DB Insert (new job)
        -> Dispatcher Edge Function (concurrency control)
        -> Stage A Edge Function (scan & plan)
        -> Stage B Edge Function (batch read & summarize, self-looping)
        -> Stage C Edge Function (build skeleton)
        -> Stage D Edge Function (plan 60 chapters)
        -> Stage E Edge Function (generate summaries, self-looping)
        -> Stage F Edge Function (format & save TXT)
        -> Dispatcher (pick next pending novel)
```

## Database Schema

### jobs

| Column | Type | Description |
|---|---|---|
| id | uuid (PK) | Job ID |
| user_id | uuid (FK -> auth.users) | Who created the job |
| status | enum | pending, processing, completed, failed, paused |
| model_provider | enum | kimi, claude, gemini |
| concurrency_limit | int | Max novels to process in parallel (default 1) |
| total_novels | int | Number of novels in this batch |
| completed_novels | int | Progress counter |
| created_at | timestamptz | |
| updated_at | timestamptz | |

### novels

| Column | Type | Description |
|---|---|---|
| id | uuid (PK) | Novel ID |
| job_id | uuid (FK -> jobs) | Parent job |
| filename | text | Original filename |
| storage_path | text | Path in novels bucket |
| result_path | text | Path in results bucket (null until done) |
| status | enum | pending, stage_a, stage_b, stage_c, stage_d, stage_e, stage_f, completed, failed |
| current_stage | text | Human-readable progress label |
| stage_data | jsonb | Intermediate results from each stage (checkpoints for resume) |
| char_count | int | Total characters detected in Stage A |
| chapter_count | int | Original chapters detected in Stage A |
| error_message | text | Last error if failed |
| retry_count | int | Number of retries attempted |
| created_at | timestamptz | |
| updated_at | timestamptz | |

### prompt_templates

| Column | Type | Description |
|---|---|---|
| id | uuid (PK) | |
| provider | enum | kimi, claude, gemini |
| version | text | e.g., "V1.0" |
| content | text | Full prompt text |
| is_active | boolean | Which version to use per provider |
| created_at | timestamptz | |

## Edge Function Pipeline

### Chain Flow

Each stage is a separate Edge Function invocation. Chaining is done via `pg_net` (Supabase HTTP extension) — each function, upon completion, triggers the next by calling its HTTP endpoint.

1. **novel-stage-a** (Scan & Plan): Reads novel from Storage, counts characters, detects chapters, determines batch plan based on provider context window. Writes `stage_data.scan_result`.
2. **novel-stage-b** (Batch Read & Summarize): Processes the novel in batches. Self-loops — each invocation handles 3-5 batches, writes partial summaries to `stage_data.batch_summaries[]`, re-invokes itself with `batch_offset` until done. Then triggers Stage C.
3. **novel-stage-c** (Build Skeleton): Generates style analysis, story framework, character network, world-building summary, plot lines. Writes to `stage_data.skeleton`.
4. **novel-stage-d** (Plan 60 Chapters): Creates chapter mapping table with source ranges, core events, and key turning point markers. Writes to `stage_data.chapter_plan`.
5. **novel-stage-e** (Generate Chapter Summaries): Generates 60 chapter summaries. Self-loops — each invocation generates ~10 chapters, appends to `stage_data.chapters[]`, re-invokes with `chapter_offset`. Then triggers Stage F.
6. **novel-stage-f** (Format & Save): Assembles final TXT file matching the output format spec, uploads to results bucket, marks novel as completed, notifies dispatcher.

### Dispatcher Function

Manages concurrency per job:
- Triggered via a database webhook (Supabase Database Webhooks) on INSERT to `jobs` table and on UPDATE to `novels` table when status changes to `completed` or `failed`
- Counts active novels (status between stage_a and stage_f)
- If under concurrency_limit, picks the next pending novel and triggers Stage A
- Updates `jobs.completed_novels` counter
- When all novels are done, marks job as completed

### Sub-chunking (Stages B and E)

These stages may exceed the ~150s Edge Function limit:
- Each invocation processes a subset of work (batches or chapters)
- Writes partial results to `stage_data`
- Re-invokes itself with an offset parameter
- On final chunk, triggers the next stage instead

## LLM Provider Abstraction

### Adapter Interface

Each provider adapter implements:
- `sendMessage(systemPrompt, userContent, options)` -> generated text
- `estimateTokens(text)` -> rough token count for chunking
- `maxContextWindow` -> provider-specific limit

### Context Window Awareness

Batch sizes in Stage A are calculated based on the selected provider:
- Gemini (1M+ tokens): Fewest sub-chunks, can process large sections at once
- Claude (200K tokens): Medium batching
- Kimi (128K tokens): Most sub-chunks needed

### Prompt Auto-matching

Each stage fetches the active prompt template from `prompt_templates` for the selected provider. The full prompt is stored as one document per provider, but each Edge Function extracts only the section relevant to its stage (e.g., Stage C extracts the "Build Skeleton" instructions). Stage-to-section mapping is hardcoded in each Edge Function — the prompt template itself is not split into separate rows per stage.

### API Keys

Stored as Supabase Edge Function secrets:
- `MOONSHOT_API_KEY`
- `ANTHROPIC_API_KEY`
- `GOOGLE_AI_API_KEY`

## Frontend

### Pages

**`/login`** — Email/password sign-in via Supabase Auth.

**`/dashboard`** — Job list with status, progress bars, quick actions.

**`/jobs/new`** — Create job: select provider, set concurrency (1-5), upload TXT files (drag & drop, multi-file), submit.

**`/jobs/[id]`** — Job detail: novel list with per-novel real-time status, download buttons, retry on failed.

### Real-time Progress

Browser subscribes to Supabase Realtime on the `novels` table filtered by `job_id`. Status labels:

| Status | Display |
|---|---|
| pending | Waiting... |
| stage_a | Scanning novel |
| stage_b | Reading & summarizing |
| stage_c | Building story skeleton |
| stage_d | Planning 60 chapters |
| stage_e | Writing chapter summaries |
| stage_f | Formatting output |
| completed | Ready to download |
| failed | Failed (with error) |

## File Handling

### Storage Buckets

**novels** (input):
- Path: `{user_id}/{job_id}/{novel_id}.txt`
- Max file size: 5MB

**results** (output):
- Path: `{user_id}/{job_id}/{novel_id}_outline_60chapters.txt`

### Upload Flow

1. Frontend gets signed upload URL via Next.js API route
2. Browser uploads directly to Supabase Storage
3. Frontend creates `novels` row with `storage_path`
4. After all uploads, creates `jobs` row -> triggers dispatcher

### Download Flow

- Single: signed download URL from Storage
- Bulk: Next.js API route zips all results, streams to browser

### Validation

- Frontend: .txt extension, <5MB, valid UTF-8
- Stage A: character count, encoding check, marks invalid files as failed

## Error Handling

### LLM API Failures

- 3 retries with exponential backoff (1s, 4s, 16s)
- On persistent failure: mark novel as failed with error message
- User retries from dashboard -> resumes from last completed stage

### Stuck Job Detection

- `pg_cron` job every 5 minutes
- Finds novels in a processing stage with no update for >10 minutes
- Marks as failed with "timeout" error

### Malformed Input

- Caught in Stage A, marked failed with descriptive error

## Security

### Authentication

- Supabase Auth, email/password, invite-only
- Admin creates accounts via Supabase dashboard
- Session via `@supabase/ssr` with HTTP-only cookies

### Row Level Security

- All tables have RLS enabled
- Users can only access their own jobs, novels, files
- Edge Functions use `service_role` key (server-side, bypasses RLS)

### Storage

- Both buckets are private
- Access via signed URLs (1-hour expiry)

## Constraints

- Max 100 novels per job
- Max file size: 5MB per file
- Max concurrent jobs per user: 3
- Concurrency limit per job: 1-5
- Target throughput: >=50 novels/day
