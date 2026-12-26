import { useState } from "react";
import { ChevronDown, ChevronRight } from "lucide-react";
import type { OrderDetail } from "../types";
import { clock } from "../helpers";

const WRITE_EVENTS = ["TMS_WRITE_OK", "TMS_WRITE_UNKNOWN", "TMS_WRITE_REJECTED", "TMS_WRITE_GAVE_UP"];

export default function TmsLogDrawer({ detail }: { detail: OrderDetail | null }) {
  const [open, setOpen] = useState(false);
  if (!detail) return null;

  const names = detail.timeline.map((e) => e.event);
  const lastWrite = [...detail.timeline].reverse().find((e) => WRITE_EVENTS.includes(e.event));
  const steps = [
    { label: "Webhook received", done: names.includes("CONVERSATION_STARTED") },
    { label: "Intent parsed", done: names.includes("CUSTOMER_MESSAGE") && !!detail.intent },
    { label: lastWrite?.event === "TMS_WRITE_OK" ? "TMS updated" : lastWrite ? "TMS write pending" : "TMS update", done: lastWrite?.event === "TMS_WRITE_OK" },
  ];
  // A summary of what was (or will be) written back, built from the saved conversation.
  const payload = {
    awb: detail.awb,
    action: detail.intent,
    ...detail.slots,
    tms_result: lastWrite ? lastWrite.event : "not sent yet",
  };

  return (
    <div className="border-t border-neutral-200 dark:border-neutral-800 text-sm">
      <button onClick={() => setOpen(!open)} className="w-full flex items-center gap-2 px-4 py-2 text-left">
        {open ? <ChevronDown size={15} /> : <ChevronRight size={15} />}
        <span className="font-medium">Behind the Scenes (TMS Write-Back)</span>
        <span className="ml-auto flex gap-3 text-xs text-neutral-500">
          {steps.map((s, i) => (
            <span key={i} className={s.done ? "text-[#10B981]" : ""}>{s.done ? "✓" : "○"} {s.label}</span>
          ))}
        </span>
      </button>
      {open && (
        <div className="px-4 pb-3 grid md:grid-cols-2 gap-3">
          <pre className="text-xs bg-neutral-100 dark:bg-neutral-900 rounded p-3 overflow-x-auto">{JSON.stringify(payload, null, 2)}</pre>
          <ul className="text-xs space-y-1 max-h-40 overflow-y-auto">
            {detail.timeline.map((e, i) => (
              <li key={i} className="flex gap-2">
                <span className="text-neutral-500 w-12 shrink-0">{clock(e.at)}</span>
                <span>{e.event}</span>
                <span className="text-neutral-500 truncate">{Object.keys(e.detail).length ? JSON.stringify(e.detail) : ""}</span>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}
