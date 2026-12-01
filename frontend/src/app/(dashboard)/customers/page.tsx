"use client";

import React, { useCallback, useEffect, useState } from "react";
import { MagnifyingGlass, Plus, UploadSimple } from "@phosphor-icons/react";
import { apiFetch } from "@/lib/api";
import { INDIA_LANGUAGES } from "@/lib/format";
import { Badge } from "@/components/Badge";

interface Customer {
  id: string;
  full_name: string;
  phone_e164: string;
  email: string;
  preferred_language: string;
  city: string;
  consent_status: "opted_in" | "pending" | "opted_out";
  dnd_status: "unknown" | "registered_dnd" | "non_dnd";
  followup_status: string;
  is_demo: boolean;
}

export default function CustomersPage() {
  const [customers, setCustomers] = useState<Customer[]>([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState("");
  const [showAdd, setShowAdd] = useState(false);

  const [fullName, setFullName] = useState("");
  const [phone, setPhone] = useState("");
  const [city, setCity] = useState("");
  const [preferredLanguage, setPreferredLanguage] = useState("en-IN");
  const [consentStatus, setConsentStatus] = useState<"opted_in" | "pending" | "opted_out">("opted_in");
  const [dndStatus, setDndStatus] = useState<"unknown" | "registered_dnd" | "non_dnd">("unknown");
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadCustomers = useCallback(async () => {
    setLoading(true);
    try {
      const qs = search.trim() ? `?search=${encodeURIComponent(search.trim())}` : "";
      const rows = await apiFetch<Customer[]>(`/api/customers${qs}`);
      setCustomers(rows);
    } finally {
      setLoading(false);
    }
  }, [search]);

  useEffect(() => {
    loadCustomers();
  }, [loadCustomers]);

  async function handleAddCustomer(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setMessage(null);
    try {
      await apiFetch("/api/customers", {
        method: "POST",
        body: JSON.stringify({
          full_name: fullName,
          phone,
          city,
          preferred_language: preferredLanguage,
          consent_status: consentStatus,
          dnd_status: dndStatus,
        }),
      });
      setFullName("");
      setPhone("");
      setCity("");
      setShowAdd(false);
      setMessage("Customer saved with +91 E.164 normalization.");
      await loadCustomers();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save customer.");
    }
  }

  async function handleImportFile(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (!file) return;
    setError(null);
    setMessage(null);
    const form = new FormData();
    form.append("file", file);
    try {
      const res = await apiFetch<{ created: number; updated: number; total_errors: number }>(
        "/api/customers/import",
        { method: "POST", body: form }
      );
      setMessage(
        `Import finished: ${res.created} created, ${res.updated} updated, ${res.total_errors} rows skipped.`
      );
      await loadCustomers();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Import failed.");
    } finally {
      e.target.value = "";
    }
  }

  async function updateConsent(id: string, consent_status: "opted_in" | "pending" | "opted_out") {
    await apiFetch(`/api/customers/${id}`, {
      method: "PATCH",
      body: JSON.stringify({ consent_status }),
    });
    await loadCustomers();
  }

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-slate-900">
            Customers &amp; consent
          </h1>
          <p className="mt-1 text-sm text-slate-600">
            Manage Indian contacts (+91), CSV/Excel imports, TRAI DND flags, and calling opt-outs.
          </p>
        </div>

        <div className="flex items-center gap-2.5">
          <label className="cursor-pointer inline-flex items-center gap-1.5 rounded-md border border-slate-300 bg-white px-3.5 py-2 text-xs font-medium text-slate-800 hover:bg-slate-50 transition-colors duration-300">
            <UploadSimple size={15} />
            Import CSV / Excel
            <input type="file" accept=".csv,.xlsx" onChange={handleImportFile} className="hidden" />
          </label>
          <button
            onClick={() => setShowAdd((v) => !v)}
            className="inline-flex items-center gap-1.5 rounded-md bg-slate-900 px-3.5 py-2 text-xs font-medium text-white hover:bg-slate-800 active:scale-[0.98] transition-all duration-300"
          >
            <Plus size={15} />
            Add customer
          </button>
        </div>
      </div>

      {message && (
        <div className="rounded-md border border-emerald-200 bg-emerald-50 px-4 py-2.5 text-xs text-emerald-900">
          {message}
        </div>
      )}
      {error && (
        <div className="rounded-md border border-rose-200 bg-rose-50 px-4 py-2.5 text-xs text-rose-800">
          {error}
        </div>
      )}

      {showAdd && (
        <form
          onSubmit={handleAddCustomer}
          className="rounded-lg border border-slate-200 bg-white p-5 grid grid-cols-1 sm:grid-cols-3 gap-4"
        >
          <div>
            <label className="block text-xs font-medium text-slate-700 mb-1">Full name</label>
            <input
              required
              value={fullName}
              onChange={(e) => setFullName(e.target.value)}
              placeholder="Ananya Verma"
              className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:border-slate-900 focus:outline-none"
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-700 mb-1">Indian mobile (+91 or 10 digits)</label>
            <input
              required
              value={phone}
              onChange={(e) => setPhone(e.target.value)}
              placeholder="9876543210"
              className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm font-mono focus:border-slate-900 focus:outline-none"
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-700 mb-1">City</label>
            <input
              value={city}
              onChange={(e) => setCity(e.target.value)}
              placeholder="Bengaluru"
              className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:border-slate-900 focus:outline-none"
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-700 mb-1">Preferred language</label>
            <select
              value={preferredLanguage}
              onChange={(e) => setPreferredLanguage(e.target.value)}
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
            <label className="block text-xs font-medium text-slate-700 mb-1">Consent status</label>
            <select
              value={consentStatus}
              onChange={(e) => setConsentStatus(e.target.value as "opted_in" | "pending" | "opted_out")}
              className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm bg-white focus:border-slate-900 focus:outline-none"
            >
              <option value="opted_in">Opted in</option>
              <option value="pending">Pending</option>
              <option value="opted_out">Opted out</option>
            </select>
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-700 mb-1">TRAI DND status</label>
            <select
              value={dndStatus}
              onChange={(e) => setDndStatus(e.target.value as "unknown" | "registered_dnd" | "non_dnd")}
              className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm bg-white focus:border-slate-900 focus:outline-none"
            >
              <option value="unknown">Unknown</option>
              <option value="non_dnd">Non-DND</option>
              <option value="registered_dnd">Registered DND</option>
            </select>
          </div>
          <div className="sm:col-span-3 flex justify-end gap-2">
            <button
              type="button"
              onClick={() => setShowAdd(false)}
              className="rounded-md border border-slate-300 px-4 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50"
            >
              Cancel
            </button>
            <button
              type="submit"
              className="rounded-md bg-slate-900 px-4 py-2 text-xs font-medium text-white hover:bg-slate-800"
            >
              Save customer
            </button>
          </div>
        </form>
      )}

      <div className="rounded-lg border border-slate-200 bg-white p-3">
        <div className="relative max-w-md">
          <MagnifyingGlass size={16} className="absolute left-3 top-2.5 text-slate-400" />
          <input
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search by name, +91 phone, or city..."
            className="w-full rounded-md border border-slate-200 pl-9 pr-3 py-1.5 text-sm focus:border-slate-900 focus:outline-none"
          />
        </div>
      </div>

      <div className="overflow-x-auto rounded-lg border border-slate-200 bg-white">
        <table className="min-w-full divide-y divide-slate-200 text-sm">
          <thead className="bg-slate-50 text-left text-xs font-medium text-slate-500">
            <tr>
              <th className="px-4 py-3">Customer</th>
              <th className="px-4 py-3">Phone (+91)</th>
              <th className="px-4 py-3">City &amp; language</th>
              <th className="px-4 py-3">Consent</th>
              <th className="px-4 py-3">DND status</th>
              <th className="px-4 py-3">Follow-up</th>
              <th className="px-4 py-3 text-right">Action</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-200">
            {loading ? (
              Array.from({ length: 4 }).map((_, i) => (
                <tr key={i}>
                  <td colSpan={7} className="px-4 py-3.5">
                    <div className="h-4 rounded bg-slate-100 animate-pulse" />
                  </td>
                </tr>
              ))
            ) : customers.length === 0 ? (
              <tr>
                <td colSpan={7} className="px-4 py-10 text-center text-sm text-slate-500">
                  No customers yet. Add one manually or upload a CSV/Excel sheet with columns: full_name, phone, consent_status, dnd_status, city.
                </td>
              </tr>
            ) : (
              customers.map((c) => (
                <tr key={c.id} className="hover:bg-slate-50 transition-colors duration-200">
                  <td className="px-4 py-3 font-medium text-slate-900">
                    <div className="flex items-center gap-2">
                      <span>{c.full_name}</span>
                      {c.is_demo && <Badge variant="demo">DEMO</Badge>}
                    </div>
                  </td>
                  <td className="px-4 py-3 font-mono tabular-nums text-xs text-slate-700">{c.phone_e164}</td>
                  <td className="px-4 py-3 text-xs text-slate-600">
                    {c.city || "—"} · {c.preferred_language}
                  </td>
                  <td className="px-4 py-3">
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
                  </td>
                  <td className="px-4 py-3">
                    <Badge variant={c.dnd_status === "registered_dnd" ? "warning" : "neutral"}>
                      {c.dnd_status}
                    </Badge>
                  </td>
                  <td className="px-4 py-3 text-xs capitalize text-slate-600">{c.followup_status}</td>
                  <td className="px-4 py-3 text-right">
                    {c.consent_status !== "opted_out" ? (
                      <button
                        onClick={() => updateConsent(c.id, "opted_out")}
                        className="text-xs font-medium text-rose-700 hover:underline underline-offset-2"
                      >
                        Mark opt-out
                      </button>
                    ) : (
                      <button
                        onClick={() => updateConsent(c.id, "opted_in")}
                        className="text-xs font-medium text-[#0f5132] hover:underline underline-offset-2"
                      >
                        Restore opt-in
                      </button>
                    )}
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
