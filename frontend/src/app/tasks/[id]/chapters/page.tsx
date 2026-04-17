"use client";
import { useEffect, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import Link from "next/link";
import { api } from "@/lib/api";

interface Chapter {
  chapter_no: number;
  title: string | null;
  word_count: number | null;
  status: string;
  flags: string[];
}

const STATUS_COLORS: Record<string, string> = {
  ADOPTED: "bg-green-100 text-green-800",
  PENDING: "bg-gray-100 text-gray-800",
  FLAGGED: "bg-yellow-100 text-yellow-800",
  FAILED: "bg-red-100 text-red-800",
};

const FLAG_COLORS: Record<string, string> = {
  LENGTH_SHORT: "bg-orange-100 text-orange-700",
  LENGTH_LONG: "bg-orange-100 text-orange-700",
  QUALITY_LOW: "bg-red-100 text-red-700",
  COHERENCE: "bg-purple-100 text-purple-700",
};

function getFlagColor(flag: string): string {
  return FLAG_COLORS[flag] || "bg-gray-100 text-gray-700";
}

export default function ChaptersPage() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const [chapters, setChapters] = useState<Chapter[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    api.getChapters(id).then(async (res) => {
      if (res.ok) {
        const data = await res.json();
        setChapters(Array.isArray(data) ? data : data.items ?? []);
      } else if (res.status === 401) {
        router.push("/login");
      }
      setLoading(false);
    });
  }, [id, router]);

  if (loading) return <div className="text-center py-12 text-gray-500">Loading...</div>;

  return (
    <div className="max-w-5xl mx-auto p-6">
      <div className="mb-6 flex items-center gap-2">
        <Link href={`/tasks/${id}`} className="text-gray-500 hover:text-gray-700 text-sm">
          ← Task Detail
        </Link>
        <h1 className="text-2xl font-bold text-gray-800 ml-2">Chapter Review</h1>
      </div>

      <div className="bg-white shadow-md rounded-lg overflow-hidden">
        <table className="w-full text-sm">
          <thead className="bg-gray-50 border-b border-gray-200">
            <tr>
              <th className="text-left px-4 py-3 font-medium text-gray-600 w-16">Ch #</th>
              <th className="text-left px-4 py-3 font-medium text-gray-600">Title</th>
              <th className="text-right px-4 py-3 font-medium text-gray-600 w-24">Words</th>
              <th className="text-left px-4 py-3 font-medium text-gray-600 w-28">Status</th>
              <th className="text-left px-4 py-3 font-medium text-gray-600">Flags</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-gray-100">
            {chapters.length === 0 && (
              <tr>
                <td colSpan={5} className="text-center py-8 text-gray-400">No chapters found.</td>
              </tr>
            )}
            {chapters.map((ch) => (
              <tr key={ch.chapter_no} className="hover:bg-gray-50 transition-colors">
                <td className="px-4 py-3 font-mono text-gray-500">{ch.chapter_no}</td>
                <td className="px-4 py-3">
                  <Link
                    href={`/tasks/${id}/chapters/${ch.chapter_no}`}
                    className="text-blue-600 hover:underline"
                  >
                    {ch.title || `Chapter ${ch.chapter_no}`}
                  </Link>
                </td>
                <td className="px-4 py-3 text-right text-gray-600">
                  {ch.word_count != null ? ch.word_count.toLocaleString() : "—"}
                </td>
                <td className="px-4 py-3">
                  <span className={`inline-flex px-2 py-0.5 rounded-full text-xs font-medium ${STATUS_COLORS[ch.status] || "bg-gray-100 text-gray-800"}`}>
                    {ch.status}
                  </span>
                </td>
                <td className="px-4 py-3">
                  <div className="flex flex-wrap gap-1">
                    {ch.flags.map((flag) => (
                      <span
                        key={flag}
                        className={`inline-flex px-2 py-0.5 rounded text-xs font-medium ${getFlagColor(flag)}`}
                      >
                        {flag}
                      </span>
                    ))}
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
