import { createClient } from '@/lib/supabase/server';
import { redirect } from 'next/navigation';
import Link from 'next/link';
import type { Job } from '@/lib/types';

export default async function DashboardPage() {
  const supabase = await createClient();
  const { data: { user } } = await supabase.auth.getUser();
  if (!user) redirect('/login');

  const { data: jobs } = await supabase
    .from('jobs')
    .select('*')
    .order('created_at', { ascending: false }) as { data: Job[] | null };

  return (
    <div className="mx-auto max-w-4xl px-4 py-8">
      <div className="flex items-center justify-between mb-6">
        <h1 className="text-2xl font-semibold">Dashboard</h1>
        <div className="flex items-center gap-3">
          <Link
            href="/jobs/new"
            className="rounded-md bg-zinc-900 px-4 py-2 text-sm font-medium text-white hover:bg-zinc-800 dark:bg-zinc-100 dark:text-zinc-900 dark:hover:bg-zinc-200"
          >
            New Job
          </Link>
          <form action="/api/auth/signout" method="post">
            <button
              type="submit"
              className="rounded-md border border-zinc-300 px-4 py-2 text-sm hover:bg-zinc-100 dark:border-zinc-700 dark:hover:bg-zinc-800"
            >
              Sign out
            </button>
          </form>
        </div>
      </div>

      {!jobs || jobs.length === 0 ? (
        <p className="text-zinc-500 text-center py-12">
          No jobs yet. Create your first job to get started.
        </p>
      ) : (
        <div className="space-y-3">
          {jobs.map((job) => (
            <Link
              key={job.id}
              href={`/jobs/${job.id}`}
              className="block rounded-lg border border-zinc-200 p-4 hover:border-zinc-400 dark:border-zinc-800 dark:hover:border-zinc-600"
            >
              <div className="flex items-center justify-between mb-2">
                <span className="text-sm font-medium">
                  {job.model_provider.toUpperCase()} &middot; {job.total_novels} novel{job.total_novels !== 1 ? 's' : ''}
                </span>
                <span className={`text-xs font-medium px-2 py-1 rounded-full ${
                  job.status === 'completed' ? 'bg-green-100 text-green-700 dark:bg-green-900/20 dark:text-green-400' :
                  job.status === 'failed' ? 'bg-red-100 text-red-700 dark:bg-red-900/20 dark:text-red-400' :
                  job.status === 'processing' ? 'bg-blue-100 text-blue-700 dark:bg-blue-900/20 dark:text-blue-400' :
                  'bg-zinc-100 text-zinc-600 dark:bg-zinc-800 dark:text-zinc-400'
                }`}>
                  {job.status}
                </span>
              </div>
              <div className="w-full bg-zinc-200 rounded-full h-2 dark:bg-zinc-700">
                <div
                  className="bg-zinc-900 h-2 rounded-full dark:bg-zinc-100"
                  style={{ width: `${job.total_novels > 0 ? (job.completed_novels / job.total_novels) * 100 : 0}%` }}
                />
              </div>
              <p className="text-xs text-zinc-500 mt-2">
                {job.completed_novels}/{job.total_novels} completed &middot;{' '}
                {new Date(job.created_at).toLocaleString()}
              </p>
            </Link>
          ))}
        </div>
      )}
    </div>
  );
}
