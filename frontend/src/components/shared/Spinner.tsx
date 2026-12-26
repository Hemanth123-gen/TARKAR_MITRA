export default function Spinner({ label }: { label: string }) {
  return (
    <div role="status" aria-live="polite" className="flex items-center gap-3 py-4 text-muted">
      <span className="inline-block h-6 w-6 animate-spin rounded-full border-4 border-brand-100 border-t-brand-600" aria-hidden="true" />
      <span>{label}</span>
    </div>
  );
}
