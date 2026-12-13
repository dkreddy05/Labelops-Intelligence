import { lazy, Suspense } from "react";
import { Navigate, Route, Routes } from "react-router-dom";
import { AppShell } from "@/app/layout/AppShell";
import { RouteErrorBoundary } from "@/app/layout/RouteErrorBoundary";
import { ImpactSessionHistoryProvider } from "@/modules/impact-engine";
import { AsyncStatePanel } from "@/shared/components/AsyncStatePanel";
import { MODULE_PATHS } from "./paths";

const ImpactEnginePage = lazy(() =>
  import("@/modules/impact-engine").then((mod) => ({ default: mod.ImpactEngineWorkspacePage })),
);
const ImpactRunDetailPage = lazy(() =>
  import("@/modules/impact-engine").then((mod) => ({
    default: mod.ImpactRunDetailPage,
  })),
);
const AuthoringPage = lazy(() =>
  import("@/modules/authoring").then((mod) => ({ default: mod.AuthoringPlaceholderPage })),
);
const CompliancePage = lazy(() =>
  import("@/modules/compliance").then((mod) => ({ default: mod.CompliancePlaceholderPage })),
);
const TranslationPage = lazy(() =>
  import("@/modules/translation").then((mod) => ({ default: mod.TranslationPlaceholderPage })),
);
const ArtworkPage = lazy(() =>
  import("@/modules/artwork-verification").then((mod) => ({
    default: mod.ArtworkPlaceholderPage,
  })),
);
const WorkflowPage = lazy(() =>
  import("@/modules/workflow").then((mod) => ({ default: mod.WorkflowPlaceholderPage })),
);

function LazyRoute({ children }: { children: React.ReactNode }) {
  return (
    <RouteErrorBoundary>
      <Suspense fallback={<AsyncStatePanel isLoading loadingLabel="Loading module view..." />}>
        {children}
      </Suspense>
    </RouteErrorBoundary>
  );
}

export function AppRoutes() {
  return (
    <Routes>
      <Route
        element={
          <ImpactSessionHistoryProvider>
            <AppShell />
          </ImpactSessionHistoryProvider>
        }
      >
        <Route index element={<Navigate to={MODULE_PATHS.impactEngine} replace />} />
        <Route
          path={MODULE_PATHS.impactEngine}
          element={
            <LazyRoute>
              <ImpactEnginePage />
            </LazyRoute>
          }
        />
        <Route
          path={MODULE_PATHS.impactRunDetail}
          element={
            <LazyRoute>
              <ImpactRunDetailPage />
            </LazyRoute>
          }
        />
        <Route
          path={MODULE_PATHS.impactRunAlias}
          element={
            <LazyRoute>
              <ImpactRunDetailPage />
            </LazyRoute>
          }
        />
        <Route
          path={MODULE_PATHS.authoring}
          element={
            <LazyRoute>
              <AuthoringPage />
            </LazyRoute>
          }
        />
        <Route
          path={MODULE_PATHS.compliance}
          element={
            <LazyRoute>
              <CompliancePage />
            </LazyRoute>
          }
        />
        <Route
          path={MODULE_PATHS.translation}
          element={
            <LazyRoute>
              <TranslationPage />
            </LazyRoute>
          }
        />
        <Route
          path={MODULE_PATHS.artworkVerification}
          element={
            <LazyRoute>
              <ArtworkPage />
            </LazyRoute>
          }
        />
        <Route
          path={MODULE_PATHS.workflow}
          element={
            <LazyRoute>
              <WorkflowPage />
            </LazyRoute>
          }
        />
        <Route
          path="*"
          element={
            <AsyncStatePanel
              isEmpty
              emptyTitle="Route not found"
              emptyDescription="Select one of the LabelOps modules from the navigation sidebar."
            />
          }
        />
      </Route>
    </Routes>
  );
}
