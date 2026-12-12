import {
  Activity,
  CheckSquare,
  FileEdit,
  GitBranch,
  Image as ImageIcon,
  Languages,
  ShieldCheck,
} from "lucide-react";
import { Link, NavLink, Outlet, useMatch } from "react-router-dom";
import { MODULE_PATHS } from "@/app/router/paths";
import { ReadinessIndicator } from "@/shared/components/ReadinessIndicator";
import { cn } from "@/shared/lib/cn";
import { ActorAttributionControl } from "./ActorAttributionControl";
import { SyntheticBanner } from "./SyntheticBanner";

const NAV_ITEMS = [
  {
    to: MODULE_PATHS.impactEngine,
    label: "Impact Engine",
    badge: "Active",
    Icon: Activity,
  },
  {
    to: MODULE_PATHS.authoring,
    label: "Authoring",
    badge: "Planned",
    Icon: FileEdit,
  },
  {
    to: MODULE_PATHS.compliance,
    label: "Compliance",
    badge: "Planned",
    Icon: ShieldCheck,
  },
  {
    to: MODULE_PATHS.translation,
    label: "Translation",
    badge: "Planned",
    Icon: Languages,
  },
  {
    to: MODULE_PATHS.artworkVerification,
    label: "Artwork Verification",
    badge: "Planned",
    Icon: ImageIcon,
  },
  {
    to: MODULE_PATHS.workflow,
    label: "Workflow",
    badge: "Planned",
    Icon: CheckSquare,
  },
] as const;

export function AppShell() {
  const isImpactRunAlias = useMatch(MODULE_PATHS.impactRunAlias) !== null;

  return (
    <div className="flex min-h-screen flex-col bg-slate-50 text-slate-900">
      <a
        href="#main-content"
        className="sr-only focus:not-sr-only focus:fixed focus:top-2 focus:left-2 focus:z-50 focus:rounded focus:bg-slate-900 focus:px-3 focus:py-2 focus:text-xs focus:font-semibold focus:text-white"
      >
        Skip to main content
      </a>

      <SyntheticBanner />

      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-4 px-4 py-3">
          <div className="flex items-center gap-2.5">
            <GitBranch className="h-5 w-5 text-sky-800" aria-hidden="true" />
            <div>
              <h1 className="text-base font-bold tracking-tight text-slate-900">
                LabelOps Intelligence
              </h1>
              <p className="text-xs text-slate-600">
                Medical-Device Labeling Traceability Workbench
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-start gap-3">
            <ReadinessIndicator />
            <ActorAttributionControl />
          </div>
        </div>
      </header>

      <div className="mx-auto flex w-full max-w-7xl flex-1 flex-col md:flex-row">
        <aside className="w-full shrink-0 border-b border-slate-200 bg-white md:w-64 md:border-r md:border-b-0">
          <nav aria-label="LabelOps Modules" className="p-3">
            <p className="px-2 pb-2 text-[11px] font-semibold uppercase tracking-wider text-slate-500">
              Platform Modules
            </p>
            <ul className="space-y-1">
              {NAV_ITEMS.map(({ to, label, badge, Icon }) => {
                const forceImpactEngineActive =
                  to === MODULE_PATHS.impactEngine && isImpactRunAlias;
                const getItemClassName = (active: boolean) =>
                  cn(
                    "flex items-center justify-between rounded-md px-2.5 py-2 text-sm font-medium transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-sky-700",
                    active
                      ? "bg-sky-50 text-sky-950 ring-1 ring-sky-300"
                      : "text-slate-700 hover:bg-slate-100 hover:text-slate-900",
                  );
                const itemContent = (
                  <>
                    <span className="flex items-center gap-2">
                      <Icon className="h-4 w-4 shrink-0" aria-hidden="true" />
                      <span>{label}</span>
                    </span>
                    <span
                      className={cn(
                        "rounded border px-1.5 py-0.5 text-[10px] font-semibold uppercase tracking-wide",
                        badge === "Active"
                          ? "border-sky-700 bg-sky-100 text-sky-950"
                          : "border-slate-300 bg-slate-100 text-slate-700",
                      )}
                    >
                      {badge}
                    </span>
                  </>
                );
                return (
                  <li key={to}>
                    {forceImpactEngineActive ? (
                      <Link
                        to={to}
                        aria-current="page"
                        className={getItemClassName(true)}
                      >
                        {itemContent}
                      </Link>
                    ) : (
                      <NavLink
                        to={to}
                        className={({ isActive }) => getItemClassName(isActive)}
                      >
                        {itemContent}
                      </NavLink>
                    )}
                  </li>
                );
              })}
            </ul>
          </nav>
        </aside>

        <main id="main-content" tabIndex={-1} className="min-w-0 flex-1 p-6 focus:outline-none">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
