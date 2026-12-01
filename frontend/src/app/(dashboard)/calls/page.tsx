"use client";

import React, { useCallback, useEffect, useState } from "react";
import { MagnifyingGlass, PhoneIncoming, PhoneOutgoing, X } from "@phosphor-icons/react";
import { apiFetch } from "@/lib/api";
import { formatDuration, formatINR, formatIST } from "@/lib/format";
import { Badge, callStatusVariant, sentimentVariant } from "@/components/Badge";

interface CallSummary {
  id: string;
  direction: string;
  call_purpose: string;
  call_category: string;
  provider: string;
  customer_name: string | null;
  customer_phone: string | null;
  from_number: string;
  to_number: string;
  status: string;
  duration_seconds: number;
  escalation_requested: boolean;
  human_followup_status: string;
  summary_short: string;
  total_cost_inr: number;
  is_demo: boolean;
  created_at: string;
}

interface CallDetail extends CallSummary {
  escalation_reason: string;
  turns: { id: string; speaker: string; text: string; timestamp_ms: number }[];
  feedback: {
    sentiment: string;
    short_summary: string;
    liked_json: string[];
    disliked_json: string[];
    main_complaint: string;
    suggestions_json: string[];
    topics_json: string[];
    urgency_level: string;
    needs_human_followup: boolean;
    recommended_action: string;
  } | null;
}

export default function CallsPage() {
  const [calls, setCalls] = useState<CallSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [direction, setDirection] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [search, setSearch] = useState("");
  const [selected, setSelected] = useState<CallDetail | null>(null);
  const [loadingDetail, setLoadingDetail] = useState(false);

  const loadCalls = useCallback(async () => {
    setLoading(true);
    try {
      const params = new URLSearchParams();
      if (direction) params.set("direction", direction);
      if (statusFilter) params.set("status", statusFilter);
      if (search.trim()) params.set("search", search.trim());
      const rows = await apiFetch<CallSummary[]>(`/api/calls?${params.toString()}`);
      setCalls(rows);
    } finally {
      setLoading(false);
    }
  }, [direction, statusFilter, search]);

  useEffect(() => {
    loadCalls();
  }, [loadCalls]);

  async function openDetail(callId: string) {
    setLoadingDetail(true);
    try {
      const detail = await apiFetch<CallDetail>(`/api/calls/${callId}`);
      setSelected(detail);
    } finally {
      setLoadingDetail(false);
    }
  }

  async function handleResolve(callId: string) {
    await apiFetch(`/api/calls/${callId}/resolve-followup`, { method: "POST" });
    await openDetail(callId);
    await loadCalls();
  }

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-slate-900">Calls &amp; transcripts</h1>
        <p className="mt-1 text-sm text-slate-600">
          Review inbound and outbound call logs, spoken transcripts, and extracted customer feedback.
        </p>
      </div>

      <div className="flex flex-wrap items-center gap-3 rounded-lg border border-slate-200 bg-white p-3">
        <div className="relative flex-1 min-w-[220px]">
          <MagnifyingGlass size={16} className="absolute left-3 top-2.5 text-slate-400" />
          <input
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search +91 number, summary, or purpose..."
            className="w-full rounded-md border border-slate-200 pl-9 pr-3 py-1.5 text-sm focus:border-slate-900 focus:outline-none"
          />
        </div>

        <select
          value={direction}
          onChange={(e) => setDirection(e.target.value)}
          className="rounded-md border border-slate-200 px-3 py-1.5 text-sm bg-white focus:border-slate-900 focus:outline-none"
        >
          <option value="">All directions</option>
          <option value="inbound">Inbound</option>
          <option value="outbound">Outbound</option>
        </select>

        <select
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          className="rounded-md border border-slate-200 px-3 py-1.5 text-sm bg-white focus:border-slate-900 focus:outline-none"
        >
          <option value="">All statuses</option>
          <option value="completed">Completed</option>
          <option value="escalated">Escalated</option>
          <option value="in_progress">In progress</option>
          <option value="queued">Queued</option>
          <option value="no_answer">No answer</option>
          <option value="busy">Busy</option>
          <option value="failed">Failed</option>
        </select>
      </div>

      <div className="overflow-x-auto rounded-lg border border-slate-200 bg-white">
        <table className="min-w-full divide-y divide-slate-200 text-sm">
          <thead className="bg-slate-50 text-left text-xs font-medium text-slate-500">
            <tr>
              <th className="px-4 py-3">Direction</th>
              <th className="px-4 py-3">Customer / number</th>
              <th className="px-4 py-3">Purpose</th>
              <th className="px-4 py-3">Status</th>
              <th className="px-4 py-3">Duration</th>
              <th className="px-4 py-3">Summary</th>
              <th className="px-4 py-3 text-right">Cost (INR)</th>
              <th className="px-4 py-3">Time (IST)</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-200">
            {loading ? (
              Array.from({ length: 4 }).map((_, i) => (
                <tr key={i}>
                  <td colSpan={8} className="px-4 py-3.5">
                    <div className="h-4 rounded bg-slate-100 animate-pulse" />
                  </td>
                </tr>
              ))
            ) : calls.length === 0 ? (
              <tr>
                <td colSpan={8} className="px-4 py-10 text-center text-sm text-slate-500">
                  No calls match the selected filters.
                </td>
              </tr>
            ) : (
              calls.map((c) => (
                <tr
                  key={c.id}
                  onClick={() => openDetail(c.id)}
                  className="cursor-pointer hover:bg-slate-50 transition-colors duration-200"
                >
                  <td className="px-4 py-3">
                    <span className="inline-flex items-center gap-1.5 text-xs font-medium capitalize text-slate-700">
                      {c.direction === "inbound" ? (
                        <PhoneIncoming size={14} className="text-[#0f5132]" />
                      ) : (
                        <PhoneOutgoing size={14} className="text-slate-700" />
                      )}
                      {c.direction}
                    </span>
                  </td>
                  <td className="px-4 py-3">
                    <div className="font-medium text-slate-900 flex items-center gap-2">
                      <span>{c.customer_name || c.from_number || c.to_number}</span>
                      {c.is_demo && <Badge variant="demo">DEMO</Badge>}
                    </div>
                    <div className="text-xs font-mono tabular-nums text-slate-500">
                      {c.customer_phone || (c.direction === "inbound" ? c.from_number : c.to_number)}
                    </div>
                  </td>
                  <td className="px-4 py-3 text-xs capitalize text-slate-700">
                    {c.call_purpose.replace("_", " ")}
                  </td>
                  <td className="px-4 py-3">
                    <Badge variant={callStatusVariant(c.status)}>{c.status}</Badge>
                  </td>
                  <td className="px-4 py-3 font-mono tabular-nums text-xs text-slate-700">
                    {formatDuration(c.duration_seconds)}
                  </td>
                  <td className="px-4 py-3 max-w-xs truncate text-xs text-slate-600">
                    {c.summary_short || "—"}
                  </td>
                  <td className="px-4 py-3 text-right font-mono tabular-nums text-xs text-slate-800">
                    {formatINR(c.total_cost_inr)}
                  </td>
                  <td className="px-4 py-3 font-mono tabular-nums text-xs text-slate-500">
                    {formatIST(c.created_at)}
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>

      {(selected || loadingDetail) && (
        <div className="fixed inset-0 z-50 flex justify-end bg-slate-950/35">
          <div className="w-full max-w-2xl bg-white h-full overflow-y-auto border-l border-slate-200 p-6 space-y-6">
            <div className="flex items-start justify-between border-b border-slate-200 pb-4">
              <div>
                <h2 className="text-lg font-semibold tracking-tight text-slate-900">
                  {selected?.customer_name || selected?.from_number || "Call detail"}
                </h2>
                <p className="mt-0.5 text-xs font-mono tabular-nums text-slate-500">
                  {selected?.provider?.toUpperCase()} · {formatIST(selected?.created_at)} ·{" "}
                  {formatDuration(selected?.duration_seconds)} · {formatINR(selected?.total_cost_inr)}
                </p>
              </div>
              <button
                onClick={() => setSelected(null)}
                aria-label="Close detail panel"
                className="rounded p-1.5 text-slate-500 hover:bg-slate-100"
              >
                <X size={18} />
              </button>
            </div>

            {loadingDetail || !selected ? (
              <div className="space-y-3">
                <div className="h-24 rounded-md bg-slate-100 animate-pulse" />
                <div className="h-40 rounded-md bg-slate-100 animate-pulse" />
              </div>
            ) : (
              <>
                {selected.human_followup_status === "open" && (
                  <div className="flex items-center justify-between gap-4 rounded-md border border-amber-200 bg-amber-50 p-3.5 text-xs text-amber-900">
                    <div>
                      <strong>Human follow-up required:</strong>{" "}
                      {selected.escalation_reason || selected.feedback?.recommended_action}
                    </div>
                    <button
                      onClick={() => handleResolve(selected.id)}
                      className="rounded bg-[#0f5132] px-3 py-1.5 font-medium text-white hover:bg-[#0c4128] shrink-0"
                    >
                      Mark resolved
                    </button>
                  </div>
                )}

                {selected.feedback && (
                  <div className="rounded-lg border border-slate-200 bg-slate-50 p-4 space-y-3">
                    <div className="flex items-center justify-between">
                      <h3 className="text-sm font-semibold text-slate-900">Feedback intelligence</h3>
                      <div className="flex items-center gap-2">
                        <Badge variant={sentimentVariant(selected.feedback.sentiment)}>
                          {selected.feedback.sentiment}
                        </Badge>
                        <Badge variant="neutral">Urgency: {selected.feedback.urgency_level}</Badge>
                      </div>
                    </div>
                    <p className="text-sm text-slate-700 text-pretty">{selected.feedback.short_summary}</p>
                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
                      <div className="rounded bg-white border border-slate-200 p-3">
                        <div className="font-semibold text-[#0f5132] mb-1">Liked</div>
                        <p className="text-slate-600">
                          {selected.feedback.liked_json.length ? selected.feedback.liked_json.join(", ") : "None noted"}
                        </p>
                      </div>
                      <div className="rounded bg-white border border-slate-200 p-3">
                        <div className="font-semibold text-rose-700 mb-1">Main complaint</div>
                        <p className="text-slate-600">
                          {selected.feedback.main_complaint ||
                            selected.feedback.disliked_json.join(", ") ||
                            "None noted"}
                        </p>
                      </div>
                      <div className="rounded bg-white border border-slate-200 p-3">
                        <div className="font-semibold text-slate-800 mb-1">Suggestions</div>
                        <p className="text-slate-600">
                          {selected.feedback.suggestions_json.length
                            ? selected.feedback.suggestions_json.join(", ")
                            : "None noted"}
                        </p>
                      </div>
                      <div className="rounded bg-white border border-slate-200 p-3">
                        <div className="font-semibold text-slate-800 mb-1">Recommended action</div>
                        <p className="text-slate-600">{selected.feedback.recommended_action || "None"}</p>
                      </div>
                    </div>
                  </div>
                )}

                <div>
                  <h3 className="text-sm font-semibold text-slate-900 mb-3">Transcript</h3>
                  {selected.turns.length === 0 ? (
                    <div className="rounded-md border border-slate-200 p-4 text-xs text-slate-500">
                      No transcript recorded for this call.
                    </div>
                  ) : (
                    <div className="space-y-2.5">
                      {selected.turns.map((turn) => (
                        <div
                          key={turn.id}
                          className={`rounded-md p-3 text-sm border ${
                            turn.speaker === "agent"
                              ? "bg-white border-slate-200"
                              : "bg-slate-50 border-slate-200"
                          }`}
                        >
                          <div className="flex items-center justify-between text-xs font-medium text-slate-500 mb-1">
                            <span>{turn.speaker === "agent" ? "AI representative" : "Customer"}</span>
                            <span className="font-mono tabular-nums">{Math.round(turn.timestamp_ms / 1000)}s</span>
                          </div>
                          <p className="text-slate-800 text-pretty">{turn.text}</p>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              </>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
