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

    const adapter = getAdapter(job!.model_provider);
    const batches = scan_result.batches;
    const endIdx = Math.min(batch_offset + BATCHES_PER_INVOCATION, batches.length);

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

    if (endIdx >= batches.length) {
      await invokeNextStage('novel-stage-c', { novel_id, job_id });
    } else {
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
