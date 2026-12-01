"use client";

import React, { useState } from "react";
import { useRouter } from "next/navigation";
import { LockKey, PhoneCall } from "@phosphor-icons/react";
import { apiFetch, setStoredToken } from "@/lib/api";

export default function LoginPage() {
  const router = useRouter();
  const [mode, setMode] = useState<"login" | "register">("login");
  const [businessName, setBusinessName] = useState("");
  const [industry, setIndustry] = useState("Healthcare / Clinic");
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setLoading(true);
    setError(null);
    try {
      const path = mode === "register" ? "/api/auth/register" : "/api/auth/login";
      const body =
        mode === "register"
          ? { business_name: businessName, industry, full_name: fullName, email, password }
          : { email, password };
      const res = await apiFetch<{ access_token: string }>(path, {
        method: "POST",
        body: JSON.stringify(body),
      });
      setStoredToken(res.access_token);
      router.push("/");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Authentication failed. Check your credentials.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <main className="min-h-dvh flex items-center justify-center bg-[#f7f8fa] px-4 py-12">
      <div className="w-full max-w-md rounded-lg border border-slate-200 bg-white p-8">
        <div className="flex items-center gap-3 mb-7">
          <div className="flex h-9 w-9 items-center justify-center rounded bg-slate-900 text-white">
            <PhoneCall size={18} weight="bold" />
          </div>
          <div>
            <h1 className="text-lg font-semibold tracking-tight text-slate-900">
              Pumpkin Voice Agent
            </h1>
            <p className="text-xs text-slate-500">India business phone operations</p>
          </div>
        </div>

        <div className="grid grid-cols-2 gap-1 rounded-md bg-slate-100 p-1 mb-6 text-sm">
          <button
            type="button"
            onClick={() => {
              setMode("login");
              setError(null);
            }}
            className={`rounded py-1.5 font-medium transition-all duration-300 ${
              mode === "login" ? "bg-white text-slate-900 border border-slate-200" : "text-slate-600"
            }`}
          >
            Sign in
          </button>
          <button
            type="button"
            onClick={() => {
              setMode("register");
              setError(null);
            }}
            className={`rounded py-1.5 font-medium transition-all duration-300 ${
              mode === "register" ? "bg-white text-slate-900 border border-slate-200" : "text-slate-600"
            }`}
          >
            Create workspace
          </button>
        </div>

        {error && (
          <div className="mb-4 rounded-md border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-800">
            {error}
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-4">
          {mode === "register" && (
            <>
              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1">Business name</label>
                <input
                  required
                  value={businessName}
                  onChange={(e) => setBusinessName(e.target.value)}
                  placeholder="Apollo Dental Bengaluru"
                  className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:border-slate-900 focus:outline-none"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1">Industry</label>
                <input
                  required
                  value={industry}
                  onChange={(e) => setIndustry(e.target.value)}
                  className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:border-slate-900 focus:outline-none"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1">Your full name</label>
                <input
                  required
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  placeholder="Anil Chowdary"
                  className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:border-slate-900 focus:outline-none"
                />
              </div>
            </>
          )}

          <div>
            <label className="block text-xs font-medium text-slate-700 mb-1">Work email</label>
            <input
              type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="you@company.in"
              className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:border-slate-900 focus:outline-none"
            />
          </div>

          <div>
            <label className="block text-xs font-medium text-slate-700 mb-1">Password</label>
            <input
              type="password"
              required
              minLength={8}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="Minimum 8 characters"
              className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:border-slate-900 focus:outline-none"
            />
          </div>

          <button
            type="submit"
            disabled={loading}
            className="w-full rounded-md bg-slate-900 py-2.5 px-3 text-sm font-semibold text-white hover:bg-slate-800 active:scale-[0.98] disabled:opacity-60 transition-all duration-300 ease-[cubic-bezier(0.22,1,0.36,1)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-slate-900 focus-visible:ring-offset-2"
          >
            {loading
              ? "Authenticating..."
              : mode === "register"
              ? "Create isolated workspace"
              : "Sign in to workspace"}
          </button>
        </form>

        <div className="mt-6 flex items-start gap-2.5 rounded-md bg-slate-50 p-3 text-xs text-slate-600 border border-slate-200">
          <LockKey size={16} className="text-[#0f5132] shrink-0 mt-0.5" />
          <span>
            Tenant-isolated workspaces with TRAI DND &amp; IST outbound guardrails, Gemini Live streaming, and structured call audits.
          </span>
        </div>
      </div>
    </main>
  );
}
