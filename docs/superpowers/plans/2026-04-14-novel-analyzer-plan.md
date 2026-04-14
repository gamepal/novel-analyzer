# Novel Analyzer Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a web application that processes long-form TXT novels through a 6-stage AI pipeline, producing 60-chapter outline summaries with real-time progress tracking.

**Architecture:** Next.js on Vercel serves the frontend. Supabase provides DB, Auth, Storage, Edge Functions, and Realtime. Six Edge Functions (one per pipeline stage) chain together via `pg_net`. A dispatcher function manages concurrency. Three LLM providers (Kimi, Claude, Gemini) are supported via an adapter pattern.

**Tech Stack:** Next.js 16, React 19, Tailwind CSS 4, TypeScript, Supabase (Auth, DB, Storage, Edge Functions, Realtime), Deno (Edge Functions runtime)

**Spec:** `docs/superpowers/specs/2026-04-14-novel-analyzer-design.md`

**Important:** Read `node_modules/next/dist/docs/` for Next.js 16 API conventions before writing any Next.js code. This version may differ from training data.

---

## File Structure

```
novel-analyzer/
├── app/
│   ├── layout.tsx              (modify - metadata, no providers needed)
│   ├── page.tsx                (modify - redirect to /dashboard)
│   ├── globals.css             (keep)
│   ├── login/
│   │   └── page.tsx            (create - email/password login form)
│   ├── dashboard/
│   │   └── page.tsx            (create - job list with progress)
│   ├── jobs/
│   │   ├── new/
│   │   │   └── page.tsx        (create - upload form, provider picker)
│   │   └── [id]/
│   │       └── page.tsx        (create - realtime job detail)
│   └── api/
│       ├── auth/
│       │   └── signout/
│       │       └── route.ts    (create - sign out handler)
│       └── upload-url/
│           └── route.ts        (create - generate signed upload URLs)
├── lib/
│   ├── supabase/
│   │   ├── client.ts           (create - browser Supabase client)
│   │   └── server.ts           (create - server Supabase client)
│   ├── types.ts                (create - DB row types, enums)
│   └── constants.ts            (create - stage labels, limits)
├── middleware.ts               (create - auth redirect middleware)
├── supabase/
│   ├── config.toml             (create - Supabase CLI project config)
│   ├── migrations/
│   │   └── 20260414000000_initial_schema.sql  (create - full DB schema)
│   ├── seed.sql                (create - seed prompt templates)
│   └── functions/
│       ├── _shared/
│       │   ├── supabase-admin.ts   (create - service_role client)
│       │   ├── llm-adapter.ts      (create - provider interface + factory)
│       │   ├── llm-kimi.ts         (create - Moonshot adapter)
│       │   ├── llm-claude.ts       (create - Anthropic adapter)
│       │   ├── llm-gemini.ts       (create - Google AI adapter)
│       │   └── chain.ts            (create - invoke next stage helper)
│       ├── dispatcher/
│       │   └── index.ts            (create - concurrency manager)
│       ├── novel-stage-a/
│       │   └── index.ts            (create - scan & plan)
│       ├── novel-stage-b/
│       │   └── index.ts            (create - batch read & summarize)
│       ├── novel-stage-c/
│       │   └── index.ts            (create - build skeleton)
│       ├── novel-stage-d/
│       │   └── index.ts            (create - plan 60 chapters)
│       ├── novel-stage-e/
│       │   └── index.ts            (create - generate chapter summaries)
│       └── novel-stage-f/
│           └── index.ts            (create - format & save TXT)
```

---

### Task 1: Install Dependencies & Project Setup

**Files:**
- Modify: `package.json`
- Create: `supabase/config.toml`

- [ ] **Step 1: Install Supabase packages**

```bash
npm install @supabase/supabase-js @supabase/ssr
```

- [ ] **Step 2: Install Supabase CLI globally**

```bash
npm install -g supabase
```

- [ ] **Step 3: Initialize Supabase project structure**

```bash
supabase init
```

This creates `supabase/config.toml`. If it already exists, skip.

- [ ] **Step 4: Verify package.json has the new deps**

```bash
cat package.json | grep supabase
```

Expected: `@supabase/supabase-js` and `@supabase/ssr` in dependencies.

- [ ] **Step 5: Commit**

```bash
git add package.json package-lock.json supabase/config.toml
git commit -m "feat: add Supabase dependencies and CLI config"
```

---

### Task 2: Database Schema Migration

**Files:**
- Create: `supabase/migrations/20260414000000_initial_schema.sql`

- [ ] **Step 1: Create the migration file with full schema**

```sql
-- Enable required extensions
create extension if not exists "pg_net" with schema "extensions";

-- Custom types
create type job_status as enum ('pending', 'processing', 'completed', 'failed', 'paused');
create type novel_status as enum (
  'pending', 'stage_a', 'stage_b', 'stage_c', 'stage_d', 'stage_e', 'stage_f',
  'completed', 'failed'
);
create type model_provider as enum ('kimi', 'claude', 'gemini');

-- Jobs table
create table public.jobs (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users(id) on delete cascade,
  status job_status not null default 'pending',
  model_provider model_provider not null,
  concurrency_limit int not null default 1 check (concurrency_limit between 1 and 5),
  total_novels int not null default 0,
  completed_novels int not null default 0,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

-- Novels table
create table public.novels (
  id uuid primary key default gen_random_uuid(),
  job_id uuid not null references public.jobs(id) on delete cascade,
  filename text not null,
  storage_path text not null,
  result_path text,
  status novel_status not null default 'pending',
  current_stage text not null default 'Waiting...',
  stage_data jsonb not null default '{}'::jsonb,
  char_count int,
  chapter_count int,
  error_message text,
  retry_count int not null default 0,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

-- Prompt templates table
create table public.prompt_templates (
  id uuid primary key default gen_random_uuid(),
  provider model_provider not null,
  version text not null,
  content text not null,
  is_active boolean not null default true,
  created_at timestamptz not null default now()
);

-- Indexes
create index idx_jobs_user_id on public.jobs(user_id);
create index idx_jobs_status on public.jobs(status);
create index idx_novels_job_id on public.novels(job_id);
create index idx_novels_status on public.novels(status);
create index idx_prompt_templates_provider_active on public.prompt_templates(provider, is_active);

-- Updated_at trigger function
create or replace function public.update_updated_at()
returns trigger as $$
begin
  new.updated_at = now();
  return new;
end;
$$ language plpgsql;

create trigger jobs_updated_at
  before update on public.jobs
  for each row execute function public.update_updated_at();

create trigger novels_updated_at
  before update on public.novels
  for each row execute function public.update_updated_at();

-- RLS policies
alter table public.jobs enable row level security;
alter table public.novels enable row level security;
alter table public.prompt_templates enable row level security;

-- Jobs: users see only their own
create policy "Users can view their own jobs"
  on public.jobs for select
  using (auth.uid() = user_id);

create policy "Users can insert their own jobs"
  on public.jobs for insert
  with check (auth.uid() = user_id);

create policy "Users can update their own jobs"
  on public.jobs for update
  using (auth.uid() = user_id);

-- Novels: users see novels belonging to their jobs
create policy "Users can view novels in their jobs"
  on public.novels for select
  using (
    exists (
      select 1 from public.jobs
      where jobs.id = novels.job_id and jobs.user_id = auth.uid()
    )
  );

create policy "Users can insert novels in their jobs"
  on public.novels for insert
  with check (
    exists (
      select 1 from public.jobs
      where jobs.id = novels.job_id and jobs.user_id = auth.uid()
    )
  );

-- Prompt templates: all authenticated users can read
create policy "Authenticated users can read prompt templates"
  on public.prompt_templates for select
  using (auth.role() = 'authenticated');

-- Enable realtime for novels table (for progress updates)
alter publication supabase_realtime add table public.novels;

-- Stuck job detection: pg_cron job every 5 minutes
-- Marks novels stuck in a processing stage for >10 minutes as failed
-- NOTE: This requires pg_cron to be enabled in Supabase dashboard
select cron.schedule(
  'detect-stuck-novels',
  '*/5 * * * *',
  $$
  update public.novels
  set status = 'failed',
      current_stage = 'Failed (timeout)',
      error_message = 'Processing timed out after 10 minutes with no progress'
  where status in ('stage_a', 'stage_b', 'stage_c', 'stage_d', 'stage_e', 'stage_f')
    and updated_at < now() - interval '10 minutes';
  $$
);
```

- [ ] **Step 2: Apply the migration to your Supabase project**

```bash
supabase db push
```

Or if using the dashboard, paste the SQL into the SQL editor.

- [ ] **Step 3: Verify tables exist**

Go to Supabase dashboard > Table Editor. Confirm `jobs`, `novels`, `prompt_templates` tables exist with correct columns.

- [ ] **Step 4: Create storage buckets via SQL or dashboard**

In Supabase SQL editor:

```sql
insert into storage.buckets (id, name, public) values ('novels', 'novels', false);
insert into storage.buckets (id, name, public) values ('results', 'results', false);

-- Storage RLS: users can upload/read in their own user_id folder
create policy "Users can upload novels"
  on storage.objects for insert
  with check (
    bucket_id = 'novels'
    and (storage.foldername(name))[1] = auth.uid()::text
  );

create policy "Users can read their novels"
  on storage.objects for select
  using (
    bucket_id = 'novels'
    and (storage.foldername(name))[1] = auth.uid()::text
  );

create policy "Users can read their results"
  on storage.objects for select
  using (
    bucket_id = 'results'
    and (storage.foldername(name))[1] = auth.uid()::text
  );
```

- [ ] **Step 5: Commit**

```bash
git add supabase/migrations/
git commit -m "feat: add database schema, RLS policies, storage buckets, and pg_cron"
```

---

### Task 3: Shared Types & Constants

**Files:**
- Create: `lib/types.ts`
- Create: `lib/constants.ts`

- [ ] **Step 1: Create shared TypeScript types**

Create `lib/types.ts`:

```typescript
export type JobStatus = 'pending' | 'processing' | 'completed' | 'failed' | 'paused';

export type NovelStatus =
  | 'pending' | 'stage_a' | 'stage_b' | 'stage_c' | 'stage_d'
  | 'stage_e' | 'stage_f' | 'completed' | 'failed';

export type ModelProvider = 'kimi' | 'claude' | 'gemini';

export interface Job {
  id: string;
  user_id: string;
  status: JobStatus;
  model_provider: ModelProvider;
  concurrency_limit: number;
  total_novels: number;
  completed_novels: number;
  created_at: string;
  updated_at: string;
}

export interface Novel {
  id: string;
  job_id: string;
  filename: string;
  storage_path: string;
  result_path: string | null;
  status: NovelStatus;
  current_stage: string;
  stage_data: Record<string, unknown>;
  char_count: number | null;
  chapter_count: number | null;
  error_message: string | null;
  retry_count: number;
  created_at: string;
  updated_at: string;
}

export interface PromptTemplate {
  id: string;
  provider: ModelProvider;
  version: string;
  content: string;
  is_active: boolean;
  created_at: string;
}
```

- [ ] **Step 2: Create constants**

Create `lib/constants.ts`:

```typescript
import type { NovelStatus } from './types';

export const STAGE_LABELS: Record<NovelStatus, string> = {
  pending: 'Waiting...',
  stage_a: 'Scanning novel',
  stage_b: 'Reading & summarizing',
  stage_c: 'Building story skeleton',
  stage_d: 'Planning 60 chapters',
  stage_e: 'Writing chapter summaries',
  stage_f: 'Formatting output',
  completed: 'Ready to download',
  failed: 'Failed',
};

export const MAX_FILE_SIZE = 5 * 1024 * 1024; // 5MB
export const MAX_NOVELS_PER_JOB = 100;
export const MAX_CONCURRENT_JOBS_PER_USER = 3;
export const MIN_CONCURRENCY = 1;
export const MAX_CONCURRENCY = 5;
```

- [ ] **Step 3: Commit**

```bash
git add lib/
git commit -m "feat: add shared TypeScript types and constants"
```

---

### Task 4: Supabase Client Setup

**Files:**
- Create: `lib/supabase/client.ts`
- Create: `lib/supabase/server.ts`
- Create: `middleware.ts`

**Important:** Read `node_modules/next/dist/docs/01-app/02-guides/authentication.md` for current Next.js auth patterns before implementing.

- [ ] **Step 1: Create browser Supabase client**

Create `lib/supabase/client.ts`:

```typescript
import { createBrowserClient } from '@supabase/ssr';

export function createClient() {
  return createBrowserClient(
    process.env.NEXT_PUBLIC_SUPABASE_URL!,
    process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY!
  );
}
```

- [ ] **Step 2: Create server Supabase client**

Create `lib/supabase/server.ts`:

```typescript
import { createServerClient } from '@supabase/ssr';
import { cookies } from 'next/headers';

export async function createClient() {
  const cookieStore = await cookies();

  return createServerClient(
    process.env.NEXT_PUBLIC_SUPABASE_URL!,
    process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY!,
    {
      cookies: {
        getAll() {
          return cookieStore.getAll();
        },
        setAll(cookiesToSet) {
          try {
            cookiesToSet.forEach(({ name, value, options }) =>
              cookieStore.set(name, value, options)
            );
          } catch {
            // Called from Server Component — ignore
          }
        },
      },
    }
  );
}
```

- [ ] **Step 3: Create auth middleware**

Create `middleware.ts` in project root:

```typescript
import { createServerClient } from '@supabase/ssr';
import { NextResponse, type NextRequest } from 'next/server';

export async function middleware(request: NextRequest) {
  let supabaseResponse = NextResponse.next({ request });

  const supabase = createServerClient(
    process.env.NEXT_PUBLIC_SUPABASE_URL!,
    process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY!,
    {
      cookies: {
        getAll() {
          return request.cookies.getAll();
        },
        setAll(cookiesToSet) {
          cookiesToSet.forEach(({ name, value, options }) =>
            request.cookies.set(name, value)
          );
          supabaseResponse = NextResponse.next({ request });
          cookiesToSet.forEach(({ name, value, options }) =>
            supabaseResponse.cookies.set(name, value, options)
          );
        },
      },
    }
  );

  const { data: { user } } = await supabase.auth.getUser();

  // Redirect unauthenticated users to login (except /login itself)
  if (!user && !request.nextUrl.pathname.startsWith('/login')) {
    const url = request.nextUrl.clone();
    url.pathname = '/login';
    return NextResponse.redirect(url);
  }

  // Redirect authenticated users away from login to dashboard
  if (user && request.nextUrl.pathname.startsWith('/login')) {
    const url = request.nextUrl.clone();
    url.pathname = '/dashboard';
    return NextResponse.redirect(url);
  }

  return supabaseResponse;
}

export const config = {
  matcher: [
    '/((?!_next/static|_next/image|favicon.ico|.*\\.(?:svg|png|jpg|jpeg|gif|webp)$).*)',
  ],
};
```

- [ ] **Step 4: Commit**

```bash
git add lib/supabase/ middleware.ts
git commit -m "feat: add Supabase client setup and auth middleware"
```

---

### Task 5: Login Page

**Files:**
- Create: `app/login/page.tsx`
- Modify: `app/page.tsx`
- Modify: `app/layout.tsx`

- [ ] **Step 1: Create login page**

Create `app/login/page.tsx`:

```tsx
'use client';

import { useState } from 'react';
import { createClient } from '@/lib/supabase/client';
import { useRouter } from 'next/navigation';

export default function LoginPage() {
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);
  const router = useRouter();
  const supabase = createClient();

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setLoading(true);
    setError('');

    const { error } = await supabase.auth.signInWithPassword({ email, password });

    if (error) {
      setError(error.message);
      setLoading(false);
      return;
    }

    router.push('/dashboard');
    router.refresh();
  }

  return (
    <div className="flex min-h-full items-center justify-center px-4">
      <div className="w-full max-w-sm space-y-6">
        <h1 className="text-2xl font-semibold text-center">Novel Analyzer</h1>
        <p className="text-sm text-zinc-500 text-center">Sign in to your account</p>

        <form onSubmit={handleSubmit} className="space-y-4">
          {error && (
            <div className="rounded-md bg-red-50 p-3 text-sm text-red-700 dark:bg-red-900/20 dark:text-red-400">
              {error}
            </div>
          )}

          <div>
            <label htmlFor="email" className="block text-sm font-medium mb-1">Email</label>
            <input
              id="email"
              type="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              required
              className="w-full rounded-md border border-zinc-300 px-3 py-2 text-sm dark:border-zinc-700 dark:bg-zinc-900"
            />
          </div>

          <div>
            <label htmlFor="password" className="block text-sm font-medium mb-1">Password</label>
            <input
              id="password"
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
              className="w-full rounded-md border border-zinc-300 px-3 py-2 text-sm dark:border-zinc-700 dark:bg-zinc-900"
            />
          </div>

          <button
            type="submit"
            disabled={loading}
            className="w-full rounded-md bg-zinc-900 px-4 py-2 text-sm font-medium text-white hover:bg-zinc-800 disabled:opacity-50 dark:bg-zinc-100 dark:text-zinc-900 dark:hover:bg-zinc-200"
          >
            {loading ? 'Signing in...' : 'Sign in'}
          </button>
        </form>
      </div>
    </div>
  );
}
```

- [ ] **Step 2: Update root page to redirect to dashboard**

Replace `app/page.tsx`:

```tsx
import { redirect } from 'next/navigation';

export default function Home() {
  redirect('/dashboard');
}
```

- [ ] **Step 3: Update layout metadata**

In `app/layout.tsx`, update the metadata:

```tsx
export const metadata: Metadata = {
  title: "Novel Analyzer",
  description: "Long novel structure editing and outline planning system",
};
```

- [ ] **Step 4: Run dev server and test login page**

```bash
npm run dev
```

Visit `http://localhost:3000` — should redirect to `/login`. Verify the form renders.

- [ ] **Step 5: Commit**

```bash
git add app/login/ app/page.tsx app/layout.tsx
git commit -m "feat: add login page and root redirect"
```

---

### Task 6: Dashboard Page

**Files:**
- Create: `app/dashboard/page.tsx`

- [ ] **Step 1: Create dashboard page**

Create `app/dashboard/page.tsx`:

```tsx
import { createClient } from '@/lib/supabase/server';
import { redirect } from 'next/navigation';
import Link from 'next/link';
import type { Job } from '@/lib/types';
import { STAGE_LABELS } from '@/lib/constants';

export default async function DashboardPage() {
  const supabase = await createClient();
  const { data: { user } } = await supabase.auth.getUser();
  if (!user) redirect('/login');

  const { data: jobs } = await supabase
    .from('jobs')
    .select('*')
    .order('created_at', { ascending: false }) as { data: Job[] | null };

  return (
    <div className="mx-auto max-w-4xl px-4 py-8">
      <div className="flex items-center justify-between mb-6">
        <h1 className="text-2xl font-semibold">Dashboard</h1>
        <div className="flex items-center gap-3">
          <Link
            href="/jobs/new"
            className="rounded-md bg-zinc-900 px-4 py-2 text-sm font-medium text-white hover:bg-zinc-800 dark:bg-zinc-100 dark:text-zinc-900 dark:hover:bg-zinc-200"
          >
            New Job
          </Link>
          <form action="/api/auth/signout" method="post">
            <button
              type="submit"
              className="rounded-md border border-zinc-300 px-4 py-2 text-sm hover:bg-zinc-100 dark:border-zinc-700 dark:hover:bg-zinc-800"
            >
              Sign out
            </button>
          </form>
        </div>
      </div>

      {!jobs || jobs.length === 0 ? (
        <p className="text-zinc-500 text-center py-12">
          No jobs yet. Create your first job to get started.
        </p>
      ) : (
        <div className="space-y-3">
          {jobs.map((job) => (
            <Link
              key={job.id}
              href={`/jobs/${job.id}`}
              className="block rounded-lg border border-zinc-200 p-4 hover:border-zinc-400 dark:border-zinc-800 dark:hover:border-zinc-600"
            >
              <div className="flex items-center justify-between mb-2">
                <span className="text-sm font-medium">
                  {job.model_provider.toUpperCase()} &middot; {job.total_novels} novel{job.total_novels !== 1 ? 's' : ''}
                </span>
                <span className={`text-xs font-medium px-2 py-1 rounded-full ${
                  job.status === 'completed' ? 'bg-green-100 text-green-700 dark:bg-green-900/20 dark:text-green-400' :
                  job.status === 'failed' ? 'bg-red-100 text-red-700 dark:bg-red-900/20 dark:text-red-400' :
                  job.status === 'processing' ? 'bg-blue-100 text-blue-700 dark:bg-blue-900/20 dark:text-blue-400' :
                  'bg-zinc-100 text-zinc-600 dark:bg-zinc-800 dark:text-zinc-400'
                }`}>
                  {job.status}
                </span>
              </div>
              <div className="w-full bg-zinc-200 rounded-full h-2 dark:bg-zinc-700">
                <div
                  className="bg-zinc-900 h-2 rounded-full dark:bg-zinc-100"
                  style={{ width: `${job.total_novels > 0 ? (job.completed_novels / job.total_novels) * 100 : 0}%` }}
                />
              </div>
              <p className="text-xs text-zinc-500 mt-2">
                {job.completed_novels}/{job.total_novels} completed &middot;
                {new Date(job.created_at).toLocaleString()}
              </p>
            </Link>
          ))}
        </div>
      )}
    </div>
  );
}
```

- [ ] **Step 2: Add sign-out API route**

Create `app/api/auth/signout/route.ts`:

```typescript
import { createClient } from '@/lib/supabase/server';
import { redirect } from 'next/navigation';

export async function POST() {
  const supabase = await createClient();
  await supabase.auth.signOut();
  redirect('/login');
}
```

- [ ] **Step 3: Verify in browser**

Visit `/dashboard`. Should show empty state with "New Job" button.

- [ ] **Step 4: Commit**

```bash
git add app/dashboard/ app/api/auth/
git commit -m "feat: add dashboard page with job list and sign-out"
```

---

### Task 7: New Job Page (Upload Form)

**Files:**
- Create: `app/jobs/new/page.tsx`
- Create: `app/api/upload-url/route.ts`

- [ ] **Step 1: Create upload URL API route**

Create `app/api/upload-url/route.ts`:

```typescript
import { createClient } from '@/lib/supabase/server';
import { NextRequest, NextResponse } from 'next/server';

export async function POST(request: NextRequest) {
  const supabase = await createClient();
  const { data: { user } } = await supabase.auth.getUser();
  if (!user) {
    return NextResponse.json({ error: 'Unauthorized' }, { status: 401 });
  }

  const { jobId, novelId, filename } = await request.json();
  const path = `${user.id}/${jobId}/${novelId}.txt`;

  const { data, error } = await supabase.storage
    .from('novels')
    .createSignedUploadUrl(path);

  if (error) {
    return NextResponse.json({ error: error.message }, { status: 500 });
  }

  return NextResponse.json({ signedUrl: data.signedUrl, path });
}
```

- [ ] **Step 2: Create new job page**

Create `app/jobs/new/page.tsx`:

```tsx
'use client';

import { useState, useRef } from 'react';
import { createClient } from '@/lib/supabase/client';
import { useRouter } from 'next/navigation';
import type { ModelProvider } from '@/lib/types';
import { MAX_FILE_SIZE, MAX_NOVELS_PER_JOB } from '@/lib/constants';

export default function NewJobPage() {
  const [files, setFiles] = useState<File[]>([]);
  const [provider, setProvider] = useState<ModelProvider>('gemini');
  const [concurrency, setConcurrency] = useState(1);
  const [uploading, setUploading] = useState(false);
  const [progress, setProgress] = useState('');
  const [error, setError] = useState('');
  const fileInputRef = useRef<HTMLInputElement>(null);
  const router = useRouter();
  const supabase = createClient();

  function handleFileChange(e: React.ChangeEvent<HTMLInputElement>) {
    const selected = Array.from(e.target.files || []);
    const invalid = selected.filter(f => !f.name.endsWith('.txt') || f.size > MAX_FILE_SIZE);
    if (invalid.length > 0) {
      setError(`Invalid files: ${invalid.map(f => f.name).join(', ')}. Must be .txt and under 5MB.`);
      return;
    }
    if (selected.length > MAX_NOVELS_PER_JOB) {
      setError(`Maximum ${MAX_NOVELS_PER_JOB} novels per job.`);
      return;
    }
    setError('');
    setFiles(selected);
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (files.length === 0) return;

    setUploading(true);
    setError('');

    try {
      const { data: { user } } = await supabase.auth.getUser();
      if (!user) throw new Error('Not authenticated');

      // Create job first
      const jobId = crypto.randomUUID();
      const { error: jobError } = await supabase.from('jobs').insert({
        id: jobId,
        user_id: user.id,
        model_provider: provider,
        concurrency_limit: concurrency,
        total_novels: files.length,
      });
      if (jobError) throw new Error(jobError.message);

      // Upload each file and create novel records
      for (let i = 0; i < files.length; i++) {
        const file = files[i];
        const novelId = crypto.randomUUID();
        setProgress(`Uploading ${i + 1}/${files.length}: ${file.name}`);

        // Get signed URL
        const urlRes = await fetch('/api/upload-url', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ jobId, novelId, filename: file.name }),
        });
        const { signedUrl, path } = await urlRes.json();
        if (!signedUrl) throw new Error('Failed to get upload URL');

        // Upload file
        const { error: uploadError } = await supabase.storage
          .from('novels')
          .uploadToSignedUrl(path, signedUrl.split('token=')[1], file);
        if (uploadError) throw new Error(`Upload failed: ${uploadError.message}`);

        // Create novel record
        const { error: novelError } = await supabase.from('novels').insert({
          id: novelId,
          job_id: jobId,
          filename: file.name,
          storage_path: path,
        });
        if (novelError) throw new Error(novelError.message);
      }

      // Update job status to trigger dispatcher
      await supabase.from('jobs').update({ status: 'processing' }).eq('id', jobId);

      router.push(`/jobs/${jobId}`);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Upload failed');
      setUploading(false);
    }
  }

  return (
    <div className="mx-auto max-w-xl px-4 py-8">
      <h1 className="text-2xl font-semibold mb-6">New Job</h1>

      <form onSubmit={handleSubmit} className="space-y-6">
        {error && (
          <div className="rounded-md bg-red-50 p-3 text-sm text-red-700 dark:bg-red-900/20 dark:text-red-400">
            {error}
          </div>
        )}

        <div>
          <label className="block text-sm font-medium mb-2">LLM Provider</label>
          <div className="flex gap-3">
            {(['gemini', 'claude', 'kimi'] as ModelProvider[]).map((p) => (
              <button
                key={p}
                type="button"
                onClick={() => setProvider(p)}
                className={`rounded-md px-4 py-2 text-sm font-medium border ${
                  provider === p
                    ? 'border-zinc-900 bg-zinc-900 text-white dark:border-zinc-100 dark:bg-zinc-100 dark:text-zinc-900'
                    : 'border-zinc-300 hover:bg-zinc-100 dark:border-zinc-700 dark:hover:bg-zinc-800'
                }`}
              >
                {p.charAt(0).toUpperCase() + p.slice(1)}
              </button>
            ))}
          </div>
        </div>

        <div>
          <label className="block text-sm font-medium mb-2">
            Concurrency: {concurrency}
          </label>
          <input
            type="range"
            min={1}
            max={5}
            value={concurrency}
            onChange={(e) => setConcurrency(Number(e.target.value))}
            className="w-full"
          />
          <p className="text-xs text-zinc-500 mt-1">
            How many novels to process in parallel (1-5)
          </p>
        </div>

        <div>
          <label className="block text-sm font-medium mb-2">Upload TXT Files</label>
          <div
            onClick={() => fileInputRef.current?.click()}
            className="border-2 border-dashed border-zinc-300 rounded-lg p-8 text-center cursor-pointer hover:border-zinc-500 dark:border-zinc-700 dark:hover:border-zinc-500"
          >
            <input
              ref={fileInputRef}
              type="file"
              accept=".txt"
              multiple
              onChange={handleFileChange}
              className="hidden"
            />
            {files.length > 0 ? (
              <p className="text-sm">{files.length} file{files.length !== 1 ? 's' : ''} selected</p>
            ) : (
              <p className="text-sm text-zinc-500">Click to select TXT files (max 100, 5MB each)</p>
            )}
          </div>
          {files.length > 0 && (
            <ul className="mt-2 space-y-1 max-h-40 overflow-y-auto">
              {files.map((f, i) => (
                <li key={i} className="text-xs text-zinc-600 dark:text-zinc-400">
                  {f.name} ({(f.size / 1024 / 1024).toFixed(1)}MB)
                </li>
              ))}
            </ul>
          )}
        </div>

        <button
          type="submit"
          disabled={uploading || files.length === 0}
          className="w-full rounded-md bg-zinc-900 px-4 py-2 text-sm font-medium text-white hover:bg-zinc-800 disabled:opacity-50 dark:bg-zinc-100 dark:text-zinc-900 dark:hover:bg-zinc-200"
        >
          {uploading ? progress : `Start Processing ${files.length} Novel${files.length !== 1 ? 's' : ''}`}
        </button>
      </form>
    </div>
  );
}
```

- [ ] **Step 3: Verify in browser**

Visit `/jobs/new`. Test file selection, provider toggle, concurrency slider.

- [ ] **Step 4: Commit**

```bash
git add app/jobs/new/ app/api/upload-url/
git commit -m "feat: add new job page with file upload and provider selection"
```

---

### Task 8: Job Detail Page (Realtime Progress)

**Files:**
- Create: `app/jobs/[id]/page.tsx`

- [ ] **Step 1: Create job detail page**

Create `app/jobs/[id]/page.tsx`:

```tsx
'use client';

import { useEffect, useState } from 'react';
import { createClient } from '@/lib/supabase/client';
import { useParams, useRouter } from 'next/navigation';
import Link from 'next/link';
import type { Job, Novel } from '@/lib/types';
import { STAGE_LABELS } from '@/lib/constants';

export default function JobDetailPage() {
  const { id } = useParams<{ id: string }>();
  const [job, setJob] = useState<Job | null>(null);
  const [novels, setNovels] = useState<Novel[]>([]);
  const [loading, setLoading] = useState(true);
  const supabase = createClient();
  const router = useRouter();

  useEffect(() => {
    async function load() {
      const { data: jobData } = await supabase
        .from('jobs')
        .select('*')
        .eq('id', id)
        .single();
      setJob(jobData as Job);

      const { data: novelData } = await supabase
        .from('novels')
        .select('*')
        .eq('job_id', id)
        .order('created_at', { ascending: true });
      setNovels((novelData || []) as Novel[]);
      setLoading(false);
    }
    load();

    // Subscribe to realtime updates on novels for this job
    const channel = supabase
      .channel(`job-${id}`)
      .on(
        'postgres_changes',
        {
          event: 'UPDATE',
          schema: 'public',
          table: 'novels',
          filter: `job_id=eq.${id}`,
        },
        (payload) => {
          const updated = payload.new as Novel;
          setNovels((prev) =>
            prev.map((n) => (n.id === updated.id ? updated : n))
          );
        }
      )
      .subscribe();

    // Also subscribe to job updates
    const jobChannel = supabase
      .channel(`job-status-${id}`)
      .on(
        'postgres_changes',
        {
          event: 'UPDATE',
          schema: 'public',
          table: 'jobs',
          filter: `id=eq.${id}`,
        },
        (payload) => {
          setJob(payload.new as Job);
        }
      )
      .subscribe();

    return () => {
      supabase.removeChannel(channel);
      supabase.removeChannel(jobChannel);
    };
  }, [id]);

  async function handleRetry(novelId: string) {
    // Reset novel to pending and trigger reprocessing
    await supabase
      .from('novels')
      .update({
        status: 'pending',
        current_stage: 'Waiting...',
        error_message: null,
      })
      .eq('id', novelId);

    // Trigger dispatcher by updating job
    await supabase
      .from('jobs')
      .update({ status: 'processing' })
      .eq('id', id);
  }

  async function handleDownload(novel: Novel) {
    if (!novel.result_path) return;
    const { data } = await supabase.storage
      .from('results')
      .createSignedUrl(novel.result_path, 3600);
    if (data?.signedUrl) {
      window.open(data.signedUrl, '_blank');
    }
  }

  async function handleDownloadAll() {
    const completedNovels = novels.filter((n) => n.status === 'completed' && n.result_path);
    for (const novel of completedNovels) {
      await handleDownload(novel);
    }
  }

  if (loading) return <div className="p-8 text-center text-zinc-500">Loading...</div>;
  if (!job) return <div className="p-8 text-center text-zinc-500">Job not found</div>;

  const completedCount = novels.filter((n) => n.status === 'completed').length;

  return (
    <div className="mx-auto max-w-4xl px-4 py-8">
      <div className="flex items-center justify-between mb-6">
        <div>
          <Link href="/dashboard" className="text-sm text-zinc-500 hover:text-zinc-700 dark:hover:text-zinc-300">
            &larr; Dashboard
          </Link>
          <h1 className="text-2xl font-semibold mt-1">
            Job &middot; {job.model_provider.toUpperCase()}
          </h1>
        </div>
        {completedCount > 0 && (
          <button
            onClick={handleDownloadAll}
            className="rounded-md bg-zinc-900 px-4 py-2 text-sm font-medium text-white hover:bg-zinc-800 dark:bg-zinc-100 dark:text-zinc-900 dark:hover:bg-zinc-200"
          >
            Download All ({completedCount})
          </button>
        )}
      </div>

      <div className="w-full bg-zinc-200 rounded-full h-2 mb-6 dark:bg-zinc-700">
        <div
          className="bg-zinc-900 h-2 rounded-full transition-all dark:bg-zinc-100"
          style={{ width: `${job.total_novels > 0 ? (completedCount / job.total_novels) * 100 : 0}%` }}
        />
      </div>

      <div className="space-y-2">
        {novels.map((novel) => (
          <div
            key={novel.id}
            className="flex items-center justify-between rounded-lg border border-zinc-200 px-4 py-3 dark:border-zinc-800"
          >
            <div className="min-w-0 flex-1">
              <p className="text-sm font-medium truncate">{novel.filename}</p>
              <p className={`text-xs ${
                novel.status === 'failed' ? 'text-red-600 dark:text-red-400' :
                novel.status === 'completed' ? 'text-green-600 dark:text-green-400' :
                'text-zinc-500'
              }`}>
                {novel.status === 'failed' && novel.error_message
                  ? `Failed: ${novel.error_message}`
                  : STAGE_LABELS[novel.status]}
              </p>
            </div>
            <div className="flex gap-2 ml-4">
              {novel.status === 'failed' && (
                <button
                  onClick={() => handleRetry(novel.id)}
                  className="rounded-md border border-zinc-300 px-3 py-1 text-xs hover:bg-zinc-100 dark:border-zinc-700 dark:hover:bg-zinc-800"
                >
                  Retry
                </button>
              )}
              {novel.status === 'completed' && novel.result_path && (
                <button
                  onClick={() => handleDownload(novel)}
                  className="rounded-md bg-zinc-900 px-3 py-1 text-xs text-white hover:bg-zinc-800 dark:bg-zinc-100 dark:text-zinc-900 dark:hover:bg-zinc-200"
                >
                  Download
                </button>
              )}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
```

- [ ] **Step 2: Verify in browser**

Visit `/jobs/[any-id]`. Should show "Job not found" for invalid IDs. Create a test job and verify the page loads.

- [ ] **Step 3: Commit**

```bash
git add app/jobs/
git commit -m "feat: add job detail page with realtime progress and download"
```

---

### Task 9: Edge Function Shared Utilities

**Files:**
- Create: `supabase/functions/_shared/supabase-admin.ts`
- Create: `supabase/functions/_shared/chain.ts`

- [ ] **Step 1: Create Supabase admin client for Edge Functions**

Create `supabase/functions/_shared/supabase-admin.ts`:

```typescript
import { createClient } from 'https://esm.sh/@supabase/supabase-js@2';

export function getSupabaseAdmin() {
  return createClient(
    Deno.env.get('SUPABASE_URL')!,
    Deno.env.get('SUPABASE_SERVICE_ROLE_KEY')!
  );
}
```

- [ ] **Step 2: Create chain helper to invoke next stage**

Create `supabase/functions/_shared/chain.ts`:

```typescript
import { getSupabaseAdmin } from './supabase-admin.ts';

const SUPABASE_URL = Deno.env.get('SUPABASE_URL')!;
const ANON_KEY = Deno.env.get('SUPABASE_ANON_KEY')!;
const SERVICE_ROLE_KEY = Deno.env.get('SUPABASE_SERVICE_ROLE_KEY')!;

export async function invokeNextStage(
  functionName: string,
  body: Record<string, unknown>
): Promise<void> {
  const url = `${SUPABASE_URL}/functions/v1/${functionName}`;
  // Fire-and-forget: use pg_net via SQL for true async, or just fetch
  // Using fetch here — the current function returns immediately after this
  await fetch(url, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      'Authorization': `Bearer ${SERVICE_ROLE_KEY}`,
    },
    body: JSON.stringify(body),
  });
}

export async function updateNovelStatus(
  novelId: string,
  status: string,
  currentStage: string,
  stageDataPatch?: Record<string, unknown>,
  errorMessage?: string
): Promise<void> {
  const supabase = getSupabaseAdmin();
  const update: Record<string, unknown> = {
    status,
    current_stage: currentStage,
  };
  if (errorMessage !== undefined) update.error_message = errorMessage;

  if (stageDataPatch) {
    // Merge into existing stage_data
    const { data: novel } = await supabase
      .from('novels')
      .select('stage_data')
      .eq('id', novelId)
      .single();

    update.stage_data = { ...(novel?.stage_data || {}), ...stageDataPatch };
  }

  await supabase.from('novels').update(update).eq('id', novelId);
}

export async function markNovelFailed(
  novelId: string,
  errorMessage: string
): Promise<void> {
  await updateNovelStatus(novelId, 'failed', 'Failed', undefined, errorMessage);
}
```

- [ ] **Step 3: Commit**

```bash
git add supabase/functions/_shared/
git commit -m "feat: add Edge Function shared utilities (admin client, chain helper)"
```

---

### Task 10: LLM Provider Abstraction

**Files:**
- Create: `supabase/functions/_shared/llm-adapter.ts`
- Create: `supabase/functions/_shared/llm-kimi.ts`
- Create: `supabase/functions/_shared/llm-claude.ts`
- Create: `supabase/functions/_shared/llm-gemini.ts`

- [ ] **Step 1: Create adapter interface and factory**

Create `supabase/functions/_shared/llm-adapter.ts`:

```typescript
import { KimiAdapter } from './llm-kimi.ts';
import { ClaudeAdapter } from './llm-claude.ts';
import { GeminiAdapter } from './llm-gemini.ts';

export interface LLMAdapter {
  sendMessage(systemPrompt: string, userContent: string): Promise<string>;
  estimateTokens(text: string): number;
  maxContextWindow: number;
}

export function getAdapter(provider: string): LLMAdapter {
  switch (provider) {
    case 'kimi':
      return new KimiAdapter(Deno.env.get('MOONSHOT_API_KEY')!);
    case 'claude':
      return new ClaudeAdapter(Deno.env.get('ANTHROPIC_API_KEY')!);
    case 'gemini':
      return new GeminiAdapter(Deno.env.get('GOOGLE_AI_API_KEY')!);
    default:
      throw new Error(`Unknown provider: ${provider}`);
  }
}
```

- [ ] **Step 2: Create Kimi (Moonshot) adapter**

Create `supabase/functions/_shared/llm-kimi.ts`:

```typescript
import type { LLMAdapter } from './llm-adapter.ts';

export class KimiAdapter implements LLMAdapter {
  maxContextWindow = 128000;
  private apiKey: string;

  constructor(apiKey: string) {
    this.apiKey = apiKey;
  }

  estimateTokens(text: string): number {
    // Rough estimate: ~1.5 tokens per Chinese character, ~0.75 per English word
    return Math.ceil(text.length * 1.5);
  }

  async sendMessage(systemPrompt: string, userContent: string): Promise<string> {
    const res = await fetch('https://api.moonshot.cn/v1/chat/completions', {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'Authorization': `Bearer ${this.apiKey}`,
      },
      body: JSON.stringify({
        model: 'moonshot-v1-128k',
        messages: [
          { role: 'system', content: systemPrompt },
          { role: 'user', content: userContent },
        ],
        temperature: 0.3,
      }),
    });

    if (!res.ok) {
      const err = await res.text();
      throw new Error(`Kimi API error ${res.status}: ${err}`);
    }

    const data = await res.json();
    return data.choices[0].message.content;
  }
}
```

- [ ] **Step 3: Create Claude (Anthropic) adapter**

Create `supabase/functions/_shared/llm-claude.ts`:

```typescript
import type { LLMAdapter } from './llm-adapter.ts';

export class ClaudeAdapter implements LLMAdapter {
  maxContextWindow = 200000;
  private apiKey: string;

  constructor(apiKey: string) {
    this.apiKey = apiKey;
  }

  estimateTokens(text: string): number {
    return Math.ceil(text.length * 1.5);
  }

  async sendMessage(systemPrompt: string, userContent: string): Promise<string> {
    const res = await fetch('https://api.anthropic.com/v1/messages', {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'x-api-key': this.apiKey,
        'anthropic-version': '2023-06-01',
      },
      body: JSON.stringify({
        model: 'claude-sonnet-4-20250514',
        max_tokens: 8192,
        system: systemPrompt,
        messages: [
          { role: 'user', content: userContent },
        ],
        temperature: 0.3,
      }),
    });

    if (!res.ok) {
      const err = await res.text();
      throw new Error(`Claude API error ${res.status}: ${err}`);
    }

    const data = await res.json();
    return data.content[0].text;
  }
}
```

- [ ] **Step 4: Create Gemini (Google AI) adapter**

Create `supabase/functions/_shared/llm-gemini.ts`:

```typescript
import type { LLMAdapter } from './llm-adapter.ts';

export class GeminiAdapter implements LLMAdapter {
  maxContextWindow = 1000000;
  private apiKey: string;

  constructor(apiKey: string) {
    this.apiKey = apiKey;
  }

  estimateTokens(text: string): number {
    return Math.ceil(text.length * 1.5);
  }

  async sendMessage(systemPrompt: string, userContent: string): Promise<string> {
    const res = await fetch(
      `https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key=${this.apiKey}`,
      {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          system_instruction: { parts: [{ text: systemPrompt }] },
          contents: [{ parts: [{ text: userContent }] }],
          generationConfig: { temperature: 0.3, maxOutputTokens: 8192 },
        }),
      }
    );

    if (!res.ok) {
      const err = await res.text();
      throw new Error(`Gemini API error ${res.status}: ${err}`);
    }

    const data = await res.json();
    return data.candidates[0].content.parts[0].text;
  }
}
```

- [ ] **Step 5: Commit**

```bash
git add supabase/functions/_shared/llm-*.ts
git commit -m "feat: add LLM provider adapters (Kimi, Claude, Gemini)"
```

---

### Task 11: Dispatcher Edge Function

**Files:**
- Create: `supabase/functions/dispatcher/index.ts`

- [ ] **Step 1: Create dispatcher function**

Create `supabase/functions/dispatcher/index.ts`:

```typescript
import { getSupabaseAdmin } from '../_shared/supabase-admin.ts';
import { invokeNextStage } from '../_shared/chain.ts';

Deno.serve(async (req) => {
  try {
    const { job_id } = await req.json();
    const supabase = getSupabaseAdmin();

    // Get the job
    const { data: job, error: jobError } = await supabase
      .from('jobs')
      .select('*')
      .eq('id', job_id)
      .single();

    if (jobError || !job) {
      return new Response(JSON.stringify({ error: 'Job not found' }), { status: 404 });
    }

    // Count currently active novels (in any processing stage)
    const processingStatuses = ['stage_a', 'stage_b', 'stage_c', 'stage_d', 'stage_e', 'stage_f'];
    const { count: activeCount } = await supabase
      .from('novels')
      .select('*', { count: 'exact', head: true })
      .eq('job_id', job_id)
      .in('status', processingStatuses);

    // Count completed + failed novels
    const { count: completedCount } = await supabase
      .from('novels')
      .select('*', { count: 'exact', head: true })
      .eq('job_id', job_id)
      .eq('status', 'completed');

    const { count: doneCount } = await supabase
      .from('novels')
      .select('*', { count: 'exact', head: true })
      .eq('job_id', job_id)
      .in('status', ['completed', 'failed']);

    // Update completed count on job
    await supabase
      .from('jobs')
      .update({ completed_novels: completedCount || 0 })
      .eq('id', job_id);

    // If all novels are done (completed or failed), mark job accordingly
    if ((doneCount || 0) >= job.total_novels) {
      const hasFailed = (doneCount || 0) > (completedCount || 0);
      await supabase
        .from('jobs')
        .update({
          status: hasFailed ? 'failed' : 'completed',
          completed_novels: completedCount || 0,
        })
        .eq('id', job_id);

      return new Response(JSON.stringify({ message: 'Job complete' }), { status: 200 });
    }

    // How many more can we start?
    const slotsAvailable = job.concurrency_limit - (activeCount || 0);
    if (slotsAvailable <= 0) {
      return new Response(JSON.stringify({ message: 'At concurrency limit' }), { status: 200 });
    }

    // Pick next pending novels
    const { data: pendingNovels } = await supabase
      .from('novels')
      .select('id')
      .eq('job_id', job_id)
      .eq('status', 'pending')
      .order('created_at', { ascending: true })
      .limit(slotsAvailable);

    // Trigger Stage A for each
    for (const novel of (pendingNovels || [])) {
      await invokeNextStage('novel-stage-a', {
        novel_id: novel.id,
        job_id: job_id,
      });
    }

    return new Response(
      JSON.stringify({ message: `Started ${(pendingNovels || []).length} novels` }),
      { status: 200 }
    );
  } catch (err) {
    return new Response(JSON.stringify({ error: String(err) }), { status: 500 });
  }
});
```

- [ ] **Step 2: Commit**

```bash
git add supabase/functions/dispatcher/
git commit -m "feat: add dispatcher Edge Function for concurrency management"
```

---

### Task 12: Stage A — Scan & Plan

**Files:**
- Create: `supabase/functions/novel-stage-a/index.ts`

- [ ] **Step 1: Create Stage A function**

Create `supabase/functions/novel-stage-a/index.ts`:

```typescript
import { getSupabaseAdmin } from '../_shared/supabase-admin.ts';
import { invokeNextStage, updateNovelStatus, markNovelFailed } from '../_shared/chain.ts';
import { getAdapter } from '../_shared/llm-adapter.ts';

Deno.serve(async (req) => {
  const { novel_id, job_id } = await req.json();
  const supabase = getSupabaseAdmin();

  try {
    await updateNovelStatus(novel_id, 'stage_a', 'Scanning novel');

    // Get novel and job info
    const { data: novel } = await supabase
      .from('novels')
      .select('*')
      .eq('id', novel_id)
      .single();

    const { data: job } = await supabase
      .from('jobs')
      .select('model_provider')
      .eq('id', job_id)
      .single();

    if (!novel || !job) {
      await markNovelFailed(novel_id, 'Novel or job not found');
      return new Response('Not found', { status: 404 });
    }

    // Download novel text from Storage
    const { data: fileData, error: dlError } = await supabase.storage
      .from('novels')
      .download(novel.storage_path);

    if (dlError || !fileData) {
      await markNovelFailed(novel_id, `Failed to download novel: ${dlError?.message}`);
      return new Response('Download failed', { status: 500 });
    }

    const text = await fileData.text();
    if (!text || text.trim().length === 0) {
      await markNovelFailed(novel_id, 'File is empty or not valid text');
      return new Response('Empty file', { status: 400 });
    }

    // Count characters
    const charCount = text.length;

    // Detect chapters using common patterns
    const chapterPatterns = [
      /第[一二三四五六七八九十百千\d]+章/g,
      /Chapter\s+\d+/gi,
      /卷[一二三四五六七八九十\d]+[·\s]*第[一二三四五六七八九十百千\d]+章/g,
    ];

    let chapterCount = 0;
    for (const pattern of chapterPatterns) {
      const matches = text.match(pattern);
      if (matches && matches.length > chapterCount) {
        chapterCount = matches.length;
      }
    }

    // Determine batch plan based on provider context window
    const adapter = getAdapter(job.model_provider);
    const estimatedTokens = adapter.estimateTokens(text);
    const safeWindow = Math.floor(adapter.maxContextWindow * 0.6); // 60% of context for input
    const batchCount = Math.max(1, Math.ceil(estimatedTokens / safeWindow));
    const charsPerBatch = Math.ceil(charCount / batchCount);

    // Build batch boundaries (split on paragraph boundaries near the target size)
    const batches: Array<{ start: number; end: number }> = [];
    let pos = 0;
    for (let i = 0; i < batchCount; i++) {
      const targetEnd = Math.min(pos + charsPerBatch, charCount);
      let end = targetEnd;
      // Try to find a paragraph break near the target
      if (end < charCount) {
        const searchStart = Math.max(end - 200, pos);
        const nearbyBreak = text.lastIndexOf('\n\n', end);
        if (nearbyBreak > searchStart) {
          end = nearbyBreak;
        }
      }
      batches.push({ start: pos, end: Math.min(end, charCount) });
      pos = end;
      if (pos >= charCount) break;
    }

    // Determine mapping strategy
    let strategy: string;
    if (chapterCount === 0) strategy = 'auto_divide';
    else if (chapterCount > 60) strategy = 'compress';
    else if (chapterCount < 60) strategy = 'expand';
    else strategy = 'adjust';

    const scanResult = {
      char_count: charCount,
      chapter_count: chapterCount,
      strategy,
      batch_count: batches.length,
      batches,
      provider: job.model_provider,
    };

    // Store full text in stage_data for subsequent stages to read
    await updateNovelStatus(novel_id, 'stage_a', 'Scanning novel', {
      scan_result: scanResult,
      full_text: text,
    });

    // Update novel metadata
    await supabase
      .from('novels')
      .update({ char_count: charCount, chapter_count: chapterCount || null })
      .eq('id', novel_id);

    // Trigger Stage B
    await invokeNextStage('novel-stage-b', {
      novel_id,
      job_id,
      batch_offset: 0,
    });

    return new Response(JSON.stringify({ ok: true, scanResult }), { status: 200 });
  } catch (err) {
    await markNovelFailed(novel_id, `Stage A error: ${String(err)}`);
    await invokeNextStage('dispatcher', { job_id });
    return new Response(JSON.stringify({ error: String(err) }), { status: 500 });
  }
});
```

- [ ] **Step 2: Commit**

```bash
git add supabase/functions/novel-stage-a/
git commit -m "feat: add Stage A Edge Function (scan & plan)"
```

---

### Task 13: Stage B — Batch Read & Summarize

**Files:**
- Create: `supabase/functions/novel-stage-b/index.ts`

- [ ] **Step 1: Create Stage B function (self-looping)**

Create `supabase/functions/novel-stage-b/index.ts`:

```typescript
import { getSupabaseAdmin } from '../_shared/supabase-admin.ts';
import { invokeNextStage, updateNovelStatus, markNovelFailed } from '../_shared/chain.ts';
import { getAdapter } from '../_shared/llm-adapter.ts';

const BATCHES_PER_INVOCATION = 3;

Deno.serve(async (req) => {
  const { novel_id, job_id, batch_offset } = await req.json();
  const supabase = getSupabaseAdmin();

  try {
    await updateNovelStatus(novel_id, 'stage_b', 'Reading & summarizing');

    const { data: novel } = await supabase
      .from('novels')
      .select('stage_data')
      .eq('id', novel_id)
      .single();

    if (!novel) {
      await markNovelFailed(novel_id, 'Novel not found');
      return new Response('Not found', { status: 404 });
    }

    const { scan_result, full_text, batch_summaries = [] } = novel.stage_data as {
      scan_result: { batches: Array<{ start: number; end: number }>; provider: string };
      full_text: string;
      batch_summaries: string[];
    };

    const { data: job } = await supabase
      .from('jobs')
      .select('model_provider')
      .eq('id', job_id)
      .single();

    // Get prompt template
    const { data: template } = await supabase
      .from('prompt_templates')
      .select('content')
      .eq('provider', job!.model_provider)
      .eq('is_active', true)
      .single();

    const adapter = getAdapter(job!.model_provider);
    const batches = scan_result.batches;
    const endIdx = Math.min(batch_offset + BATCHES_PER_INVOCATION, batches.length);

    // Process batches in this invocation
    const newSummaries = [...batch_summaries];
    for (let i = batch_offset; i < endIdx; i++) {
      const batch = batches[i];
      const batchText = full_text.slice(batch.start, batch.end);

      const systemPrompt = `You are a novel analysis assistant. Summarize this batch of text (batch ${i + 1}/${batches.length}) from a novel. Focus on:
- Main events and timeline progression
- New characters and relationship changes
- Core conflicts and escalation
- Protagonist growth and psychological changes

Output a concise summary in Chinese (300-500 words).`;

      const summary = await adapter.sendMessage(systemPrompt, batchText);
      newSummaries.push(summary);

      await updateNovelStatus(novel_id, 'stage_b',
        `Reading & summarizing (${i + 1}/${batches.length})`,
        { batch_summaries: newSummaries }
      );
    }

    // Check if all batches are done
    if (endIdx >= batches.length) {
      // All batches processed — trigger Stage C
      await invokeNextStage('novel-stage-c', { novel_id, job_id });
    } else {
      // More batches — re-invoke self
      await invokeNextStage('novel-stage-b', {
        novel_id,
        job_id,
        batch_offset: endIdx,
      });
    }

    return new Response(JSON.stringify({ ok: true, processed: endIdx }), { status: 200 });
  } catch (err) {
    await markNovelFailed(novel_id, `Stage B error: ${String(err)}`);
    await invokeNextStage('dispatcher', { job_id });
    return new Response(JSON.stringify({ error: String(err) }), { status: 500 });
  }
});
```

- [ ] **Step 2: Commit**

```bash
git add supabase/functions/novel-stage-b/
git commit -m "feat: add Stage B Edge Function (batch read & summarize)"
```

---

### Task 14: Stage C — Build Skeleton

**Files:**
- Create: `supabase/functions/novel-stage-c/index.ts`

- [ ] **Step 1: Create Stage C function**

Create `supabase/functions/novel-stage-c/index.ts`:

```typescript
import { getSupabaseAdmin } from '../_shared/supabase-admin.ts';
import { invokeNextStage, updateNovelStatus, markNovelFailed } from '../_shared/chain.ts';
import { getAdapter } from '../_shared/llm-adapter.ts';

Deno.serve(async (req) => {
  const { novel_id, job_id } = await req.json();
  const supabase = getSupabaseAdmin();

  try {
    await updateNovelStatus(novel_id, 'stage_c', 'Building story skeleton');

    const { data: novel } = await supabase
      .from('novels')
      .select('stage_data, filename')
      .eq('id', novel_id)
      .single();

    const { data: job } = await supabase
      .from('jobs')
      .select('model_provider')
      .eq('id', job_id)
      .single();

    const { data: template } = await supabase
      .from('prompt_templates')
      .select('content')
      .eq('provider', job!.model_provider)
      .eq('is_active', true)
      .single();

    if (!novel || !job) {
      await markNovelFailed(novel_id, 'Data not found');
      return new Response('Not found', { status: 404 });
    }

    const { batch_summaries, scan_result } = novel.stage_data as {
      batch_summaries: string[];
      scan_result: { char_count: number; chapter_count: number; strategy: string };
    };

    const adapter = getAdapter(job.model_provider);

    // Combine all batch summaries
    const combinedSummary = batch_summaries.join('\n\n---\n\n');

    const systemPrompt = `You are a professional novel structure editor. Based on the batch summaries provided, construct the full story skeleton for this novel "${novel.filename}".

You must output the following sections in Chinese:

1. 【风格特征分析】(400-800 characters)
   - Writing style type (fast-paced/slow-burn/humorous/serious/subversive/orthodox)
   - Narrative techniques used

2. 【故事框架】(400-800 characters)
   - Protagonist: core goal, inner conflict, growth arc
   - Important supporting characters: one-line role description each
   - Antagonist/hidden forces: motivation, methods, outcome
   - World-building: power system, organizations, key settings
   - 2-4 main plot lines

3. 【阶段划分】
   - Divide the story into 4-6 natural phases
   - Name each phase and describe its scope

Output in plain text, no Markdown formatting.`;

    const skeleton = await adapter.sendMessage(systemPrompt, combinedSummary);

    await updateNovelStatus(novel_id, 'stage_c', 'Building story skeleton', {
      skeleton,
    });

    // Trigger Stage D
    await invokeNextStage('novel-stage-d', { novel_id, job_id });

    return new Response(JSON.stringify({ ok: true }), { status: 200 });
  } catch (err) {
    await markNovelFailed(novel_id, `Stage C error: ${String(err)}`);
    await invokeNextStage('dispatcher', { job_id });
    return new Response(JSON.stringify({ error: String(err) }), { status: 500 });
  }
});
```

- [ ] **Step 2: Commit**

```bash
git add supabase/functions/novel-stage-c/
git commit -m "feat: add Stage C Edge Function (build skeleton)"
```

---

### Task 15: Stage D — Plan 60 Chapters

**Files:**
- Create: `supabase/functions/novel-stage-d/index.ts`

- [ ] **Step 1: Create Stage D function**

Create `supabase/functions/novel-stage-d/index.ts`:

```typescript
import { getSupabaseAdmin } from '../_shared/supabase-admin.ts';
import { invokeNextStage, updateNovelStatus, markNovelFailed } from '../_shared/chain.ts';
import { getAdapter } from '../_shared/llm-adapter.ts';

Deno.serve(async (req) => {
  const { novel_id, job_id } = await req.json();
  const supabase = getSupabaseAdmin();

  try {
    await updateNovelStatus(novel_id, 'stage_d', 'Planning 60 chapters');

    const { data: novel } = await supabase
      .from('novels')
      .select('stage_data, filename')
      .eq('id', novel_id)
      .single();

    const { data: job } = await supabase
      .from('jobs')
      .select('model_provider')
      .eq('id', job_id)
      .single();

    if (!novel || !job) {
      await markNovelFailed(novel_id, 'Data not found');
      return new Response('Not found', { status: 404 });
    }

    const { skeleton, batch_summaries, scan_result } = novel.stage_data as {
      skeleton: string;
      batch_summaries: string[];
      scan_result: { chapter_count: number; strategy: string };
    };

    const adapter = getAdapter(job.model_provider);

    const systemPrompt = `You are a professional novel structure editor. Based on the story skeleton and batch summaries, create a 60-chapter structure plan.

Requirements:
- Exactly 60 chapters, organized into 5 parts (flexible naming and chapter distribution based on content)
- For each chapter: chapter number, one-line title, one-sentence core event description
- Mark 8-10 key turning point chapters with 【关键转折】
- The original novel has ${scan_result.chapter_count} chapters, strategy: ${scan_result.strategy}

Output format (plain text, no Markdown):
第一部分: [名称]（第1-N章）
  第1章 [标题] - [核心事件]
  第2章 [标题] - [核心事件]
  ...
第二部分: [名称]（第N+1-M章）
  ...
(continue for all 5 parts, 60 chapters total)`;

    const input = `【故事骨架】\n${skeleton}\n\n【批次摘要】\n${batch_summaries.join('\n---\n')}`;
    const chapterPlan = await adapter.sendMessage(systemPrompt, input);

    await updateNovelStatus(novel_id, 'stage_d', 'Planning 60 chapters', {
      chapter_plan: chapterPlan,
    });

    // Trigger Stage E
    await invokeNextStage('novel-stage-e', {
      novel_id,
      job_id,
      chapter_offset: 0,
    });

    return new Response(JSON.stringify({ ok: true }), { status: 200 });
  } catch (err) {
    await markNovelFailed(novel_id, `Stage D error: ${String(err)}`);
    await invokeNextStage('dispatcher', { job_id });
    return new Response(JSON.stringify({ error: String(err) }), { status: 500 });
  }
});
```

- [ ] **Step 2: Commit**

```bash
git add supabase/functions/novel-stage-d/
git commit -m "feat: add Stage D Edge Function (plan 60 chapters)"
```

---

### Task 16: Stage E — Generate Chapter Summaries

**Files:**
- Create: `supabase/functions/novel-stage-e/index.ts`

- [ ] **Step 1: Create Stage E function (self-looping)**

Create `supabase/functions/novel-stage-e/index.ts`:

```typescript
import { getSupabaseAdmin } from '../_shared/supabase-admin.ts';
import { invokeNextStage, updateNovelStatus, markNovelFailed } from '../_shared/chain.ts';
import { getAdapter } from '../_shared/llm-adapter.ts';

const CHAPTERS_PER_INVOCATION = 10;

Deno.serve(async (req) => {
  const { novel_id, job_id, chapter_offset } = await req.json();
  const supabase = getSupabaseAdmin();

  try {
    await updateNovelStatus(novel_id, 'stage_e',
      `Writing chapter summaries (${chapter_offset + 1}-${Math.min(chapter_offset + CHAPTERS_PER_INVOCATION, 60)}/60)`
    );

    const { data: novel } = await supabase
      .from('novels')
      .select('stage_data, filename')
      .eq('id', novel_id)
      .single();

    const { data: job } = await supabase
      .from('jobs')
      .select('model_provider')
      .eq('id', job_id)
      .single();

    if (!novel || !job) {
      await markNovelFailed(novel_id, 'Data not found');
      return new Response('Not found', { status: 404 });
    }

    const { chapter_plan, skeleton, batch_summaries, chapters = [] } = novel.stage_data as {
      chapter_plan: string;
      skeleton: string;
      batch_summaries: string[];
      chapters: string[];
    };

    const adapter = getAdapter(job.model_provider);

    const startChapter = chapter_offset + 1;
    const endChapter = Math.min(chapter_offset + CHAPTERS_PER_INVOCATION, 60);

    const systemPrompt = `You are a professional novel structure editor. Generate detailed chapter summaries for chapters ${startChapter} to ${endChapter}.

Requirements for each chapter:
- Use third-person summary narration in Chinese
- 300-500 characters per chapter (key turning point chapters should be closer to 500)
- Include: events in chronological order, how it advances main plot/characters/emotions/world, foreshadowing planted or resolved
- Preserve the original novel's tone and style
- No dialogue piling, no verbatim copying from source
- Output format (plain text, no Markdown):

第${startChapter}章 [标题]
[梗概内容 300-500字]

────────

第${startChapter + 1}章 [标题]
[梗概内容 300-500字]

(continue for each chapter)`;

    const context = `【故事骨架】\n${skeleton}\n\n【60章结构规划】\n${chapter_plan}\n\n【批次摘要】\n${batch_summaries.join('\n---\n')}`;
    const newChapters = await adapter.sendMessage(systemPrompt, context);

    const updatedChapters = [...chapters, newChapters];

    await updateNovelStatus(novel_id, 'stage_e',
      `Writing chapter summaries (${endChapter}/60)`,
      { chapters: updatedChapters }
    );

    if (endChapter >= 60) {
      // All chapters done — trigger Stage F
      await invokeNextStage('novel-stage-f', { novel_id, job_id });
    } else {
      // More chapters — re-invoke self
      await invokeNextStage('novel-stage-e', {
        novel_id,
        job_id,
        chapter_offset: endChapter,
      });
    }

    return new Response(JSON.stringify({ ok: true, endChapter }), { status: 200 });
  } catch (err) {
    await markNovelFailed(novel_id, `Stage E error: ${String(err)}`);
    await invokeNextStage('dispatcher', { job_id });
    return new Response(JSON.stringify({ error: String(err) }), { status: 500 });
  }
});
```

- [ ] **Step 2: Commit**

```bash
git add supabase/functions/novel-stage-e/
git commit -m "feat: add Stage E Edge Function (generate chapter summaries)"
```

---

### Task 17: Stage F — Format & Save

**Files:**
- Create: `supabase/functions/novel-stage-f/index.ts`

- [ ] **Step 1: Create Stage F function**

Create `supabase/functions/novel-stage-f/index.ts`:

```typescript
import { getSupabaseAdmin } from '../_shared/supabase-admin.ts';
import { invokeNextStage, updateNovelStatus, markNovelFailed } from '../_shared/chain.ts';

Deno.serve(async (req) => {
  const { novel_id, job_id } = await req.json();
  const supabase = getSupabaseAdmin();

  try {
    await updateNovelStatus(novel_id, 'stage_f', 'Formatting output');

    const { data: novel } = await supabase
      .from('novels')
      .select('stage_data, filename, storage_path')
      .eq('id', novel_id)
      .single();

    const { data: job } = await supabase
      .from('jobs')
      .select('user_id')
      .eq('id', job_id)
      .single();

    if (!novel || !job) {
      await markNovelFailed(novel_id, 'Data not found');
      return new Response('Not found', { status: 404 });
    }

    const { skeleton, chapters } = novel.stage_data as {
      skeleton: string;
      chapters: string[];
    };

    // Extract style analysis and story framework from skeleton
    // The skeleton contains sections marked with 【风格特征分析】, 【故事框架】, 【阶段划分】
    const bookName = novel.filename.replace(/\.txt$/i, '');

    // Assemble final output
    const outputParts: string[] = [];

    outputParts.push(`《${bookName}》60章精简梗概`);
    outputParts.push('');
    outputParts.push('━━━━━━━━━━━━━━━━━━━━');
    outputParts.push('');
    outputParts.push(skeleton);
    outputParts.push('');
    outputParts.push('━━━━━━━━━━━━━━━━━━━━');
    outputParts.push('');

    // Add all chapter summaries
    for (const chapterBlock of chapters) {
      outputParts.push(chapterBlock);
      outputParts.push('');
    }

    const finalText = outputParts.join('\n');

    // Upload to results bucket
    const resultPath = `${job.user_id}/${job_id}/${novel_id}_outline_60chapters.txt`;
    const encoder = new TextEncoder();
    const fileBlob = new Blob([encoder.encode(finalText)], { type: 'text/plain; charset=utf-8' });

    const { error: uploadError } = await supabase.storage
      .from('results')
      .upload(resultPath, fileBlob, {
        contentType: 'text/plain; charset=utf-8',
        upsert: true,
      });

    if (uploadError) {
      await markNovelFailed(novel_id, `Failed to upload result: ${uploadError.message}`);
      return new Response('Upload failed', { status: 500 });
    }

    // Mark novel as completed
    await supabase
      .from('novels')
      .update({
        status: 'completed',
        current_stage: 'Ready to download',
        result_path: resultPath,
        // Clear full_text from stage_data to save space
        stage_data: {
          scan_result: (novel.stage_data as Record<string, unknown>).scan_result,
        },
      })
      .eq('id', novel_id);

    // Notify dispatcher to start next novel
    await invokeNextStage('dispatcher', { job_id });

    return new Response(JSON.stringify({ ok: true, resultPath }), { status: 200 });
  } catch (err) {
    await markNovelFailed(novel_id, `Stage F error: ${String(err)}`);
    await invokeNextStage('dispatcher', { job_id });
    return new Response(JSON.stringify({ error: String(err) }), { status: 500 });
  }
});
```

- [ ] **Step 2: Commit**

```bash
git add supabase/functions/novel-stage-f/
git commit -m "feat: add Stage F Edge Function (format & save TXT)"
```

---

### Task 18: Seed Prompt Templates

**Files:**
- Create: `supabase/seed.sql`

- [ ] **Step 1: Create seed file with prompt templates from SystemPrompts.md**

Create `supabase/seed.sql`. This seeds the three prompt templates (one per provider). The full content of each prompt comes from `SystemPrompts.md`.

```sql
-- Seed prompt templates
-- Kimi V1.0 prompt (from SystemPrompts.md "Kimi V1.0" section)
insert into public.prompt_templates (provider, version, content, is_active)
values (
  'kimi',
  'V1.0',
  -- Paste the full Kimi V1.0 prompt text from SystemPrompts.md here
  -- (the section between "## Kimi V1.0" and "## Claude V1.0")
  '(REPLACE WITH FULL KIMI V1.0 PROMPT FROM SystemPrompts.md)',
  true
);

-- Claude V1.0 prompt
insert into public.prompt_templates (provider, version, content, is_active)
values (
  'claude',
  'V1.0',
  -- Paste the full Claude V1.0 prompt text from SystemPrompts.md here
  '(REPLACE WITH FULL CLAUDE V1.0 PROMPT FROM SystemPrompts.md)',
  true
);

-- Gemini V1.0 prompt
insert into public.prompt_templates (provider, version, content, is_active)
values (
  'gemini',
  'V1.0',
  -- Paste the full Gemini V1.0 prompt text from SystemPrompts.md here
  '(REPLACE WITH FULL GEMINI V1.0 PROMPT FROM SystemPrompts.md)',
  true
);
```

**Important:** When executing this step, read `SystemPrompts.md` and extract each provider's full prompt text to replace the placeholder strings. Use dollar-quoting (`$$...$$`) in PostgreSQL to avoid escaping issues with single quotes in the prompt text.

- [ ] **Step 2: Run seed**

```bash
supabase db seed
```

Or paste into Supabase SQL editor.

- [ ] **Step 3: Verify in Supabase dashboard**

Check `prompt_templates` table — should have 3 rows, one per provider, all `is_active = true`.

- [ ] **Step 4: Commit**

```bash
git add supabase/seed.sql
git commit -m "feat: add seed file for prompt templates"
```

---

### Task 19: Database Webhooks Setup

This task configures Supabase Database Webhooks to trigger the dispatcher Edge Function automatically.

**No files — configuration in Supabase dashboard.**

- [ ] **Step 1: Create webhook for new jobs**

In Supabase Dashboard > Database > Webhooks:

1. Create new webhook:
   - Name: `trigger-dispatcher-on-job-insert`
   - Table: `jobs`
   - Events: `INSERT`
   - Type: Supabase Edge Function
   - Function: `dispatcher`
   - HTTP method: POST
   - Headers: `Content-Type: application/json`

The webhook payload automatically includes the new row. The dispatcher reads `job_id` from it.

- [ ] **Step 2: Create webhook for novel status changes**

1. Create new webhook:
   - Name: `trigger-dispatcher-on-novel-done`
   - Table: `novels`
   - Events: `UPDATE`
   - Type: Supabase Edge Function
   - Function: `dispatcher`
   - Condition (if supported): `status = 'completed' OR status = 'failed'`

**Note:** If Supabase webhooks don't support conditional triggers, the dispatcher function already handles being called on any novel update — it just checks counts and returns early if nothing to do.

- [ ] **Step 3: Verify by testing**

Create a test job with one novel file. Verify:
1. Job INSERT triggers dispatcher
2. Dispatcher starts Stage A
3. Pipeline progresses through A → B → C → D → E → F
4. Completion triggers dispatcher again
5. Job status updates to `completed`

---

### Task 20: Deploy Edge Functions

**No new files — deployment commands.**

- [ ] **Step 1: Set Edge Function secrets**

```bash
supabase secrets set MOONSHOT_API_KEY=your_key_here
supabase secrets set ANTHROPIC_API_KEY=your_key_here
supabase secrets set GOOGLE_AI_API_KEY=your_key_here
```

- [ ] **Step 2: Deploy all Edge Functions**

```bash
supabase functions deploy dispatcher
supabase functions deploy novel-stage-a
supabase functions deploy novel-stage-b
supabase functions deploy novel-stage-c
supabase functions deploy novel-stage-d
supabase functions deploy novel-stage-e
supabase functions deploy novel-stage-f
```

- [ ] **Step 3: Verify functions are live**

```bash
supabase functions list
```

Expected: all 7 functions listed with `ACTIVE` status.

- [ ] **Step 4: End-to-end test**

1. Log in to the app
2. Create a new job with 1 small TXT novel
3. Watch the realtime progress on the job detail page
4. Verify output TXT is downloadable and contains the 60-chapter outline

---

### Task 21: Retry & Resume Support

**Files:**
- Modify: `supabase/functions/dispatcher/index.ts`

- [ ] **Step 1: Update dispatcher to handle retries**

Add retry logic to the dispatcher. When a novel with `status = 'pending'` has `retry_count > 0` and non-empty `stage_data`, it should resume from the last completed stage instead of restarting.

Add this block to the dispatcher, after fetching pending novels and before triggering Stage A:

```typescript
// In the loop where we trigger pending novels:
for (const novel of (pendingNovels || [])) {
  // Check if this is a retry with existing progress
  const { data: novelData } = await supabase
    .from('novels')
    .select('stage_data, retry_count')
    .eq('id', novel.id)
    .single();

  const stageData = novelData?.stage_data as Record<string, unknown> || {};

  // Determine which stage to resume from
  let resumeFunction = 'novel-stage-a';
  const resumeBody: Record<string, unknown> = { novel_id: novel.id, job_id };

  if (stageData.chapters && (stageData.chapters as string[]).length > 0) {
    // Has partial chapters — resume Stage E
    resumeFunction = 'novel-stage-e';
    resumeBody.chapter_offset = (stageData.chapters as string[]).length * 10;
  } else if (stageData.chapter_plan) {
    // Has chapter plan — start Stage E
    resumeFunction = 'novel-stage-e';
    resumeBody.chapter_offset = 0;
  } else if (stageData.skeleton) {
    resumeFunction = 'novel-stage-d';
  } else if (stageData.batch_summaries && (stageData.batch_summaries as string[]).length > 0) {
    const totalBatches = (stageData.scan_result as { batch_count: number }).batch_count;
    const doneBatches = (stageData.batch_summaries as string[]).length;
    if (doneBatches >= totalBatches) {
      resumeFunction = 'novel-stage-c';
    } else {
      resumeFunction = 'novel-stage-b';
      resumeBody.batch_offset = doneBatches;
    }
  } else if (stageData.scan_result) {
    resumeFunction = 'novel-stage-b';
    resumeBody.batch_offset = 0;
  }

  // Increment retry count
  if (novelData?.retry_count > 0) {
    await supabase
      .from('novels')
      .update({ retry_count: (novelData.retry_count || 0) + 1 })
      .eq('id', novel.id);
  }

  await invokeNextStage(resumeFunction, resumeBody);
}
```

Replace the simple Stage A trigger loop in the dispatcher with this resume-aware version.

- [ ] **Step 2: Commit**

```bash
git add supabase/functions/dispatcher/
git commit -m "feat: add resume-from-checkpoint logic to dispatcher"
```

---

### Task 22: Final Integration Test

**No files — manual testing.**

- [ ] **Step 1: Test the full flow**

1. Start the dev server: `npm run dev`
2. Open `http://localhost:3000`
3. Log in with a test account (create one in Supabase Auth dashboard)
4. Create a new job with 2-3 small TXT novels
5. Select a provider and set concurrency to 2
6. Submit and watch the job detail page for real-time progress
7. Verify all novels complete and produce downloadable TXT files
8. Verify the output format matches the spec (title, style analysis, framework, 60 chapters)

- [ ] **Step 2: Test error handling**

1. Upload an empty TXT file — should fail in Stage A with clear error
2. Upload a non-UTF8 file — should fail in Stage A
3. While a job is processing, close the browser tab
4. Re-open the app — verify processing continued and progress is visible

- [ ] **Step 3: Test retry**

1. Find or force a failed novel
2. Click Retry on the job detail page
3. Verify it resumes from the last checkpoint, not from scratch

- [ ] **Step 4: Final commit**

```bash
git add -A
git commit -m "feat: complete novel analyzer system - ready for testing"
```
