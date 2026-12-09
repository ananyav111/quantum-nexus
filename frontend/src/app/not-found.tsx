import Link from "next/link";

export default function NotFound() {
  return (
    <div className="grid min-h-screen place-items-center p-6 text-center">
      <div>
        <div className="text-xs font-bold tracking-[0.25em] text-cyan">QUANTUM NEXUS</div>
        <h1 className="mt-3 text-2xl font-semibold">Page not found</h1>
        <p className="mt-2 text-sm text-ink-2">The page you requested does not exist.</p>
        <Link href="/" className="mt-4 inline-block text-sm text-cyan underline">Back to overview</Link>
      </div>
    </div>
  );
}
