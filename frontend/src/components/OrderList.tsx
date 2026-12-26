import type { Order } from "../types";
import { reasonLabel, statusOf, STATUSES } from "../helpers";
import type { Status } from "../helpers";

interface Props {
  orders: Order[];
  selectedId: string | null;
  onSelect: (id: string) => void;
  status: Status | "All";
  reason: string;
  search: string;
  onStatus: (s: Status | "All") => void;
  onReason: (r: string) => void;
  onSearch: (q: string) => void;
}

const STATUS_STYLE: Record<Status, string> = {
  Waiting: "text-neutral-500",
  Chatting: "text-blue-600 dark:text-blue-400",
  Rescued: "text-[#10B981]",
  RTO: "text-neutral-900 dark:text-neutral-100 font-semibold",
  Escalated: "text-amber-600",
  "Opted out": "text-neutral-500",
  Closed: "text-neutral-500",
};

export default function OrderList(p: Props) {
  const field = "border border-neutral-300 dark:border-neutral-700 bg-transparent rounded px-2 py-1 text-xs";
  return (
    <div className="flex flex-col h-full">
      <div className="p-3 border-b border-neutral-200 dark:border-neutral-800 flex flex-wrap gap-2">
        <input className={field + " flex-1 min-w-24"} placeholder="Search AWB" value={p.search} onChange={(e) => p.onSearch(e.target.value)} />
        <select className={field} value={p.status} onChange={(e) => p.onStatus(e.target.value as Status | "All")}>
          <option value="All">All statuses</option>
          {STATUSES.map((s) => <option key={s}>{s}</option>)}
        </select>
        <select className={field} value={p.reason} onChange={(e) => p.onReason(e.target.value)}>
          <option value="">All reasons</option>
          <option value="CUSTOMER_NOT_REACHABLE">Unreachable</option>
          <option value="ADDRESS_ISSUE">Wrong address</option>
          <option value="CUSTOMER_REFUSED">Refused</option>
          <option value="FUTURE_DELIVERY_REQUESTED">Future delivery</option>
          <option value="COD_NOT_READY">Cash not ready</option>
        </select>
      </div>
      <ul className="overflow-y-auto flex-1">
        {p.orders.length === 0 && <li className="p-6 text-sm text-neutral-500">No orders match these filters.</li>}
        {p.orders.map((o) => {
          const st = statusOf(o);
          return (
            <li key={o.id}>
              <button
                onClick={() => p.onSelect(o.id)}
                className={`w-full text-left px-4 py-3 border-b border-neutral-200 dark:border-neutral-800 ${
                  p.selectedId === o.id ? "bg-neutral-100 dark:bg-neutral-900" : "hover:bg-neutral-50 dark:hover:bg-neutral-900/50"
                }`}
              >
                <div className="flex justify-between items-baseline">
                  <span className="font-medium text-sm">{o.customer || "Customer"}</span>
                  <span className={`text-xs ${STATUS_STYLE[st]}`}>{st}</span>
                </div>
                <div className="text-xs text-neutral-500 mt-0.5">{o.brand} · {o.awb}</div>
                <div className="flex items-center gap-2 mt-2">
                  <span className="rounded-full bg-[#E63946]/10 text-[#E63946] px-2 py-0.5 text-xs">{reasonLabel(o.reason)}</span>
                  {o.amount ? <span className="text-xs text-neutral-500">COD ₹{o.amount}</span> : null}
                </div>
              </button>
            </li>
          );
        })}
      </ul>
    </div>
  );
}
