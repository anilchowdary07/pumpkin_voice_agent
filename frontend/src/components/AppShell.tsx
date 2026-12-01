"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  ChartBar,
  FadersHorizontal,
  List,
  PhoneCall,
  PhoneOutgoing,
  SignOut,
  SquaresFour,
  Users,
  X,
} from "@phosphor-icons/react";
import { apiFetch, getStoredToken, setStoredToken } from "@/lib/api";

interface AuthContextData {
  user: { id: string; email: string; full_name: string; role: string; business_id: string };
  business: { id: string; name: string; industry: string };
}

const NAV_ITEMS = [
  { href: "/", label: "Overview", icon: SquaresFour },
  { href: "/calls", label: "Calls & transcripts", icon: PhoneCall },
  { href: "/outbound", label: "Outbound", icon: PhoneOutgoing },
  { href: "/customers", label: "Customers", icon: Users },
  { href: "/analytics", label: "Feedback", icon: ChartBar },
  { href: "/settings", label: "Settings", icon: FadersHorizontal },
];

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const [ctx, setCtx] = useState<AuthContextData | null>(null);
  const [loading, setLoading] = useState(true);
  const [istClock, setIstClock] = useState("");
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);

  useEffect(() => {
    const updateClock = () => {
      setIstClock(
        new Intl.DateTimeFormat("en-IN", {
          timeZone: "Asia/Kolkata",
          hour: "2-digit",
          minute: "2-digit",
          hour12: true,
        }).format(new Date()) + " IST"
      );
    };
    updateClock();
    const timer = setInterval(updateClock, 30000);
    return () => clearInterval(timer);
  }, []);

  useEffect(() => {
    const token = getStoredToken();
    if (!token) {
      router.replace("/login");
      return;
    }
    let cancelled = false;
    (async () => {
      try {
        const [user, business] = await Promise.all([
          apiFetch<AuthContextData["user"]>("/api/auth/me"),
          apiFetch<AuthContextData["business"]>("/api/business"),
        ]);
        if (!cancelled) {
          setCtx({ user, business });
          setLoading(false);
        }
      } catch {
        setStoredToken(null);
        if (!cancelled) router.replace("/login");
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [router]);

  function handleLogout() {
    setStoredToken(null);
    router.replace("/login");
  }

  if (loading) {
    return (
      <div className="min-h-dvh bg-[#f7f8fa]">
        <div className="h-14 border-b border-slate-200 bg-white px-6 flex items-center justify-between">
          <div className="h-4 w-40 rounded bg-slate-200 animate-pulse" />
          <div className="h-4 w-28 rounded bg-slate-200 animate-pulse" />
        </div>
        <div className="max-w-[1360px] mx-auto p-6 space-y-6">
          <div className="h-24 rounded-lg border border-slate-200 bg-white animate-pulse" />
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
            <div className="lg:col-span-7 h-72 rounded-lg border border-slate-200 bg-white animate-pulse" />
            <div className="lg:col-span-5 h-72 rounded-lg border border-slate-200 bg-white animate-pulse" />
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="min-h-dvh flex flex-col bg-[#f7f8fa]">
      <header className="sticky top-0 z-30 border-b border-slate-200 bg-white/95 backdrop-blur-sm">
        <div className="max-w-[1360px] mx-auto px-4 sm:px-6 h-14 flex items-center justify-between gap-4">
          <div className="flex items-center gap-3 min-w-0">
            <Link
              href="/"
              className="flex items-center gap-2.5 rounded focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-slate-900"
            >
              <span className="flex h-7 w-7 items-center justify-center rounded bg-slate-900 text-white">
                <PhoneCall size={15} weight="bold" />
              </span>
              <span className="text-sm font-semibold tracking-tight text-slate-900">
                Pumpkin Voice
              </span>
            </Link>
            <span className="text-slate-300">/</span>
            <span className="text-sm font-medium text-slate-700 truncate max-w-[220px] sm:max-w-xs">
              {ctx?.business.name}
            </span>
            <span className="hidden lg:inline-flex items-center gap-1.5 rounded border border-emerald-200 bg-emerald-50 px-2 py-0.5 text-xs font-medium text-emerald-800">
              <span className="h-1.5 w-1.5 rounded-full bg-emerald-600" />
              India · Live ready
            </span>
          </div>

          <div className="flex items-center gap-4">
            <span className="hidden sm:inline text-xs font-mono tabular-nums text-slate-500">
              {istClock}
            </span>
            <div className="hidden md:flex items-center gap-2 border-l border-slate-200 pl-4">
              <div className="text-right">
                <div className="text-xs font-medium text-slate-900 leading-tight">
                  {ctx?.user.full_name}
                </div>
                <div className="text-xs text-slate-500 capitalize leading-tight">
                  {ctx?.user.role}
                </div>
              </div>
              <button
                onClick={handleLogout}
                title="Sign out"
                className="ml-1 inline-flex items-center gap-1 rounded border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-100 active:scale-[0.98] transition-all duration-300 ease-[cubic-bezier(0.22,1,0.36,1)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-slate-900"
              >
                <SignOut size={14} weight="regular" />
                <span>Sign out</span>
              </button>
            </div>

            <button
              type="button"
              onClick={() => setMobileMenuOpen((v) => !v)}
              aria-label="Toggle navigation"
              className="md:hidden rounded border border-slate-200 p-1.5 text-slate-700 hover:bg-slate-100"
            >
              {mobileMenuOpen ? <X size={18} /> : <List size={18} />}
            </button>
          </div>
        </div>

        <nav aria-label="Primary navigation" className="hidden md:block border-t border-slate-100 bg-white">
          <div className="max-w-[1360px] mx-auto px-4 sm:px-6 flex items-center gap-1 overflow-x-auto">
            {NAV_ITEMS.map((item) => {
              const Icon = item.icon;
              const active = pathname === item.href;
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  className={`relative flex items-center gap-2 px-3 py-2.5 text-sm font-medium whitespace-nowrap transition-colors duration-300 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-slate-900 ${
                    active ? "text-slate-900" : "text-slate-500 hover:text-slate-800"
                  }`}
                >
                  <Icon size={16} weight={active ? "fill" : "regular"} />
                  <span>{item.label}</span>
                  {active && (
                    <span className="absolute inset-x-2 bottom-0 h-0.5 bg-[#0f5132] rounded-t" />
                  )}
                </Link>
              );
            })}
          </div>
        </nav>

        {mobileMenuOpen && (
          <div className="md:hidden border-t border-slate-200 bg-white px-4 py-3 space-y-1">
            {NAV_ITEMS.map((item) => {
              const Icon = item.icon;
              const active = pathname === item.href;
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  onClick={() => setMobileMenuOpen(false)}
                  className={`flex items-center gap-2.5 rounded px-3 py-2 text-sm font-medium ${
                    active ? "bg-slate-100 text-slate-900" : "text-slate-600"
                  }`}
                >
                  <Icon size={16} weight={active ? "fill" : "regular"} />
                  <span>{item.label}</span>
                </Link>
              );
            })}
            <button
              onClick={handleLogout}
              className="w-full flex items-center gap-2.5 rounded px-3 py-2 text-sm font-medium text-rose-700 hover:bg-rose-50"
            >
              <SignOut size={16} />
              <span>Sign out</span>
            </button>
          </div>
        )}
      </header>

      <main id="main-content" className="flex-1 w-full max-w-[1360px] mx-auto px-4 sm:px-6 py-7">
        {children}
      </main>
    </div>
  );
}
