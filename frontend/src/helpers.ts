import type { Order } from "./types";

const REASON_LABEL: Record<string, string> = {
  CUSTOMER_NOT_REACHABLE: "Unreachable",
  ADDRESS_ISSUE: "Wrong address",
  CUSTOMER_REFUSED: "Refused",
  FUTURE_DELIVERY_REQUESTED: "Future delivery",
  COD_NOT_READY: "Cash not ready",
};

// Unknown reason codes still show something readable.
export function reasonLabel(code: string): string {
  return REASON_LABEL[code] ?? code.replace(/_/g, " ").toLowerCase();
}

export type Status = "Waiting" | "Chatting" | "Rescued" | "RTO" | "Escalated" | "Opted out" | "Closed";
export const STATUSES: Status[] = ["Waiting", "Chatting", "Rescued", "RTO", "Escalated", "Opted out", "Closed"];

export function statusOf(o: Order): Status {
  if (o.outcome === "opt_out" || o.state === "opted_out") return "Opted out";
  if (o.outcome === "rto") return "RTO";
  if (o.outcome) return "Rescued"; // reattempt, address or prepaid
  if (o.state === "ops" || o.owner === "human") return "Escalated";
  if (o.state === "closed") return "Closed";
  if (o.state === "confirming" || o.state === "writing") return "Chatting";
  return "Waiting";
}

// Tomorrow's weekday name, skipping Sunday (no Sunday deliveries).
export function nextDeliveryDay(): string {
  const d = new Date();
  d.setDate(d.getDate() + 1);
  if (d.getDay() === 0) d.setDate(d.getDate() + 1);
  return d.toLocaleDateString("en-US", { weekday: "long" });
}

export function clock(iso: string): string {
  return new Date(iso).toLocaleTimeString("en-IN", { hour: "2-digit", minute: "2-digit" });
}

export function seconds(s: number | null): string {
  if (s === null) return "-";
  return s < 90 ? `${Math.round(s)}s` : `${Math.round(s / 60)}m`;
}

export const SAVED_PER_ORDER = 175; // midpoint of the Rs 150-200 RTO cost in the brief
