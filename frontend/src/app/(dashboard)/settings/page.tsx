"use client";

import React, { useCallback, useEffect, useState } from "react";
import { FloppyDisk, Plus, Trash } from "@phosphor-icons/react";
import { apiFetch, getApiBaseUrl } from "@/lib/api";
import { INDIA_LANGUAGES } from "@/lib/format";
import { Badge } from "@/components/Badge";

interface BusinessData {
  id: string;
  name: string;
  industry: string;
  description: string;
  operating_hours_json: Record<string, string>;
  services_json: { name: string; price_inr?: number }[];
  faqs_json: { q: string; a: string }[];
  daily_call_limit: number;
  recording_enabled: boolean;
  dlt_entity_id: string;
}

interface AIConfigData {
  agent_name: string;
  voice_name: string;
  primary_language: string;
  supported_languages_json: string[];
  code_switching_mode: string;
  personality_style: string;
  greeting_template: string;
  conversation_instructions: string;
  escalation_rules: string;
  allowed_actions_json: string[];
  max_silence_seconds: number;
}

interface PhoneNumber {
  id: string;
  provider: string;
  phone_number: string;
  label: string;
  number_series: string;
  purpose: string;
}

const ALL_TOOLS = [
  "lookup_business_info",
  "capture_customer_details",
  "schedule_callback_request",
  "escalate_to_human",
];

export default function SettingsPage() {
  const [biz, setBiz] = useState<BusinessData | null>(null);
  const [ai, setAi] = useState<AIConfigData | null>(null);
  const [numbers, setNumbers] = useState<PhoneNumber[]>([]);
  const [servicesText, setServicesText] = useState("");
  const [faqsText, setFaqsText] = useState("");
  const [hoursText, setHoursText] = useState("");
  const [newNumber, setNewNumber] = useState("");
  const [newProvider, setNewProvider] = useState("exotel");
  const [newSeries, setNewSeries] = useState("1600");
  const [saving, setSaving] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadAll = useCallback(async () => {
    const [b, a, p] = await Promise.all([
      apiFetch<BusinessData>("/api/business"),
      apiFetch<AIConfigData>("/api/business/ai-config"),
      apiFetch<PhoneNumber[]>("/api/business/phone-numbers"),
    ]);
    setBiz(b);
    setAi(a);
    setNumbers(p);
    setServicesText(JSON.stringify(b.services_json || [], null, 2));
    setFaqsText(JSON.stringify(b.faqs_json || [], null, 2));
    setHoursText(JSON.stringify(b.operating_hours_json || {}, null, 2));
  }, []);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  async function handleSaveAll(e: React.FormEvent) {
    e.preventDefault();
    if (!biz || !ai) return;
    setSaving(true);
    setNotice(null);
    setError(null);
    try {
      const parsedServices = JSON.parse(servicesText || "[]");
      const parsedFaqs = JSON.parse(faqsText || "[]");
      const parsedHours = JSON.parse(hoursText || "{}");

      await Promise.all([
        apiFetch("/api/business", {
          method: "PUT",
          body: JSON.stringify({
            name: biz.name,
            industry: biz.industry,
            description: biz.description,
            operating_hours_json: parsedHours,
            services_json: parsedServices,
            faqs_json: parsedFaqs,
            daily_call_limit: biz.daily_call_limit,
            recording_enabled: biz.recording_enabled,
            dlt_entity_id: biz.dlt_entity_id,
          }),
        }),
        apiFetch("/api/business/ai-config", {
          method: "PUT",
          body: JSON.stringify(ai),
        }),
      ]);
      setNotice("Workspace knowledge, compliance limits, and AI voice settings saved.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save settings. Check JSON syntax.");
    } finally {
      setSaving(false);
    }
  }

  async function handleAddNumber(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    try {
      await apiFetch("/api/business/phone-numbers", {
        method: "POST",
        body: JSON.stringify({
          provider: newProvider,
          phone_number: newNumber,
          number_series: newSeries,
          label: `${newProvider.toUpperCase()} India line`,
          purpose: "both",
        }),
      });
      setNewNumber("");
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to add phone number.");
    }
  }

  async function handleDeleteNumber(id: string) {
    await apiFetch(`/api/business/phone-numbers/${id}`, { method: "DELETE" });
    await loadAll();
  }

  function toggleSupportedLang(code: string) {
    if (!ai) return;
    const current = ai.supported_languages_json || [];
    const next = current.includes(code) ? current.filter((c) => c !== code) : [...current, code];
    setAi({ ...ai, supported_languages_json: next });
  }

  function toggleTool(tool: string) {
    if (!ai) return;
    const current = ai.allowed_actions_json || [];
    const next = current.includes(tool) ? current.filter((t) => t !== tool) : [...current, tool];
    setAi({ ...ai, allowed_actions_json: next });
  }

  if (!biz || !ai) {
    return (
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="h-96 rounded-lg border border-slate-200 bg-white animate-pulse" />
        <div className="h-96 rounded-lg border border-slate-200 bg-white animate-pulse" />
      </div>
    );
  }

  const apiBase = getApiBaseUrl();

  return (
    <div className="space-y-8">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-slate-900">
          AI representative &amp; India telephony
        </h1>
        <p className="mt-1 text-sm text-slate-600">
          Configure isolated business facts, Gemini Live voice behaviour, Indian languages, and carrier DID lines.
        </p>
      </div>

      {notice && (
        <div className="rounded-md border border-emerald-200 bg-emerald-50 px-4 py-2.5 text-xs text-emerald-900">
          {notice}
        </div>
      )}
      {error && (
        <div className="rounded-md border border-rose-200 bg-rose-50 px-4 py-2.5 text-xs text-rose-800">
          {error}
        </div>
      )}

      <form onSubmit={handleSaveAll} className="space-y-6">
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          <div className="rounded-lg border border-slate-200 bg-white p-5 space-y-4">
            <h2 className="text-sm font-semibold text-slate-900">Business profile &amp; knowledge</h2>

            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1">Business name</label>
                <input
                  value={biz.name}
                  onChange={(e) => setBiz({ ...biz, name: e.target.value })}
                  className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:border-slate-900 focus:outline-none"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1">Industry</label>
                <input
                  value={biz.industry}
                  onChange={(e) => setBiz({ ...biz, industry: e.target.value })}
                  className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:border-slate-900 focus:outline-none"
                />
              </div>
            </div>

            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Description</label>
              <textarea
                rows={2}
                value={biz.description}
                onChange={(e) => setBiz({ ...biz, description: e.target.value })}
                className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:border-slate-900 focus:outline-none"
              />
            </div>

            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1">TRAI DLT entity ID</label>
                <input
                  value={biz.dlt_entity_id}
                  onChange={(e) => setBiz({ ...biz, dlt_entity_id: e.target.value })}
                  placeholder="19-digit DLT PE ID"
                  className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm font-mono focus:border-slate-900 focus:outline-none"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1">Daily outbound limit</label>
                <input
                  type="number"
                  value={biz.daily_call_limit}
                  onChange={(e) => setBiz({ ...biz, daily_call_limit: Number(e.target.value) })}
                  className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm tabular-nums focus:border-slate-900 focus:outline-none"
                />
              </div>
            </div>

            <label className="flex items-center gap-2 text-xs font-medium text-slate-700">
              <input
                type="checkbox"
                checked={biz.recording_enabled}
                onChange={(e) => setBiz({ ...biz, recording_enabled: e.target.checked })}
                className="accent-slate-900"
              />
              Capture transcript &amp; call records (DPDP privacy control)
            </label>

            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Operating hours (IST JSON)</label>
              <textarea
                rows={3}
                value={hoursText}
                onChange={(e) => setHoursText(e.target.value)}
                className="w-full rounded-md border border-slate-300 px-3 py-2 text-xs font-mono focus:border-slate-900 focus:outline-none"
              />
            </div>

            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Approved services &amp; INR prices (JSON)</label>
              <textarea
                rows={4}
                value={servicesText}
                onChange={(e) => setServicesText(e.target.value)}
                className="w-full rounded-md border border-slate-300 px-3 py-2 text-xs font-mono focus:border-slate-900 focus:outline-none"
              />
            </div>

            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Approved FAQs (JSON)</label>
              <textarea
                rows={4}
                value={faqsText}
                onChange={(e) => setFaqsText(e.target.value)}
                className="w-full rounded-md border border-slate-300 px-3 py-2 text-xs font-mono focus:border-slate-900 focus:outline-none"
              />
            </div>
          </div>

          <div className="rounded-lg border border-slate-200 bg-white p-5 space-y-4">
            <h2 className="text-sm font-semibold text-slate-900">Gemini Live voice representative</h2>

            <div className="grid grid-cols-3 gap-3">
              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1">Agent name</label>
                <input
                  value={ai.agent_name}
                  onChange={(e) => setAi({ ...ai, agent_name: e.target.value })}
                  className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:border-slate-900 focus:outline-none"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1">Gemini voice</label>
                <select
                  value={ai.voice_name}
                  onChange={(e) => setAi({ ...ai, voice_name: e.target.value })}
                  className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm bg-white focus:border-slate-900 focus:outline-none"
                >
                  <option value="Kore">Kore</option>
                  <option value="Aoede">Aoede</option>
                  <option value="Puck">Puck</option>
                  <option value="Charon">Charon</option>
                  <option value="Fenrir">Fenrir</option>
                </select>
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1">Silence timeout (s)</label>
                <input
                  type="number"
                  min={4}
                  max={60}
                  value={ai.max_silence_seconds}
                  onChange={(e) => setAi({ ...ai, max_silence_seconds: Number(e.target.value) })}
                  className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm tabular-nums focus:border-slate-900 focus:outline-none"
                />
              </div>
            </div>

            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1">Primary language</label>
                <select
                  value={ai.primary_language}
                  onChange={(e) => setAi({ ...ai, primary_language: e.target.value })}
                  className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm bg-white focus:border-slate-900 focus:outline-none"
                >
                  {INDIA_LANGUAGES.map((l) => (
                    <option key={l.code} value={l.code}>
                      {l.label}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1">Code-switching mode</label>
                <select
                  value={ai.code_switching_mode}
                  onChange={(e) => setAi({ ...ai, code_switching_mode: e.target.value })}
                  className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm bg-white focus:border-slate-900 focus:outline-none"
                >
                  <option value="auto_match_caller">Auto-match caller</option>
                  <option value="hinglish_friendly">Hinglish &amp; regional friendly</option>
                  <option value="strict_primary">Strict primary language only</option>
                </select>
              </div>
            </div>

            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1.5">Supported languages</label>
              <div className="flex flex-wrap gap-2">
                {INDIA_LANGUAGES.map((l) => {
                  const active = (ai.supported_languages_json || []).includes(l.code);
                  return (
                    <button
                      type="button"
                      key={l.code}
                      onClick={() => toggleSupportedLang(l.code)}
                      className={`rounded border px-2.5 py-1 text-xs transition-colors duration-200 ${
                        active
                          ? "bg-slate-900 border-slate-900 text-white font-medium"
                          : "bg-white border-slate-200 text-slate-600 hover:border-slate-400"
                      }`}
                    >
                      {l.code}
                    </button>
                  );
                })}
              </div>
            </div>

            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Greeting template</label>
              <textarea
                rows={2}
                value={ai.greeting_template}
                onChange={(e) => setAi({ ...ai, greeting_template: e.target.value })}
                className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:border-slate-900 focus:outline-none"
              />
            </div>

            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Conversation instructions</label>
              <textarea
                rows={3}
                value={ai.conversation_instructions}
                onChange={(e) => setAi({ ...ai, conversation_instructions: e.target.value })}
                className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:border-slate-900 focus:outline-none"
              />
            </div>

            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Human escalation rules</label>
              <textarea
                rows={2}
                value={ai.escalation_rules}
                onChange={(e) => setAi({ ...ai, escalation_rules: e.target.value })}
                className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:border-slate-900 focus:outline-none"
              />
            </div>

            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1.5">Allowed deterministic tools</label>
              <div className="grid grid-cols-2 gap-2">
                {ALL_TOOLS.map((tool) => (
                  <label key={tool} className="flex items-center gap-2 text-xs text-slate-700">
                    <input
                      type="checkbox"
                      checked={(ai.allowed_actions_json || []).includes(tool)}
                      onChange={() => toggleTool(tool)}
                      className="accent-slate-900"
                    />
                    <span className="font-mono">{tool}</span>
                  </label>
                ))}
              </div>
            </div>
          </div>
        </div>

        <div className="flex justify-end">
          <button
            type="submit"
            disabled={saving}
            className="inline-flex items-center gap-2 rounded-md bg-slate-900 px-5 py-2.5 text-sm font-semibold text-white hover:bg-slate-800 active:scale-[0.98] disabled:opacity-60 transition-all duration-300"
          >
            <FloppyDisk size={16} />
            {saving ? "Saving..." : "Save configuration"}
          </button>
        </div>
      </form>

      <section className="rounded-lg border border-slate-200 bg-white p-5 space-y-4">
        <div>
          <h2 className="text-sm font-semibold text-slate-900">India phone numbers (DIDs) &amp; carrier webhooks</h2>
          <p className="text-xs text-slate-500">
            Assign your Exotel ExoPhone, Plivo India DID, or Vobiz number to route incoming calls to this workspace.
          </p>
        </div>

        <form onSubmit={handleAddNumber} className="flex flex-wrap items-end gap-3">
          <div>
            <label className="block text-xs font-medium text-slate-700 mb-1">Provider</label>
            <select
              value={newProvider}
              onChange={(e) => setNewProvider(e.target.value)}
              className="rounded-md border border-slate-300 px-3 py-2 text-sm bg-white focus:border-slate-900 focus:outline-none"
            >
              <option value="exotel">Exotel</option>
              <option value="plivo">Plivo India</option>
              <option value="vobiz">Vobiz</option>
            </select>
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-700 mb-1">TRAI series</label>
            <select
              value={newSeries}
              onChange={(e) => setNewSeries(e.target.value)}
              className="rounded-md border border-slate-300 px-3 py-2 text-sm bg-white focus:border-slate-900 focus:outline-none"
            >
              <option value="1600">1600 (Service / BFSI)</option>
              <option value="1601">1601 (Service / Utility)</option>
              <option value="140">140 (Promotional)</option>
              <option value="standard">Standard DID</option>
            </select>
          </div>
          <div className="flex-1 min-w-[200px]">
            <label className="block text-xs font-medium text-slate-700 mb-1">Indian number (+91...)</label>
            <input
              required
              value={newNumber}
              onChange={(e) => setNewNumber(e.target.value)}
              placeholder="+911600123456 or 08047100000"
              className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm font-mono focus:border-slate-900 focus:outline-none"
            />
          </div>
          <button
            type="submit"
            className="inline-flex items-center gap-1.5 rounded-md bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-800"
          >
            <Plus size={15} />
            Add number
          </button>
        </form>

        {numbers.length > 0 && (
          <div className="divide-y divide-slate-200 border border-slate-200 rounded-md">
            {numbers.map((n) => (
              <div key={n.id} className="flex items-center justify-between px-4 py-2.5 text-sm">
                <div className="flex items-center gap-3">
                  <span className="font-mono tabular-nums font-medium text-slate-900">{n.phone_number}</span>
                  <Badge variant="info">{n.provider}</Badge>
                  <Badge variant="neutral">Series: {n.number_series}</Badge>
                </div>
                <button
                  onClick={() => handleDeleteNumber(n.id)}
                  className="text-slate-400 hover:text-rose-700"
                  title="Remove number"
                >
                  <Trash size={16} />
                </button>
              </div>
            ))}
          </div>
        )}

        <div className="rounded-md bg-slate-50 border border-slate-200 p-3 text-xs text-slate-600 space-y-1 font-mono">
          <div>
            <strong>Exotel inbound URL:</strong> {apiBase}/api/telephony/exotel/inbound
          </div>
          <div>
            <strong>Plivo inbound URL:</strong> {apiBase}/api/telephony/plivo/inbound
          </div>
          <div>
            <strong>Vobiz inbound URL:</strong> {apiBase}/api/telephony/vobiz/inbound
          </div>
        </div>
      </section>
    </div>
  );
}
