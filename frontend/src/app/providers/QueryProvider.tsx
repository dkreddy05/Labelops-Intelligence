import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { ReactQueryDevtools } from "@tanstack/react-query-devtools";
import { useState, type ReactNode } from "react";
import { isApiError } from "@/shared/api/errors";

const NON_RETRYABLE_STATUSES = new Set([400, 403, 404, 409, 422]);

export function createAppQueryClient(): QueryClient {
  return new QueryClient({
    defaultOptions: {
      queries: {
        staleTime: 30_000,
        gcTime: 5 * 60_000,
        refetchOnWindowFocus: false,
        retry: (failureCount, error) => {
          if (isApiError(error)) {
            if (error.kind === "shutting_down") {
              return false;
            }
            if (error.status !== null && NON_RETRYABLE_STATUSES.has(error.status)) {
              return false;
            }
          }
          return failureCount < 1;
        },
      },
      mutations: {
        retry: false,
      },
    },
  });
}

export interface QueryProviderProps {
  children: ReactNode;
  client?: QueryClient;
  enableDevtools?: boolean;
}

/**
 * In-memory TanStack Query provider only.
 * Persisting cached medical-device impact runs or governance records to browser storage is prohibited.
 */
export function QueryProvider({
  children,
  client,
  enableDevtools = import.meta.env.DEV,
}: QueryProviderProps) {
  const [queryClient] = useState(() => client ?? createAppQueryClient());

  return (
    <QueryClientProvider client={queryClient}>
      {children}
      {enableDevtools ? <ReactQueryDevtools initialIsOpen={false} /> : null}
    </QueryClientProvider>
  );
}
