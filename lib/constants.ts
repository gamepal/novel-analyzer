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
