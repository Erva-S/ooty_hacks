import axios from 'axios';
import { usePlatformStore } from '../stores/platformStore';
import { getApiBaseUrl } from './api';

export function resolveHttpBaseUrl(): string | null {
  if (import.meta.env.VITEST || usePlatformStore.getState().offlineMode) {
    return null;
  }
  const base = getApiBaseUrl();
  return base === undefined ? null : base;
}

export const httpClient = axios.create({
  timeout: 30000,
  headers: {
    Accept: 'application/json',
  },
});

export async function apiGet<T>(path: string, offlineFallback: () => T, params?: Record<string, unknown>): Promise<T> {
  const base = resolveHttpBaseUrl();
  if (base === null) {
    return offlineFallback();
  }
  const response = await httpClient.get<T>(`${base}${path}`, { params });
  return response.data;
}

export async function apiPost<T>(path: string, body: unknown, offlineFallback?: () => T): Promise<T> {
  const base = resolveHttpBaseUrl();
  if (base === null && offlineFallback) {
    return offlineFallback();
  }
  const response = await httpClient.post<T>(`${base ?? ''}${path}`, body);
  return response.data;
}

export async function apiPut<T>(path: string, body: unknown, offlineFallback?: () => T): Promise<T> {
  const base = resolveHttpBaseUrl();
  if (base === null && offlineFallback) {
    return offlineFallback();
  }
  const response = await httpClient.put<T>(`${base ?? ''}${path}`, body);
  return response.data;
}

export async function apiPatch<T>(path: string, body: unknown, offlineFallback?: () => T): Promise<T> {
  const base = resolveHttpBaseUrl();
  if (base === null && offlineFallback) {
    return offlineFallback();
  }
  const response = await httpClient.patch<T>(`${base ?? ''}${path}`, body);
  return response.data;
}
