'use client';

import { useState, useRef } from 'react';
import { createClient } from '@/lib/supabase/client';
import { useRouter } from 'next/navigation';
import type { ModelProvider } from '@/lib/types';
import { MAX_FILE_SIZE, MAX_NOVELS_PER_JOB } from '@/lib/constants';

export default function NewJobPage() {
  const [files, setFiles] = useState<File[]>([]);
  const [provider, setProvider] = useState<ModelProvider>('gemini');
  const [concurrency, setConcurrency] = useState(1);
  const [uploading, setUploading] = useState(false);
  const [progress, setProgress] = useState('');
  const [error, setError] = useState('');
  const fileInputRef = useRef<HTMLInputElement>(null);
  const router = useRouter();
  const supabase = createClient();

  function handleFileChange(e: React.ChangeEvent<HTMLInputElement>) {
    const selected = Array.from(e.target.files || []);
    const invalid = selected.filter(f => !f.name.endsWith('.txt') || f.size > MAX_FILE_SIZE);
    if (invalid.length > 0) {
      setError(`Invalid files: ${invalid.map(f => f.name).join(', ')}. Must be .txt and under 5MB.`);
      return;
    }
    if (selected.length > MAX_NOVELS_PER_JOB) {
      setError(`Maximum ${MAX_NOVELS_PER_JOB} novels per job.`);
      return;
    }
    setError('');
    setFiles(selected);
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (files.length === 0) return;

    setUploading(true);
    setError('');

    try {
      const { data: { user } } = await supabase.auth.getUser();
      if (!user) throw new Error('Not authenticated');

      // Create job first
      const jobId = crypto.randomUUID();
      const { error: jobError } = await supabase.from('jobs').insert({
        id: jobId,
        user_id: user.id,
        model_provider: provider,
        concurrency_limit: concurrency,
        total_novels: files.length,
      });
      if (jobError) throw new Error(jobError.message);

      // Upload each file and create novel records
      for (let i = 0; i < files.length; i++) {
        const file = files[i];
        const novelId = crypto.randomUUID();
        setProgress(`Uploading ${i + 1}/${files.length}: ${file.name}`);

        // Get signed URL
        const urlRes = await fetch('/api/upload-url', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ jobId, novelId, filename: file.name }),
        });
        const { signedUrl, path } = await urlRes.json();
        if (!signedUrl) throw new Error('Failed to get upload URL');

        // Upload file
        const { error: uploadError } = await supabase.storage
          .from('novels')
          .uploadToSignedUrl(path, signedUrl.split('token=')[1], file);
        if (uploadError) throw new Error(`Upload failed: ${uploadError.message}`);

        // Create novel record
        const { error: novelError } = await supabase.from('novels').insert({
          id: novelId,
          job_id: jobId,
          filename: file.name,
          storage_path: path,
        });
        if (novelError) throw new Error(novelError.message);
      }

      // Update job status to trigger dispatcher
      await supabase.from('jobs').update({ status: 'processing' }).eq('id', jobId);

      router.push(`/jobs/${jobId}`);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Upload failed');
      setUploading(false);
    }
  }

  return (
    <div className="mx-auto max-w-xl px-4 py-8">
      <h1 className="text-2xl font-semibold mb-6">New Job</h1>

      <form onSubmit={handleSubmit} className="space-y-6">
        {error && (
          <div className="rounded-md bg-red-50 p-3 text-sm text-red-700 dark:bg-red-900/20 dark:text-red-400">
            {error}
          </div>
        )}

        <div>
          <label className="block text-sm font-medium mb-2">LLM Provider</label>
          <div className="flex gap-3">
            {(['gemini', 'claude', 'kimi'] as ModelProvider[]).map((p) => (
              <button
                key={p}
                type="button"
                onClick={() => setProvider(p)}
                className={`rounded-md px-4 py-2 text-sm font-medium border ${
                  provider === p
                    ? 'border-zinc-900 bg-zinc-900 text-white dark:border-zinc-100 dark:bg-zinc-100 dark:text-zinc-900'
                    : 'border-zinc-300 hover:bg-zinc-100 dark:border-zinc-700 dark:hover:bg-zinc-800'
                }`}
              >
                {p.charAt(0).toUpperCase() + p.slice(1)}
              </button>
            ))}
          </div>
        </div>

        <div>
          <label className="block text-sm font-medium mb-2">
            Concurrency: {concurrency}
          </label>
          <input
            type="range"
            min={1}
            max={5}
            value={concurrency}
            onChange={(e) => setConcurrency(Number(e.target.value))}
            className="w-full"
          />
          <p className="text-xs text-zinc-500 mt-1">
            How many novels to process in parallel (1-5)
          </p>
        </div>

        <div>
          <label className="block text-sm font-medium mb-2">Upload TXT Files</label>
          <div
            onClick={() => fileInputRef.current?.click()}
            className="border-2 border-dashed border-zinc-300 rounded-lg p-8 text-center cursor-pointer hover:border-zinc-500 dark:border-zinc-700 dark:hover:border-zinc-500"
          >
            <input
              ref={fileInputRef}
              type="file"
              accept=".txt"
              multiple
              onChange={handleFileChange}
              className="hidden"
            />
            {files.length > 0 ? (
              <p className="text-sm">{files.length} file{files.length !== 1 ? 's' : ''} selected</p>
            ) : (
              <p className="text-sm text-zinc-500">Click to select TXT files (max 100, 5MB each)</p>
            )}
          </div>
          {files.length > 0 && (
            <ul className="mt-2 space-y-1 max-h-40 overflow-y-auto">
              {files.map((f, i) => (
                <li key={i} className="text-xs text-zinc-600 dark:text-zinc-400">
                  {f.name} ({(f.size / 1024 / 1024).toFixed(1)}MB)
                </li>
              ))}
            </ul>
          )}
        </div>

        <button
          type="submit"
          disabled={uploading || files.length === 0}
          className="w-full rounded-md bg-zinc-900 px-4 py-2 text-sm font-medium text-white hover:bg-zinc-800 disabled:opacity-50 dark:bg-zinc-100 dark:text-zinc-900 dark:hover:bg-zinc-200"
        >
          {uploading ? progress : `Start Processing ${files.length} Novel${files.length !== 1 ? 's' : ''}`}
        </button>
      </form>
    </div>
  );
}
