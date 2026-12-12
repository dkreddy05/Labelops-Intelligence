import { Layers } from "lucide-react";

export interface ModulePlaceholderCardProps {
  title: string;
  scopeBadge: string;
  description: string;
  plannedEndpoint: string;
}

export function ModulePlaceholderCard({
  title,
  scopeBadge,
  description,
  plannedEndpoint,
}: ModulePlaceholderCardProps) {
  return (
    <section
      aria-labelledby="module-heading"
      className="space-y-4 rounded-lg border border-slate-200 bg-white p-6 shadow-xs"
    >
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 pb-4">
        <div className="flex items-center gap-2">
          <Layers className="h-5 w-5 text-slate-700" aria-hidden="true" />
          <h2 id="module-heading" className="text-lg font-bold text-slate-900">
            {title}
          </h2>
        </div>
        <span className="rounded border border-slate-400 bg-slate-100 px-2 py-0.5 font-mono text-xs font-semibold text-slate-800">
          {scopeBadge}
        </span>
      </div>

      <p className="text-sm leading-relaxed text-slate-700">{description}</p>

      <div className="rounded-md border border-slate-200 bg-slate-50 px-3.5 py-2.5 text-xs text-slate-700">
        <span className="font-semibold text-slate-900">Wired Backend Contract: </span>
        <code className="font-mono text-slate-800">{plannedEndpoint}</code>
      </div>
    </section>
  );
}
