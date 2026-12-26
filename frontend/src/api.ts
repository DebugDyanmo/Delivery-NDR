import type { Metrics, Order, OrderDetail } from "./types";

// Ops endpoints use HTTP Basic auth. The password stays in memory only.
let authHeader = "";

export function setAuth(user: string, password: string) {
  authHeader = "Basic " + btoa(`${user}:${password}`);
}

async function call<T>(path: string, method = "GET", body?: unknown): Promise<T> {
  const res = await fetch(path, {
    method,
    headers: { "Content-Type": "application/json", Authorization: authHeader },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (!res.ok) {
    const err = new Error(`${res.status}`) as Error & { status: number };
    err.status = res.status;
    throw err;
  }
  return res.json();
}

export const getMetrics = () => call<Metrics>("/api/ops/metrics");
export const listOrders = () => call<{ items: Order[] }>("/api/ops/conversations").then((r) => r.items);
export const getDetail = (id: string) => call<OrderDetail>(`/api/ops/conversations/${id}`);
export const syncOrders = (limit: number) => call<{ started: number }>(`/api/ops/sync?limit=${limit}`, "POST");
export const takeover = (id: string) => call(`/api/ops/conversations/${id}/takeover`, "POST");
export const release = (id: string) => call(`/api/ops/conversations/${id}/release`, "POST");
export const opsReply = (id: string, text: string) => call(`/api/ops/conversations/${id}/reply`, "POST", { text });
// The customer's side of the chat (what the WhatsApp user would send).
export const customerSend = (id: string, text: string) => call(`/api/chat/${id}/messages`, "POST", { text });
