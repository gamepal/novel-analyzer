import { getSupabaseAdmin } from '../_shared/supabase-admin.ts';
import { invokeNextStage } from '../_shared/chain.ts';

Deno.serve(async (req) => {
  try {
    const { job_id } = await req.json();
    const supabase = getSupabaseAdmin();

    // Get the job
    const { data: job, error: jobError } = await supabase
      .from('jobs')
      .select('*')
      .eq('id', job_id)
      .single();

    if (jobError || !job) {
      return new Response(JSON.stringify({ error: 'Job not found' }), { status: 404 });
    }

    // Count currently active novels (in any processing stage)
    const processingStatuses = ['stage_a', 'stage_b', 'stage_c', 'stage_d', 'stage_e', 'stage_f'];
    const { count: activeCount } = await supabase
      .from('novels')
      .select('*', { count: 'exact', head: true })
      .eq('job_id', job_id)
      .in('status', processingStatuses);

    // Count completed + failed novels
    const { count: completedCount } = await supabase
      .from('novels')
      .select('*', { count: 'exact', head: true })
      .eq('job_id', job_id)
      .eq('status', 'completed');

    const { count: doneCount } = await supabase
      .from('novels')
      .select('*', { count: 'exact', head: true })
      .eq('job_id', job_id)
      .in('status', ['completed', 'failed']);

    // Update completed count on job
    await supabase
      .from('jobs')
      .update({ completed_novels: completedCount || 0 })
      .eq('id', job_id);

    // If all novels are done (completed or failed), mark job accordingly
    if ((doneCount || 0) >= job.total_novels) {
      const hasFailed = (doneCount || 0) > (completedCount || 0);
      await supabase
        .from('jobs')
        .update({
          status: hasFailed ? 'failed' : 'completed',
          completed_novels: completedCount || 0,
        })
        .eq('id', job_id);

      return new Response(JSON.stringify({ message: 'Job complete' }), { status: 200 });
    }

    // How many more can we start?
    const slotsAvailable = job.concurrency_limit - (activeCount || 0);
    if (slotsAvailable <= 0) {
      return new Response(JSON.stringify({ message: 'At concurrency limit' }), { status: 200 });
    }

    // Pick next pending novels
    const { data: pendingNovels } = await supabase
      .from('novels')
      .select('id')
      .eq('job_id', job_id)
      .eq('status', 'pending')
      .order('created_at', { ascending: true })
      .limit(slotsAvailable);

    // Trigger appropriate stage for each (resume-aware)
    for (const novel of (pendingNovels || [])) {
      const { data: novelData } = await supabase
        .from('novels')
        .select('stage_data, retry_count')
        .eq('id', novel.id)
        .single();

      const stageData = (novelData?.stage_data as Record<string, unknown>) || {};

      // Determine which stage to resume from based on existing stage_data
      let resumeFunction = 'novel-stage-a';
      const resumeBody: Record<string, unknown> = { novel_id: novel.id, job_id: job_id };

      if (stageData.chapters && (stageData.chapters as string[]).length > 0) {
        resumeFunction = 'novel-stage-e';
        resumeBody.chapter_offset = (stageData.chapters as string[]).length * 10;
      } else if (stageData.chapter_plan) {
        resumeFunction = 'novel-stage-e';
        resumeBody.chapter_offset = 0;
      } else if (stageData.skeleton) {
        resumeFunction = 'novel-stage-d';
      } else if (stageData.batch_summaries && (stageData.batch_summaries as string[]).length > 0) {
        const totalBatches = (stageData.scan_result as { batch_count: number })?.batch_count || 0;
        const doneBatches = (stageData.batch_summaries as string[]).length;
        if (doneBatches >= totalBatches) {
          resumeFunction = 'novel-stage-c';
        } else {
          resumeFunction = 'novel-stage-b';
          resumeBody.batch_offset = doneBatches;
        }
      } else if (stageData.scan_result) {
        resumeFunction = 'novel-stage-b';
        resumeBody.batch_offset = 0;
      }

      if (novelData && novelData.retry_count > 0) {
        await supabase
          .from('novels')
          .update({ retry_count: (novelData.retry_count || 0) + 1 })
          .eq('id', novel.id);
      }

      await invokeNextStage(resumeFunction, resumeBody);
    }

    return new Response(
      JSON.stringify({ message: `Started ${(pendingNovels || []).length} novels` }),
      { status: 200 }
    );
  } catch (err) {
    return new Response(JSON.stringify({ error: String(err) }), { status: 500 });
  }
});
