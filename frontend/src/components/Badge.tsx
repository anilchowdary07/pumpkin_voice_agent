import React from "react";

type Variant = "neutral" | "success" | "warning" | "danger" | "info" | "demo";

const STYLES: Record<Variant, string> = {
  neutral: "bg-slate-100 text-slate-700 border-slate-200",
  success: "bg-emerald-50 text-emerald-800 border-emerald-200",
  warning: "bg-amber-50 text-amber-800 border-amber-200",
  danger: "bg-rose-50 text-rose-800 border-rose-200",
  info: "bg-slate-900 text-white border-slate-900",
  demo: "bg-stone-100 text-stone-700 border-stone-300",
};

export function Badge({
  children,
  variant = "neutral",
}: {
  children: React.ReactNode;
  variant?: Variant;
}) {
  return (
    <span
      className={`inline-flex items-center rounded border px-1.5 py-0.5 text-xs font-medium tracking-wide whitespace-nowrap ${STYLES[variant]}`}
    >
      {children}
    </span>
  );
}

export function sentimentVariant(sentiment: string): Variant {
  switch (sentiment?.toLowerCase()) {
    case "positive":
      return "success";
    case "mixed":
      return "warning";
    case "negative":
      return "danger";
    default:
      return "neutral";
  }
}

export function callStatusVariant(status: string): Variant {
  switch (status?.toLowerCase()) {
    case "completed":
      return "success";
    case "in_progress":
    case "ringing":
    case "initiated":
      return "info";
    case "escalated":
    case "missed":
    case "no_answer":
    case "busy":
      return "warning";
    case "failed":
    case "cancelled":
      return "danger";
    default:
      return "neutral";
  }
}
