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
