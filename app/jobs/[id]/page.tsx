'use client';

import { useEffect, useState } from 'react';
import { createClient } from '@/lib/supabase/client';
import { useParams } from 'next/navigation';
import Link from 'next/link';
import type { Job, Novel } from '@/lib/types';
import { STAGE_LABELS } from '@/lib/constants';

export default function JobDetailPage() {
  const { id } = useParams<{ id: string }>();
  const [job, setJob] = useState<Job | null>(null);
  const [novels, setNovels] = useState<Novel[]>([]);
  const [loading, setLoading] = useState(true);
  const supabase = createClient();

  useEffect(() => {
    async function load() {
      const { data: jobData } = await supabase
        .from('jobs')
        .select('*')
        .eq('id', id)
        .single();
      setJob(jobData as Job);

      const { data: novelData } = await supabase
        .from('novels')
        .select('*')
        .eq('job_id', id)
        .order('created_at', { ascending: true });
      setNovels((novelData || []) as Novel[]);
      setLoading(false);
    }
    load();

    // Subscribe to realtime updates on novels for this job
    const channel = supabase
      .channel(`job-${id}`)
      .on(
        'postgres_changes',
        {
          event: 'UPDATE',
          schema: 'public',
          table: 'novels',
          filter: `job_id=eq.${id}`,
        },
        (payload) => {
          const updated = payload.new as Novel;
          setNovels((prev) =>
            prev.map((n) => (n.id === updated.id ? updated : n))
          );
        }
      )
      .subscribe();

    // Also subscribe to job updates
    const jobChannel = supabase
      .channel(`job-status-${id}`)
      .on(
        'postgres_changes',
        {
          event: 'UPDATE',
          schema: 'public',
          table: 'jobs',
          filter: `id=eq.${id}`,
        },
        (payload) => {
          setJob(payload.new as Job);
        }
      )
      .subscribe();

    return () => {
      supabase.removeChannel(channel);
      supabase.removeChannel(jobChannel);
    };
  }, [id]);

  async function handleRetry(novelId: string) {
    // Reset novel to pending and trigger reprocessing
    await supabase
      .from('novels')
      .update({
        status: 'pending',
        current_stage: 'Waiting...',
        error_message: null,
      })
      .eq('id', novelId);

    // Trigger dispatcher by updating job
    await supabase
      .from('jobs')
      .update({ status: 'processing' })
      .eq('id', id);
  }

  async function handleDownload(novel: Novel) {
    if (!novel.result_path) return;
    const { data } = await supabase.storage
      .from('results')
      .createSignedUrl(novel.result_path, 3600);
    if (data?.signedUrl) {
      window.open(data.signedUrl, '_blank');
    }
  }

  async function handleDownloadAll() {
    const completedNovels = novels.filter((n) => n.status === 'completed' && n.result_path);
    for (const novel of completedNovels) {
      await handleDownload(novel);
    }
  }

  if (loading) return <div className="p-8 text-center text-zinc-500">Loading...</div>;
  if (!job) return <div className="p-8 text-center text-zinc-500">Job not found</div>;

  const completedCount = novels.filter((n) => n.status === 'completed').length;

  return (
    <div className="mx-auto max-w-4xl px-4 py-8">
      <div className="flex items-center justify-between mb-6">
        <div>
          <Link href="/dashboard" className="text-sm text-zinc-500 hover:text-zinc-700 dark:hover:text-zinc-300">
            &larr; Dashboard
          </Link>
          <h1 className="text-2xl font-semibold mt-1">
            Job &middot; {job.model_provider.toUpperCase()}
          </h1>
        </div>
        {completedCount > 0 && (
          <button
            onClick={handleDownloadAll}
            className="rounded-md bg-zinc-900 px-4 py-2 text-sm font-medium text-white hover:bg-zinc-800 dark:bg-zinc-100 dark:text-zinc-900 dark:hover:bg-zinc-200"
          >
            Download All ({completedCount})
          </button>
        )}
      </div>

      <div className="w-full bg-zinc-200 rounded-full h-2 mb-6 dark:bg-zinc-700">
        <div
          className="bg-zinc-900 h-2 rounded-full transition-all dark:bg-zinc-100"
          style={{ width: `${job.total_novels > 0 ? (completedCount / job.total_novels) * 100 : 0}%` }}
        />
      </div>

      <div className="space-y-2">
        {novels.map((novel) => (
          <div
            key={novel.id}
            className="flex items-center justify-between rounded-lg border border-zinc-200 px-4 py-3 dark:border-zinc-800"
          >
            <div className="min-w-0 flex-1">
              <p className="text-sm font-medium truncate">{novel.filename}</p>
              <p className={`text-xs ${
                novel.status === 'failed' ? 'text-red-600 dark:text-red-400' :
                novel.status === 'completed' ? 'text-green-600 dark:text-green-400' :
                'text-zinc-500'
              }`}>
                {novel.status === 'failed' && novel.error_message
                  ? `Failed: ${novel.error_message}`
                  : STAGE_LABELS[novel.status]}
              </p>
            </div>
            <div className="flex gap-2 ml-4">
              {novel.status === 'failed' && (
                <button
                  onClick={() => handleRetry(novel.id)}
                  className="rounded-md border border-zinc-300 px-3 py-1 text-xs hover:bg-zinc-100 dark:border-zinc-700 dark:hover:bg-zinc-800"
                >
                  Retry
                </button>
              )}
              {novel.status === 'completed' && novel.result_path && (
                <button
                  onClick={() => handleDownload(novel)}
                  className="rounded-md bg-zinc-900 px-3 py-1 text-xs text-white hover:bg-zinc-800 dark:bg-zinc-100 dark:text-zinc-900 dark:hover:bg-zinc-200"
                >
                  Download
                </button>
              )}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
