"use client";

import React, { useCallback, useEffect, useState } from "react";
import { DownloadSimple } from "@phosphor-icons/react";
import { apiFetch, downloadExcelReport } from "@/lib/api";
import { formatIST } from "@/lib/format";
import { Badge, sentimentVariant } from "@/components/Badge";

interface AnalyticsData {
  total_feedbacks: number;
  sentiment_breakdown: { positive: number; mixed: number; neutral: number; negative: number };
  top_complaints: { label: string; count: number }[];
  top_suggestions: { label: string; count: number }[];
  top_topics: { label: string; count: number }[];
  daily_trends: { date: string; positive: number; mixed: number; neutral: number; negative: number; total: number }[];
  recent_items: {
    id: string;
    call_id: string;
    sentiment: string;
    short_summary: string;
    liked: string[];
    disliked: string[];
    main_complaint: string;
    suggestions: string[];
    topics: string[];
    urgency_level: string;
    needs_human_followup: boolean;
    recommended_action: string;
    is_demo: boolean;
    created_at: string;
  }[];
}

export default function AnalyticsPage() {
  const [data, setData] = useState<AnalyticsData | null>(null);
  const [loading, setLoading] = useState(true);
  const [downloading, setDownloading] = useState(false);

  const loadAnalytics = useCallback(async () => {
    setLoading(true);
    try {
      const res = await apiFetch<AnalyticsData>("/api/analytics/feedback");
      setData(res);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadAnalytics();
  }, [loadAnalytics]);

  async function handleDownloadExcel() {
    setDownloading(true);
    try {
      await downloadExcelReport(true);
    } finally {
      setDownloading(false);
    }
  }

  if (loading) {
    return (
      <div className="space-y-6">
        <div className="h-24 rounded-lg border border-slate-200 bg-white animate-pulse" />
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          <div className="h-44 rounded-lg border border-slate-200 bg-white animate-pulse" />
          <div className="h-44 rounded-lg border border-slate-200 bg-white animate-pulse" />
          <div className="h-44 rounded-lg border border-slate-200 bg-white animate-pulse" />
        </div>
      </div>
    );
  }

  const total = data?.total_feedbacks || 0;
  const sb = data?.sentiment_breakdown || { positive: 0, mixed: 0, neutral: 0, negative: 0 };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-slate-900">Feedback intelligence</h1>
          <p className="mt-1 text-sm text-slate-600">
            Structured opinion extraction distinguishing positive, mixed, neutral, and negative customer feedback.
          </p>
        </div>

        <button
          onClick={handleDownloadExcel}
          disabled={downloading}
          className="inline-flex items-center gap-2 rounded-md bg-slate-900 px-3.5 py-2 text-xs font-medium text-white hover:bg-slate-800 active:scale-[0.98] disabled:opacity-60 transition-all duration-300"
        >
          <DownloadSimple size={15} />
          {downloading ? "Generating .xlsx..." : "Download Excel (.xlsx)"}
        </button>
      </div>

      <section className="rounded-lg border border-slate-200 bg-white grid grid-cols-2 lg:grid-cols-4 divide-y lg:divide-y-0 lg:divide-x divide-slate-200">
        {[
          { label: "Positive", count: sb.positive, color: "text-[#0f5132]" },
          { label: "Mixed (praise + issue)", count: sb.mixed, color: "text-amber-700" },
          { label: "Neutral", count: sb.neutral, color: "text-slate-700" },
          { label: "Negative", count: sb.negative, color: "text-rose-700" },
        ].map((card) => (
          <div key={card.label} className="p-4">
            <div className="text-xs font-medium text-slate-500">{card.label}</div>
            <div className={`mt-1.5 text-2xl font-semibold tabular-nums ${card.color}`}>{card.count}</div>
            <div className="mt-1 text-xs font-mono tabular-nums text-slate-400">
              {total > 0 ? `${Math.round((card.count / total) * 100)}% of calls` : "0%"}
            </div>
          </div>
        ))}
      </section>

      {total === 0 ? (
        <div className="rounded-lg border border-slate-200 bg-white p-10 text-center text-sm text-slate-500">
          No analyzed calls yet. Completed calls with recorded transcripts are analyzed automatically after hangup.
        </div>
      ) : (
        <>
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
            <div className="rounded-lg border border-slate-200 bg-white p-5">
              <h2 className="text-sm font-semibold text-slate-900 mb-3">Frequent complaints</h2>
              {data?.top_complaints.length ? (
                <ul className="space-y-2.5 text-sm">
                  {data.top_complaints.map((c) => (
                    <li key={c.label} className="flex items-center justify-between gap-2">
                      <span className="text-slate-700 truncate">{c.label}</span>
                      <Badge variant="danger">{c.count}</Badge>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="text-xs text-slate-500">No complaints extracted yet.</p>
              )}
            </div>

            <div className="rounded-lg border border-slate-200 bg-white p-5">
              <h2 className="text-sm font-semibold text-slate-900 mb-3">Customer suggestions</h2>
              {data?.top_suggestions.length ? (
                <ul className="space-y-2.5 text-sm">
                  {data.top_suggestions.map((s) => (
                    <li key={s.label} className="flex items-center justify-between gap-2">
                      <span className="text-slate-700 truncate">{s.label}</span>
                      <Badge variant="neutral">{s.count}</Badge>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="text-xs text-slate-500">No suggestions extracted yet.</p>
              )}
            </div>

            <div className="rounded-lg border border-slate-200 bg-white p-5">
              <h2 className="text-sm font-semibold text-slate-900 mb-3">Recurring topics</h2>
              {data?.top_topics.length ? (
                <div className="flex flex-wrap gap-2">
                  {data.top_topics.map((t) => (
                    <Badge key={t.label} variant="neutral">
                      {t.label} ({t.count})
                    </Badge>
                  ))}
                </div>
              ) : (
                <p className="text-xs text-slate-500">No topics extracted yet.</p>
              )}
            </div>
          </div>

          <div className="rounded-lg border border-slate-200 bg-white">
            <div className="border-b border-slate-200 px-5 py-3.5">
              <h2 className="text-sm font-semibold text-slate-900">Recent feedback extractions</h2>
            </div>
            <div className="divide-y divide-slate-200">
              {data?.recent_items.map((item) => (
                <div key={item.id} className="p-5 space-y-2.5">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <Badge variant={sentimentVariant(item.sentiment)}>{item.sentiment}</Badge>
                      <Badge variant="neutral">Urgency: {item.urgency_level}</Badge>
                      {item.needs_human_followup && <Badge variant="warning">Follow-up needed</Badge>}
                      {item.is_demo && <Badge variant="demo">DEMO</Badge>}
                    </div>
                    <span className="text-xs font-mono tabular-nums text-slate-400">
                      {formatIST(item.created_at)}
                    </span>
                  </div>
                  <p className="text-sm font-medium text-slate-900 text-pretty">{item.short_summary}</p>
                  <div className="grid grid-cols-1 md:grid-cols-3 gap-2 text-xs text-slate-600">
                    <div>
                      <strong className="text-[#0f5132]">Liked:</strong>{" "}
                      {item.liked.length ? item.liked.join(", ") : "—"}
                    </div>
                    <div>
                      <strong className="text-rose-700">Complaint:</strong>{" "}
                      {item.main_complaint || "—"}
                    </div>
                    <div>
                      <strong className="text-slate-900">Next action:</strong>{" "}
                      {item.recommended_action || "—"}
                    </div>
                  </div>
                </div>
              ))}
            </div>
          </div>
        </>
      )}
    </div>
  );
}
