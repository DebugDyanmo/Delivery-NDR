// Shapes returned by the FastAPI backend (see backend/app/main.py).
export interface Order {
  id: string;
  awb: string;
  brand: string;
  reason: string;
  state: string;
  owner: "bot" | "human";
  outcome: string | null;
  customer: string;
  phone: string;
  amount?: number | null;
  lang?: string | null;
  created_at: string;
  updated_at: string;
  resolved_at: string | null;
  pending_write: boolean;
}

export interface ChatMessage {
  role: "bot" | "customer" | "human";
  text: string;
  at: string;
}

export interface TimelineEvent {
  at: string;
  event: string;
  detail: Record<string, unknown>;
}

export interface OrderDetail extends Order {
  slots: Record<string, string>;
  intent: string | null;
  messages: ChatMessage[];
  timeline: TimelineEvent[];
}

export interface Metrics {
  contacted: number;
  resolved: number;
  rescued: number;
  rescued_pct: number;
  avg_time_to_resolve_sec: number | null;
  opted_out: number;
  handed_to_ops: number;
}
