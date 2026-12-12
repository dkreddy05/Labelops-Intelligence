import axios, { type AxiosInstance } from "axios";
import { env } from "@/shared/config/env";
import { normalizeAxiosError } from "./errors";

export function createApiClient(baseURL: string = env.VITE_API_BASE_URL): AxiosInstance {
  const client = axios.create({
    baseURL,
    timeout: 15_000,
    headers: {
      Accept: "application/json",
    },
  });

  client.interceptors.response.use(
    (response) => response,
    (error: unknown) => Promise.reject(normalizeAxiosError(error)),
  );

  return client;
}

export const apiClient: AxiosInstance = createApiClient();
