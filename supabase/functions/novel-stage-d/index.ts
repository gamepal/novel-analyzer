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
