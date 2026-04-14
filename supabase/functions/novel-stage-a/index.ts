import { getSupabaseAdmin } from '../_shared/supabase-admin.ts';
import { invokeNextStage, updateNovelStatus, markNovelFailed } from '../_shared/chain.ts';
import { getAdapter } from '../_shared/llm-adapter.ts';

Deno.serve(async (req) => {
  const { novel_id, job_id } = await req.json();
  const supabase = getSupabaseAdmin();

  try {
    await updateNovelStatus(novel_id, 'stage_a', 'Scanning novel');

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

    const charCount = text.length;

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

    const adapter = getAdapter(job.model_provider);
    const estimatedTokens = adapter.estimateTokens(text);
    const safeWindow = Math.floor(adapter.maxContextWindow * 0.6);
    const batchCount = Math.max(1, Math.ceil(estimatedTokens / safeWindow));
    const charsPerBatch = Math.ceil(charCount / batchCount);

    const batches: Array<{ start: number; end: number }> = [];
    let pos = 0;
    for (let i = 0; i < batchCount; i++) {
      const targetEnd = Math.min(pos + charsPerBatch, charCount);
      let end = targetEnd;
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

    await updateNovelStatus(novel_id, 'stage_a', 'Scanning novel', {
      scan_result: scanResult,
      full_text: text,
    });

    await supabase
      .from('novels')
      .update({ char_count: charCount, chapter_count: chapterCount || null })
      .eq('id', novel_id);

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
