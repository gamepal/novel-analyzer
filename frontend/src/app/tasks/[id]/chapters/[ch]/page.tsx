"use client";
import { useEffect, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import Link from "next/link";
import { api } from "@/lib/api";

interface Version {
  version: number;
  content: string;
  word_count: number | null;
  flags: string[];
  flag_reasons: Record<string, string>;
  is_adopted: boolean;
  created_at: string;
}

const FLAG_COLORS: Record<string, string> = {
  LENGTH_SHORT: "bg-orange-100 text-orange-700",
  LENGTH_LONG: "bg-orange-100 text-orange-700",
  QUALITY_LOW: "bg-red-100 text-red-700",
  COHERENCE: "bg-purple-100 text-purple-700",
};

function getFlagColor(flag: string): string {
  return FLAG_COLORS[flag] || "bg-gray-100 text-gray-700";
}

export default function ChapterDetailPage() {
  const { id, ch } = useParams<{ id: string; ch: string }>();
  const router = useRouter();
  const [versions, setVersions] = useState<Version[]>([]);
  const [selectedVersion, setSelectedVersion] = useState<number | null>(null);
  const [compareVersion, setCompareVersion] = useState<number | null>(null);
  const [loading, setLoading] = useState(true);
  const [adopting, setAdopting] = useState(false);
  const [message, setMessage] = useState("");

  const chapterNo = parseInt(ch, 10);

  useEffect(() => {
    api.getVersions(id, chapterNo).then(async (res) => {
      if (res.ok) {
        const data: Version[] = await res.json();
        setVersions(data);
        const adopted = data.find((v) => v.is_adopted);
        setSelectedVersion(adopted?.version ?? data[data.length - 1]?.version ?? null);
      } else if (res.status === 401) {
        router.push("/login");
      }
      setLoading(false);
    });
  }, [id, chapterNo, router]);

  async function handleAdopt(version: number) {
    setAdopting(true);
    setMessage("");
    try {
      const res = await api.adoptVersion(id, chapterNo, version);
      if (res.ok) {
        setVersions((prev) => prev.map((v) => ({ ...v, is_adopted: v.version === version })));
        setMessage(`Version ${version} adopted successfully.`);
      } else {
        setMessage("Failed to adopt version.");
      }
    } finally {
      setAdopting(false);
    }
  }

  const currentVersion = versions.find((v) => v.version === selectedVersion);
  const compareVersionData = compareVersion != null ? versions.find((v) => v.version === compareVersion) : null;

  if (loading) return <div className="text-center py-12 text-gray-500">Loading...</div>;

  return (
    <div className="max-w-6xl mx-auto p-6">
      <div className="mb-6 flex items-center gap-2">
        <Link href={`/tasks/${id}/chapters`} className="text-gray-500 hover:text-gray-700 text-sm">
          ← Chapters
        </Link>
        <h1 className="text-2xl font-bold text-gray-800 ml-2">Chapter {chapterNo}</h1>
      </div>

      <div className="flex gap-6">
        {/* Sidebar */}
        <div className="w-56 shrink-0 space-y-3">
          <div className="bg-white shadow-md rounded-lg p-4">
            <h2 className="font-semibold text-gray-700 mb-3 text-sm">Versions</h2>
            <div className="space-y-2">
              {versions.map((v) => (
                <div
                  key={v.version}
                  onClick={() => setSelectedVersion(v.version)}
                  className={`cursor-pointer rounded-md px-3 py-2 text-sm transition-colors ${
                    selectedVersion === v.version
                      ? "bg-blue-100 text-blue-800 font-medium"
                      : "hover:bg-gray-100 text-gray-700"
                  }`}
                >
                  <div className="flex items-center justify-between">
                    <span>v{v.version}</span>
                    {v.is_adopted && (
                      <span className="text-xs bg-green-100 text-green-700 px-1.5 py-0.5 rounded">
                        adopted
                      </span>
                    )}
                  </div>
                  <div className="text-xs text-gray-400 mt-0.5">
                    {v.word_count != null ? `${v.word_count.toLocaleString()} words` : ""}
                  </div>
                </div>
              ))}
            </div>

            {versions.length > 1 && (
              <div className="mt-4 pt-3 border-t border-gray-200">
                <label className="block text-xs font-medium text-gray-600 mb-1">Compare with:</label>
                <select
                  value={compareVersion ?? ""}
                  onChange={(e) => setCompareVersion(e.target.value ? parseInt(e.target.value) : null)}
                  className="w-full text-xs border border-gray-300 rounded px-2 py-1"
                >
                  <option value="">None</option>
                  {versions
                    .filter((v) => v.version !== selectedVersion)
                    .map((v) => (
                      <option key={v.version} value={v.version}>
                        v{v.version}
                      </option>
                    ))}
                </select>
              </div>
            )}
          </div>

          {currentVersion && !currentVersion.is_adopted && (
            <button
              onClick={() => handleAdopt(currentVersion.version)}
              disabled={adopting}
              className="w-full bg-green-600 hover:bg-green-700 disabled:bg-green-400 text-white text-sm font-medium py-2 rounded-md transition-colors"
            >
              {adopting ? "Adopting..." : "Adopt This Version"}
            </button>
          )}

          {message && (
            <p className="text-xs text-center text-green-700 bg-green-50 border border-green-200 rounded px-2 py-1.5">
              {message}
            </p>
          )}
        </div>

        {/* Content */}
        <div className={`flex-1 flex gap-4 ${compareVersionData ? "flex-row" : "flex-col"}`}>
          {currentVersion && (
            <div className={`bg-white shadow-md rounded-lg p-5 flex-1 ${compareVersionData ? "min-w-0" : ""}`}>
              <div className="flex items-center justify-between mb-3">
                <h3 className="font-semibold text-gray-700">
                  Version {currentVersion.version}
                  {currentVersion.is_adopted && (
                    <span className="ml-2 text-xs bg-green-100 text-green-700 px-1.5 py-0.5 rounded">
                      adopted
                    </span>
                  )}
                </h3>
                <span className="text-xs text-gray-400">
                  {new Date(currentVersion.created_at).toLocaleString("zh-CN", { hour12: false })}
                </span>
              </div>

              {currentVersion.flags.length > 0 && (
                <div className="mb-3 flex flex-wrap gap-1">
                  {currentVersion.flags.map((flag) => (
                    <span
                      key={flag}
                      title={currentVersion.flag_reasons[flag]}
                      className={`inline-flex px-2 py-0.5 rounded text-xs font-medium cursor-help ${getFlagColor(flag)}`}
                    >
                      {flag}
                    </span>
                  ))}
                </div>
              )}

              {Object.keys(currentVersion.flag_reasons).length > 0 && (
                <div className="mb-3 bg-yellow-50 border border-yellow-200 rounded-md p-3 text-xs text-yellow-800 space-y-1">
                  {Object.entries(currentVersion.flag_reasons).map(([flag, reason]) => (
                    <p key={flag}>
                      <span className="font-medium">{flag}:</span> {reason}
                    </p>
                  ))}
                </div>
              )}

              <div className="text-sm text-gray-700 whitespace-pre-wrap leading-relaxed border-t border-gray-100 pt-3">
                {currentVersion.content}
              </div>
            </div>
          )}

          {compareVersionData && (
            <div className="bg-white shadow-md rounded-lg p-5 flex-1 min-w-0">
              <div className="flex items-center justify-between mb-3">
                <h3 className="font-semibold text-gray-700">
                  Version {compareVersionData.version}
                  {compareVersionData.is_adopted && (
                    <span className="ml-2 text-xs bg-green-100 text-green-700 px-1.5 py-0.5 rounded">
                      adopted
                    </span>
                  )}
                </h3>
                <span className="text-xs text-gray-400">
                  {new Date(compareVersionData.created_at).toLocaleString("zh-CN", { hour12: false })}
                </span>
              </div>

              {compareVersionData.flags.length > 0 && (
                <div className="mb-3 flex flex-wrap gap-1">
                  {compareVersionData.flags.map((flag) => (
                    <span
                      key={flag}
                      className={`inline-flex px-2 py-0.5 rounded text-xs font-medium ${getFlagColor(flag)}`}
                    >
                      {flag}
                    </span>
                  ))}
                </div>
              )}

              <div className="text-sm text-gray-700 whitespace-pre-wrap leading-relaxed border-t border-gray-100 pt-3">
                {compareVersionData.content}
              </div>

              <div className="mt-4">
                <button
                  onClick={() => handleAdopt(compareVersionData.version)}
                  disabled={adopting || compareVersionData.is_adopted}
                  className="bg-green-600 hover:bg-green-700 disabled:bg-green-400 text-white text-sm font-medium px-4 py-1.5 rounded-md transition-colors"
                >
                  {compareVersionData.is_adopted ? "Already Adopted" : "Adopt This Version"}
                </button>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
