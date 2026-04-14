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

-- Storage buckets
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

-- Stuck job detection: pg_cron job every 5 minutes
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
