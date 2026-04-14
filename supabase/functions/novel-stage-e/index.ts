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
      await invokeNextStage('novel-stage-f', { novel_id, job_id });
    } else {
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
