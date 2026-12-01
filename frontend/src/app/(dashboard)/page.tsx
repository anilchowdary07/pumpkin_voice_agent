"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import {
  CheckCircle,
  Database,
  DownloadSimple,
  PhoneIncoming,
  PhoneOutgoing,
  Trash,
  WarningCircle,
} from "@phosphor-icons/react";
import { apiFetch, downloadExcelReport } from "@/lib/api";
import { formatDuration, formatINR, formatIST } from "@/lib/format";
import { Badge, callStatusVariant } from "@/components/Badge";

interface OverviewStats {
  total_inbound_calls: number;
  total_outbound_calls: number;
  completed_calls: number;
  missed_calls: number;
  failed_calls: number;
  avg_duration_seconds: number;
  feedback_collected: number;
  complaints_identified: number;
  calls_requiring_human_attention: number;
  total_estimated_cost_inr: number;
  has_demo_data: boolean;
}

interface AttentionCall {
  id: string;
  direction: string;
  customer_name: string | null;
  customer_phone: string | null;
  from_number: string;
  to_number: string;
  status: string;
  escalation_reason: string;
  summary_short: string;
  human_followup_status: string;
  is_demo: boolean;
  created_at: string;
}

interface SentimentSummary {
  total_feedbacks: number;
  sentiment_breakdown: { positive: number; mixed: number; neutral: number; negative: number };
  top_complaints: { label: string; count: number }[];
}

export default function OverviewPage() {
  const [stats, setStats] = useState<OverviewStats | null>(null);
  const [attentionCalls, setAttentionCalls] = useState<AttentionCall[]>([]);
  const [sentiment, setSentiment] = useState<SentimentSummary | null>(null);
  const [loading, setLoading] = useState(true);
  const [busyDemo, setBusyDemo] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [overview, attn, fb] = await Promise.all([
        apiFetch<OverviewStats>("/api/calls/overview"),
        apiFetch<AttentionCall[]>("/api/calls?needs_attention=true"),
        apiFetch<SentimentSummary>("/api/analytics/feedback"),
      ]);
      setStats(overview);
      setAttentionCalls(attn.filter((c) => c.human_followup_status !== "resolved"));
      setSentiment(fb);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load overview metrics.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadData();
  }, [loadData]);

  async function handleLoadDemo() {
    setBusyDemo(true);
    try {
      await apiFetch("/api/demo/load", { method: "POST" });
      await loadData();
    } finally {
      setBusyDemo(false);
    }
  }

  async function handleClearDemo() {
    setBusyDemo(true);
    try {
      await apiFetch("/api/demo/clear", { method: "DELETE" });
      await loadData();
    } finally {
      setBusyDemo(false);
    }
  }

  async function handleResolve(callId: string) {
    await apiFetch(`/api/calls/${callId}/resolve-followup`, { method: "POST" });
    await loadData();
  }

  if (loading) {
    return (
      <div className="space-y-6">
        <div className="h-28 rounded-lg border border-slate-200 bg-white animate-pulse" />
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
          <div className="lg:col-span-7 h-72 rounded-lg border border-slate-200 bg-white animate-pulse" />
          <div className="lg:col-span-5 h-72 rounded-lg border border-slate-200 bg-white animate-pulse" />
        </div>
      </div>
    );
  }

  if (error) {
    return (
      <div className="rounded-lg border border-rose-200 bg-rose-50 p-4 text-sm text-rose-800">
        {error}
      </div>
    );
  }

  const totalCalls = (stats?.total_inbound_calls || 0) + (stats?.total_outbound_calls || 0);
  const fbTotal = sentiment?.total_feedbacks || 0;
  const sb = sentiment?.sentiment_breakdown || { positive: 0, mixed: 0, neutral: 0, negative: 0 };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-slate-900 text-balance">
            Voice operations overview
          </h1>
          <p className="mt-1 text-sm text-slate-600 text-pretty">
            Live inbound and outbound call activity, human escalations, and estimated India carrier spend.
          </p>
        </div>

        <div className="flex items-center gap-2.5">
          {totalCalls > 0 && (
            <button
              onClick={() => downloadExcelReport(true)}
              className="inline-flex items-center gap-1.5 rounded-md border border-slate-300 bg-white px-3 py-2 text-xs font-medium text-slate-800 hover:bg-slate-50 active:scale-[0.98] transition-all duration-300"
            >
              <DownloadSimple size={15} />
              Export Excel
            </button>
          )}
          {stats?.has_demo_data ? (
            <button
              onClick={handleClearDemo}
              disabled={busyDemo}
              className="inline-flex items-center gap-1.5 rounded-md border border-stone-300 bg-stone-100 px-3 py-2 text-xs font-medium text-stone-800 hover:bg-stone-200 active:scale-[0.98] transition-all duration-300"
            >
              <Trash size={14} />
              Clear demo dataset
            </button>
          ) : (
            <button
              onClick={handleLoadDemo}
              disabled={busyDemo}
              className="inline-flex items-center gap-1.5 rounded-md border border-slate-300 bg-white px-3 py-2 text-xs font-medium text-slate-800 hover:bg-slate-50 active:scale-[0.98] transition-all duration-300"
            >
              <Database size={14} />
              Load demo dataset
            </button>
          )}
        </div>
      </div>

      {stats?.has_demo_data && (
        <div className="rounded-lg border border-stone-300 bg-stone-100 px-4 py-2.5 text-xs text-stone-800 flex items-center justify-between gap-3">
          <span>
            Sample records labeled <Badge variant="demo">DEMO</Badge> are active for exploration and excluded when filtering real calls.
          </span>
          <Link href="/settings" className="font-medium text-slate-900 underline underline-offset-2 shrink-0">
            Connect live number
          </Link>
        </div>
      )}

      {/* Unified Operational Ledger Strip (replaces generic 10-card AI grid) */}
      <section className="rounded-lg border border-slate-200 bg-white overflow-hidden">
        <div className="grid grid-cols-2 sm:grid-cols-5 divide-y sm:divide-y-0 sm:divide-x divide-slate-200">
          <div className="p-4">
            <div className="flex items-center justify-between text-xs font-medium text-slate-500">
              <span>Incoming calls</span>
              <PhoneIncoming size={14} className="text-slate-400" />
            </div>
            <div className="mt-2 text-2xl font-semibold tabular-nums text-slate-900">
              {stats?.total_inbound_calls ?? 0}
            </div>
          </div>
          <div className="p-4">
            <div className="flex items-center justify-between text-xs font-medium text-slate-500">
              <span>Outgoing calls</span>
              <PhoneOutgoing size={14} className="text-slate-400" />
            </div>
            <div className="mt-2 text-2xl font-semibold tabular-nums text-slate-900">
              {stats?.total_outbound_calls ?? 0}
            </div>
          </div>
          <div className="p-4">
            <div className="flex items-center justify-between text-xs font-medium text-slate-500">
              <span>Completed</span>
              <CheckCircle size={14} className="text-[#0f5132]" />
            </div>
            <div className="mt-2 text-2xl font-semibold tabular-nums text-[#0f5132]">
              {stats?.completed_calls ?? 0}
            </div>
          </div>
          <div className="p-4">
            <div className="text-xs font-medium text-slate-500">Missed or unanswered</div>
            <div className="mt-2 text-2xl font-semibold tabular-nums text-amber-700">
              {stats?.missed_calls ?? 0}
            </div>
          </div>
          <div className="p-4 col-span-2 sm:col-span-1">
            <div className="text-xs font-medium text-slate-500">Failed</div>
            <div className="mt-2 text-2xl font-semibold tabular-nums text-rose-700">
              {stats?.failed_calls ?? 0}
            </div>
          </div>
        </div>

        <div className="border-t border-slate-200 bg-slate-50/70 grid grid-cols-2 sm:grid-cols-5 divide-y sm:divide-y-0 sm:divide-x divide-slate-200">
          <div className="px-4 py-3">
            <div className="text-xs text-slate-500">Avg duration</div>
            <div className="mt-0.5 text-base font-semibold tabular-nums text-slate-900">
              {formatDuration(stats?.avg_duration_seconds)}
            </div>
          </div>
          <div className="px-4 py-3">
            <div className="text-xs text-slate-500">Feedback analyzed</div>
            <div className="mt-0.5 text-base font-semibold tabular-nums text-slate-900">
              {stats?.feedback_collected ?? 0}
            </div>
          </div>
          <div className="px-4 py-3">
            <div className="text-xs text-slate-500">Complaints found</div>
            <div className="mt-0.5 text-base font-semibold tabular-nums text-slate-900">
              {stats?.complaints_identified ?? 0}
            </div>
          </div>
          <div className="px-4 py-3">
            <div className="text-xs text-slate-500">Human attention</div>
            <div className="mt-0.5 text-base font-semibold tabular-nums text-rose-700">
              {stats?.calls_requiring_human_attention ?? 0}
            </div>
          </div>
          <div className="px-4 py-3 col-span-2 sm:col-span-1">
            <div className="text-xs text-slate-500">Est. India spend</div>
            <div className="mt-0.5 text-base font-semibold font-mono tabular-nums text-slate-900">
              {formatINR(stats?.total_estimated_cost_inr)}
            </div>
          </div>
        </div>
      </section>

      {totalCalls === 0 ? (
        <section className="rounded-lg border border-slate-200 bg-white p-8">
          <div className="max-w-xl">
            <h2 className="text-lg font-semibold tracking-tight text-slate-900">
              Workspace ready for Indian telephony
            </h2>
            <p className="mt-1.5 text-sm text-slate-600 text-pretty">
              No calls have been logged in this workspace yet. Add an Exotel, Plivo India, or Vobiz line to handle live inbound calls, import consented customers for outbound campaigns, or load sample clinic calls to review transcripts.
            </p>
            <div className="mt-5 flex flex-wrap gap-3">
              <Link
                href="/settings"
                className="rounded-md bg-slate-900 px-3.5 py-2 text-sm font-medium text-white hover:bg-slate-800 transition-colors duration-300"
              >
                Configure AI &amp; telephony
              </Link>
              <Link
                href="/customers"
                className="rounded-md border border-slate-300 bg-white px-3.5 py-2 text-sm font-medium text-slate-800 hover:bg-slate-50 transition-colors duration-300"
              >
                Import customers
              </Link>
            </div>
          </div>
        </section>
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
          {/* Left 7 cols: Escalations & Attention Queue */}
          <section className="lg:col-span-7 rounded-lg border border-slate-200 bg-white">
            <div className="flex items-center justify-between border-b border-slate-200 px-5 py-3.5">
              <div>
                <h2 className="text-sm font-semibold text-slate-900">Human attention queue</h2>
                <p className="text-xs text-slate-500">Open escalations, complaints, and requested callbacks.</p>
              </div>
              <Link
                href="/calls"
                className="text-xs font-medium text-slate-700 hover:text-slate-900 underline underline-offset-2"
              >
                All calls
              </Link>
            </div>

            {attentionCalls.length === 0 ? (
              <div className="p-6 text-sm text-slate-500">
                No open escalations or pending callbacks.
              </div>
            ) : (
              <div className="divide-y divide-slate-200">
                {attentionCalls.map((call) => (
                  <div
                    key={call.id}
                    className="flex flex-wrap items-start justify-between gap-4 px-5 py-4 hover:bg-slate-50/70 transition-colors duration-300"
                  >
                    <div className="min-w-0 flex-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <WarningCircle size={15} className="text-amber-700 shrink-0" />
                        <span className="text-sm font-medium text-slate-900">
                          {call.customer_name || call.from_number || call.to_number}
                        </span>
                        <Badge variant={callStatusVariant(call.status)}>{call.status}</Badge>
                        {call.is_demo && <Badge variant="demo">DEMO</Badge>}
                      </div>
                      <p className="mt-1 text-xs text-slate-600 text-pretty">
                        {call.escalation_reason || call.summary_short || "Human follow-up requested"}
                      </p>
                      <p className="mt-1 text-xs font-mono tabular-nums text-slate-400">
                        {formatIST(call.created_at)}
                      </p>
                    </div>
                    <div className="flex items-center gap-2 shrink-0">
                      <Link
                        href={`/calls?selected=${call.id}`}
                        className="rounded border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
                      >
                        Review
                      </Link>
                      <button
                        onClick={() => handleResolve(call.id)}
                        className="rounded bg-[#0f5132] px-2.5 py-1.5 text-xs font-medium text-white hover:bg-[#0c4128] active:scale-[0.98] transition-all duration-300"
                      >
                        Resolve
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </section>

          {/* Right 5 cols: Sentiment Breakdown & Frequent Complaints */}
          <section className="lg:col-span-5 rounded-lg border border-slate-200 bg-white p-5 space-y-5">
            <div className="flex items-center justify-between">
              <div>
                <h2 className="text-sm font-semibold text-slate-900">Sentiment distribution</h2>
                <p className="text-xs text-slate-500">Extracted across {fbTotal} analyzed calls</p>
              </div>
              <Link
                href="/analytics"
                className="text-xs font-medium text-slate-700 hover:text-slate-900 underline underline-offset-2"
              >
                Full report
              </Link>
            </div>

            <div className="space-y-3">
              {[
                { label: "Positive", count: sb.positive, bar: "bg-[#0f5132]" },
                { label: "Mixed", count: sb.mixed, bar: "bg-amber-600" },
                { label: "Neutral", count: sb.neutral, bar: "bg-slate-400" },
                { label: "Negative", count: sb.negative, bar: "bg-rose-600" },
              ].map((row) => {
                const pct = fbTotal > 0 ? Math.round((row.count / fbTotal) * 100) : 0;
                return (
                  <div key={row.label} className="space-y-1">
                    <div className="flex items-center justify-between text-xs">
                      <span className="font-medium text-slate-700">{row.label}</span>
                      <span className="font-mono tabular-nums text-slate-600">
                        {row.count} ({pct}%)
                      </span>
                    </div>
                    <div className="h-2 w-full rounded bg-slate-100 overflow-hidden">
                      <div
                        className={`h-full ${row.bar} transition-all duration-500 ease-[cubic-bezier(0.22,1,0.36,1)]`}
                        style={{ width: `${pct}%` }}
                      />
                    </div>
                  </div>
                );
              })}
            </div>

            <div className="border-t border-slate-200 pt-4">
              <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-500 mb-2.5">
                Top complaints
              </h3>
              {sentiment?.top_complaints?.length ? (
                <ul className="space-y-2 text-xs">
                  {sentiment.top_complaints.slice(0, 4).map((c) => (
                    <li key={c.label} className="flex items-center justify-between gap-2">
                      <span className="text-slate-700 truncate">{c.label}</span>
                      <span className="font-mono tabular-nums font-medium text-slate-900">{c.count}</span>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="text-xs text-slate-500">No recurring complaints identified.</p>
              )}
            </div>
          </section>
        </div>
      )}
    </div>
  );
}
