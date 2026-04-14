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

    const bookName = novel.filename.replace(/\.txt$/i, '');

    const outputParts: string[] = [];

    outputParts.push(`《${bookName}》60章精简梗概`);
    outputParts.push('');
    outputParts.push('━━━━━━━━━━━━━━━━━━━━');
    outputParts.push('');
    outputParts.push(skeleton);
    outputParts.push('');
    outputParts.push('━━━━━━━━━━━━━━━━━━━━');
    outputParts.push('');

    for (const chapterBlock of chapters) {
      outputParts.push(chapterBlock);
      outputParts.push('');
    }

    const finalText = outputParts.join('\n');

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

    await supabase
      .from('novels')
      .update({
        status: 'completed',
        current_stage: 'Ready to download',
        result_path: resultPath,
        stage_data: {
          scan_result: (novel.stage_data as Record<string, unknown>).scan_result,
        },
      })
      .eq('id', novel_id);

    await invokeNextStage('dispatcher', { job_id });

    return new Response(JSON.stringify({ ok: true, resultPath }), { status: 200 });
  } catch (err) {
    await markNovelFailed(novel_id, `Stage F error: ${String(err)}`);
    await invokeNextStage('dispatcher', { job_id });
    return new Response(JSON.stringify({ error: String(err) }), { status: 500 });
  }
});
