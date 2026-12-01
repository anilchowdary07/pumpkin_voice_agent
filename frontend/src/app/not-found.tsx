import Link from "next/link";

export default function NotFound() {
  return (
    <main className="min-h-dvh flex items-center justify-center bg-[#f7f8fa] px-6">
      <div className="max-w-md w-full rounded-lg border border-slate-200 bg-white p-8">
        <p className="text-xs font-mono uppercase tracking-wider text-slate-500">404 · Page not found</p>
        <h1 className="mt-2 text-2xl font-semibold tracking-tight text-slate-900">
          This route does not exist
        </h1>
        <p className="mt-2 text-sm text-slate-600">
          Return to your workspace overview to inspect active calls, customer records, and telephony settings.
        </p>
        <div className="mt-6">
          <Link
            href="/"
            className="inline-flex items-center rounded-md bg-slate-900 px-3.5 py-2 text-sm font-medium text-white hover:bg-slate-800 transition-colors duration-300"
          >
            Back to overview
          </Link>
        </div>
      </div>
    </main>
  );
}
