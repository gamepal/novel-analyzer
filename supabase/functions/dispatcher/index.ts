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

    // Trigger Stage A for each
    for (const novel of (pendingNovels || [])) {
      await invokeNextStage('novel-stage-a', {
        novel_id: novel.id,
        job_id: job_id,
      });
    }

    return new Response(
      JSON.stringify({ message: `Started ${(pendingNovels || []).length} novels` }),
      { status: 200 }
    );
  } catch (err) {
    return new Response(JSON.stringify({ error: String(err) }), { status: 500 });
  }
});
