"use client";
import { useEffect, useState, FormEvent } from "react";
import { useRouter } from "next/navigation";
import { api } from "@/lib/api";
import AppShell from "@/components/AppShell";

interface User {
  id: string;
  email: string;
  role: string;
  created_at: string;
}

export default function AdminUsersPage() {
  const router = useRouter();
  const [users, setUsers] = useState<User[]>([]);
  const [loading, setLoading] = useState(true);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [role, setRole] = useState("user");
  const [creating, setCreating] = useState(false);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");
  const [showForm, setShowForm] = useState(false);

  async function loadUsers() {
    const res = await api.getUsers();
    if (res.ok) {
      const data = await res.json();
      setUsers(Array.isArray(data) ? data : data.items ?? []);
    } else if (res.status === 401 || res.status === 403) {
      router.push("/dashboard");
    }
    setLoading(false);
  }

  useEffect(() => { loadUsers(); }, []);

  async function handleCreate(e: FormEvent) {
    e.preventDefault();
    setError("");
    setSuccess("");
    setCreating(true);
    try {
      const res = await api.createUser(email, password, role);
      if (res.ok) {
        setSuccess("User created successfully.");
        setEmail("");
        setPassword("");
        setRole("user");
        setShowForm(false);
        await loadUsers();
      } else {
        const data = await res.json().catch(() => ({}));
        setError(data.detail || "Failed to create user.");
      }
    } catch {
      setError("Network error.");
    } finally {
      setCreating(false);
    }
  }

  return (
    <AppShell
      crumbs={[{ label: "Dashboard", href: "/dashboard" }, { label: "Admin" }, { label: "用户管理" }]}
    >
      <div style={{ padding: 22, display: "flex", flexDirection: "column", gap: 16 }}>
        {/* Header */}
        <div style={{ display: "flex", alignItems: "flex-end", gap: 16 }}>
          <div>
            <div
              className="mono"
              style={{ fontSize: 10.5, letterSpacing: "0.12em", color: "var(--fg-mute)", textTransform: "uppercase" }}
            >
              Admin / Users
            </div>
            <h1 style={{ margin: "4px 0 0", fontSize: 22, fontWeight: 600 }}>用户管理</h1>
          </div>
          <div style={{ flex: 1 }} />
          <button className="btn primary" onClick={() => setShowForm(!showForm)}>
            {showForm ? "取消" : "+ 新建用户"}
          </button>
        </div>

        {/* Create user form */}
        {showForm && (
          <div className="card">
            <div className="card-h">
              <span className="t">新建用户</span>
            </div>
            <div className="card-b">
              <form
                onSubmit={handleCreate}
                style={{ display: "grid", gridTemplateColumns: "1fr 1fr 1fr", gap: 12 }}
              >
                <div style={{ display: "flex", flexDirection: "column", gap: 4 }}>
                  <label
                    className="mono"
                    style={{ fontSize: 10, color: "var(--fg-mute)", textTransform: "uppercase", letterSpacing: "0.06em" }}
                    htmlFor="new-email"
                  >
                    Email <span style={{ color: "var(--danger)" }}>*</span>
                  </label>
                  <input
                    id="new-email"
                    type="email"
                    required
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    className="input"
                    placeholder="user@example.com"
                  />
                </div>
                <div style={{ display: "flex", flexDirection: "column", gap: 4 }}>
                  <label
                    className="mono"
                    style={{ fontSize: 10, color: "var(--fg-mute)", textTransform: "uppercase", letterSpacing: "0.06em" }}
                    htmlFor="new-password"
                  >
                    Password <span style={{ color: "var(--danger)" }}>*</span>
                  </label>
                  <input
                    id="new-password"
                    type="password"
                    required
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    className="input"
                    placeholder="••••••••"
                  />
                </div>
                <div style={{ display: "flex", flexDirection: "column", gap: 4 }}>
                  <label
                    className="mono"
                    style={{ fontSize: 10, color: "var(--fg-mute)", textTransform: "uppercase", letterSpacing: "0.06em" }}
                    htmlFor="new-role"
                  >
                    Role
                  </label>
                  <select
                    id="new-role"
                    value={role}
                    onChange={(e) => setRole(e.target.value)}
                    className="input"
                    style={{ background: "var(--bg-elev)" }}
                  >
                    <option value="user">user</option>
                    <option value="admin">admin</option>
                  </select>
                </div>

                <div
                  style={{ gridColumn: "1 / -1", display: "flex", flexDirection: "column", gap: 8, marginTop: 4 }}
                >
                  {error && (
                    <div className="pill danger" style={{ padding: "8px 10px", fontSize: 11, whiteSpace: "normal" }}>
                      {error}
                    </div>
                  )}
                  {success && (
                    <div className="pill success" style={{ padding: "8px 10px", fontSize: 11 }}>
                      {success}
                    </div>
                  )}
                  <div style={{ display: "flex", justifyContent: "flex-end", gap: 10 }}>
                    <button type="button" className="btn" onClick={() => setShowForm(false)}>
                      取消
                    </button>
                    <button type="submit" className="btn primary" disabled={creating}>
                      {creating ? "创建中…" : "创建用户"}
                    </button>
                  </div>
                </div>
              </form>
            </div>
          </div>
        )}

        {/* Users table */}
        <div className="card" style={{ overflow: "hidden" }}>
          {loading ? (
            <div
              style={{ padding: 40, textAlign: "center", color: "var(--fg-mute)", fontFamily: "var(--font-mono)", fontSize: 12 }}
            >
              Loading…
            </div>
          ) : (
            <table className="tbl">
              <thead>
                <tr>
                  <th>Email</th>
                  <th style={{ width: 120 }}>Role</th>
                  <th style={{ width: 160 }}>Created</th>
                </tr>
              </thead>
              <tbody>
                {users.length === 0 && (
                  <tr>
                    <td colSpan={3} style={{ textAlign: "center", padding: 40, color: "var(--fg-mute)" }}>
                      暂无用户
                    </td>
                  </tr>
                )}
                {users.map((u) => (
                  <tr key={u.id} style={{ cursor: "default" }} onClick={(e) => e.stopPropagation()}>
                    <td style={{ color: "var(--fg)" }}>{u.email}</td>
                    <td>
                      <span className={`pill ${u.role === "admin" ? "active" : "neutral"}`}>
                        {u.role}
                      </span>
                    </td>
                    <td className="mono tnum" style={{ fontSize: 11, color: "var(--fg-mute)" }}>
                      {new Date(u.created_at).toLocaleDateString("zh-CN")}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      </div>
    </AppShell>
  );
}
