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

    if (!novel || !job) {
      await markNovelFailed(novel_id, 'Data not found');
      return new Response('Not found', { status: 404 });
    }

    const { batch_summaries, scan_result } = novel.stage_data as {
      batch_summaries: string[];
      scan_result: { char_count: number; chapter_count: number; strategy: string };
    };

    const adapter = getAdapter(job.model_provider);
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

    await invokeNextStage('novel-stage-d', { novel_id, job_id });

    return new Response(JSON.stringify({ ok: true }), { status: 200 });
  } catch (err) {
    await markNovelFailed(novel_id, `Stage C error: ${String(err)}`);
    await invokeNextStage('dispatcher', { job_id });
    return new Response(JSON.stringify({ error: String(err) }), { status: 500 });
  }
});
