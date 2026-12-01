"use client";

import React, { useCallback, useEffect, useState } from "react";
import { PhoneOutgoing, ShieldWarning } from "@phosphor-icons/react";
import { apiFetch } from "@/lib/api";
import { Badge } from "@/components/Badge";

interface Customer {
  id: string;
  full_name: string;
  phone_e164: string;
  preferred_language: string;
  city: string;
  consent_status: string;
  dnd_status: string;
  is_demo: boolean;
}

interface BatchResult {
  campaign_id: string;
  queued_count: number;
  rejected_count: number;
  queued: { call_id: string; customer_name: string; phone: string }[];
  rejected: { customer_name?: string; phone?: string; reason: string }[];
}

export default function OutboundPage() {
  const [customers, setCustomers] = useState<Customer[]>([]);
  const [selectedIds, setSelectedIds] = useState<string[]>([]);
  const [campaignName, setCampaignName] = useState("Post-visit feedback campaign");
  const [callPurpose, setCallPurpose] = useState("feedback");
  const [callCategory, setCallCategory] = useState<"service" | "promotional">("service");
  const [provider, setProvider] = useState("exotel");
  const [scheduledAt, setScheduledAt] = useState("");
  const [customInstructions, setCustomInstructions] = useState(
    "Politely ask about their recent visit, collect honest positive and negative feedback, and check if anything can be improved."
  );
  const [submitting, setSubmitting] = useState(false);
  const [result, setResult] = useState<BatchResult | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadCustomers = useCallback(async () => {
    const rows = await apiFetch<Customer[]>("/api/customers");
    setCustomers(rows);
  }, []);

  useEffect(() => {
    loadCustomers();
  }, [loadCustomers]);

  function toggleSelect(id: string) {
    setSelectedIds((prev) => (prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]));
  }

  function selectAllEligible() {
    const eligible = customers
      .filter(
        (c) =>
          c.consent_status === "opted_in" &&
          !(callCategory === "promotional" && c.dnd_status === "registered_dnd")
      )
      .map((c) => c.id);
    setSelectedIds(eligible);
  }

  async function handleStartCalls(e: React.FormEvent) {
    e.preventDefault();
    if (selectedIds.length === 0) {
      setError("Select at least one customer before queuing calls.");
      return;
    }
    setSubmitting(true);
    setError(null);
    setResult(null);
    try {
      const payload: Record<string, unknown> = {
        customer_ids: selectedIds,
        campaign_name: campaignName,
        call_purpose: callPurpose,
        call_category: callCategory,
        provider,
        custom_instructions: customInstructions,
      };
      if (scheduledAt) {
        payload.scheduled_at = new Date(scheduledAt).toISOString();
      }
      const res = await apiFetch<BatchResult>("/api/calls/outbound/initiate", {
        method: "POST",
        body: JSON.stringify(payload),
      });
      setResult(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to queue outbound calls.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-slate-900">Outbound campaigns</h1>
        <p className="mt-1 text-sm text-slate-600 text-pretty">
          Queue or schedule TRAI-compliant Indian outbound calls. Opt-in consent, DND status, IST calling window (9 AM to 8 PM), and duplicate cooldowns are checked automatically.
        </p>
      </div>

      <form onSubmit={handleStartCalls} className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
        <div className="lg:col-span-4 rounded-lg border border-slate-200 bg-white p-5 space-y-4">
          <h2 className="text-sm font-semibold text-slate-900">Campaign settings</h2>

          <div>
            <label className="block text-xs font-medium text-slate-700 mb-1">Campaign name</label>
            <input
              required
              value={campaignName}
              onChange={(e) => setCampaignName(e.target.value)}
              className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:border-slate-900 focus:outline-none"
            />
          </div>

          <div>
            <label className="block text-xs font-medium text-slate-700 mb-1">Call purpose</label>
            <select
              value={callPurpose}
              onChange={(e) => setCallPurpose(e.target.value)}
              className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm bg-white focus:border-slate-900 focus:outline-none"
            >
              <option value="feedback">Feedback collection</option>
              <option value="appointment_confirmation">Appointment confirmation</option>
              <option value="reminder">Payment or visit reminder</option>
              <option value="follow_up">Customer follow-up</option>
              <option value="custom">Custom objective</option>
            </select>
          </div>

          <div>
            <label className="block text-xs font-medium text-slate-700 mb-1">TRAI call category</label>
            <select
              value={callCategory}
              onChange={(e) => setCallCategory(e.target.value as "service" | "promotional")}
              className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm bg-white focus:border-slate-900 focus:outline-none"
            >
              <option value="service">Service / feedback (1600 or 1601 series)</option>
              <option value="promotional">Promotional (140 series + strict DND block)</option>
            </select>
          </div>

          <div>
            <label className="block text-xs font-medium text-slate-700 mb-1">India telephony carrier</label>
            <select
              value={provider}
              onChange={(e) => setProvider(e.target.value)}
              className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm bg-white focus:border-slate-900 focus:outline-none"
            >
              <option value="exotel">Exotel (AgentStream India)</option>
              <option value="plivo">Plivo (India Mumbai region)</option>
              <option value="vobiz">Vobiz (India SIP / WS)</option>
            </select>
          </div>

          <div>
            <label className="block text-xs font-medium text-slate-700 mb-1">
              Schedule time (optional, IST)
            </label>
            <input
              type="datetime-local"
              value={scheduledAt}
              onChange={(e) => setScheduledAt(e.target.value)}
              className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:border-slate-900 focus:outline-none"
            />
          </div>

          <div>
            <label className="block text-xs font-medium text-slate-700 mb-1">Conversation instructions</label>
            <textarea
              rows={3}
              value={customInstructions}
              onChange={(e) => setCustomInstructions(e.target.value)}
              className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:border-slate-900 focus:outline-none"
            />
          </div>

          {error && (
            <div className="rounded-md border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-800">
              {error}
            </div>
          )}

          <button
            type="submit"
            disabled={submitting}
            className="w-full inline-flex items-center justify-center gap-2 rounded-md bg-slate-900 py-2.5 px-3 text-sm font-semibold text-white hover:bg-slate-800 active:scale-[0.98] disabled:opacity-60 transition-all duration-300"
          >
            <PhoneOutgoing size={16} />
            {submitting ? "Validating..." : `Queue calls (${selectedIds.length} selected)`}
          </button>
        </div>

        <div className="lg:col-span-8 space-y-4">
          {result && (
            <div className="rounded-lg border border-slate-200 bg-white p-4 space-y-2">
              <div className="text-sm font-semibold text-slate-900 tabular-nums">
                Dispatch result: {result.queued_count} queued · {result.rejected_count} blocked by compliance
              </div>
              {result.rejected.length > 0 && (
                <div className="space-y-1.5 text-xs text-amber-900 bg-amber-50 border border-amber-200 rounded-md p-3">
                  {result.rejected.map((r, i) => (
                    <div key={i} className="flex items-start gap-1.5">
                      <ShieldWarning size={15} className="shrink-0 mt-0.5 text-amber-700" />
                      <span>
                        <strong>{r.customer_name || r.phone}:</strong> {r.reason}
                      </span>
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}

          <div className="rounded-lg border border-slate-200 bg-white overflow-hidden">
            <div className="flex items-center justify-between border-b border-slate-200 px-4 py-3">
              <span className="text-sm font-semibold text-slate-900 tabular-nums">
                Select customers ({customers.length})
              </span>
              <button
                type="button"
                onClick={selectAllEligible}
                className="text-xs font-medium text-[#0f5132] hover:underline underline-offset-2"
              >
                Select all eligible
              </button>
            </div>

            {customers.length === 0 ? (
              <div className="p-8 text-center text-sm text-slate-500">
                No customers found. Add or import customers first.
              </div>
            ) : (
              <div className="divide-y divide-slate-200 max-h-[540px] overflow-y-auto">
                {customers.map((c) => {
                  const checked = selectedIds.includes(c.id);
                  return (
                    <label
                      key={c.id}
                      className="flex items-center justify-between gap-3 px-4 py-3 hover:bg-slate-50 cursor-pointer transition-colors duration-200"
                    >
                      <div className="flex items-center gap-3">
                        <input
                          type="checkbox"
                          checked={checked}
                          onChange={() => toggleSelect(c.id)}
                          className="h-4 w-4 rounded border-slate-300 accent-slate-900"
                        />
                        <div>
                          <div className="text-sm font-medium text-slate-900 flex items-center gap-2">
                            {c.full_name}
                            {c.is_demo && <Badge variant="demo">DEMO</Badge>}
                          </div>
                          <div className="text-xs font-mono tabular-nums text-slate-500">
                            {c.phone_e164} · {c.preferred_language} · {c.city || "India"}
                          </div>
                        </div>
                      </div>
                      <div className="flex items-center gap-2">
                        <Badge
                          variant={
                            c.consent_status === "opted_in"
                              ? "success"
                              : c.consent_status === "opted_out"
                              ? "danger"
                              : "warning"
                          }
                        >
                          {c.consent_status}
                        </Badge>
                        <Badge variant={c.dnd_status === "registered_dnd" ? "warning" : "neutral"}>
                          {c.dnd_status}
                        </Badge>
                      </div>
                    </label>
                  );
                })}
              </div>
            )}
          </div>
        </div>
      </form>
    </div>
  );
}
