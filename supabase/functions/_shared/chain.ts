import { getSupabaseAdmin } from './supabase-admin.ts';

const SUPABASE_URL = Deno.env.get('SUPABASE_URL')!;
const SERVICE_ROLE_KEY = Deno.env.get('SUPABASE_SERVICE_ROLE_KEY')!;

export async function invokeNextStage(
  functionName: string,
  body: Record<string, unknown>
): Promise<void> {
  const url = `${SUPABASE_URL}/functions/v1/${functionName}`;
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
