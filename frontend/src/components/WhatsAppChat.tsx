import { useEffect, useRef, useState } from "react";
import { Bot, CheckCheck, Send, TriangleAlert, UserRound } from "lucide-react";
import type { OrderDetail } from "../types";
import { clock, nextDeliveryDay, reasonLabel } from "../helpers";

interface Props {
  detail: OrderDetail | null;
  typing: boolean;
  optimistic: string | null; // the customer's message while we wait for the reply
  onSend: (text: string, as: "customer" | "ops") => void;
  onTakeover: () => void;
  onRelease: () => void;
}

export default function WhatsAppChat({ detail, typing, optimistic, onSend, onTakeover, onRelease }: Props) {
  const [text, setText] = useState("");
  const [as, setAs] = useState<"customer" | "ops">("customer");
  const bottom = useRef<HTMLDivElement>(null);

  useEffect(() => {
    bottom.current?.scrollIntoView({ behavior: "smooth" });
  }, [detail?.messages.length, typing, optimistic]);

  if (!detail) {
    return <div className="h-full flex items-center justify-center text-sm text-neutral-500">Select an order on the left to open its chat.</div>;
  }

  const human = detail.owner === "human";
  const escalated = detail.state === "ops" || human;
  const quick = [
    `Deliver ${nextDeliveryDay()} evening`,
    "Flat 402, Green Park, near City Mall, 110016",
    "I didn't order this",
    "Pay online instead",
    "Yes",
    "STOP",
  ];

  function send(value: string) {
    const v = value.trim();
    if (!v) return;
    onSend(v, human ? as : "customer");
    setText("");
  }

  return (
    <div className="flex flex-col h-full">
      <div className="px-4 py-3 border-b border-neutral-200 dark:border-neutral-800 flex items-center gap-3">
        <div>
          <div className="font-medium text-sm">{detail.customer || "Customer"} · {detail.phone}</div>
          <div className="text-xs text-neutral-500">{detail.brand} · {detail.awb} · {reasonLabel(detail.reason)}</div>
        </div>
        <div className="ml-auto">
          {human ? (
            <button onClick={onRelease} className="flex items-center gap-1.5 text-xs border border-neutral-300 dark:border-neutral-700 rounded px-2.5 py-1.5">
              <Bot size={13} /> Hand back to agent
            </button>
          ) : (
            <button onClick={onTakeover} className="flex items-center gap-1.5 text-xs border border-neutral-300 dark:border-neutral-700 rounded px-2.5 py-1.5">
              <UserRound size={13} /> Take over
            </button>
          )}
        </div>
      </div>

      {escalated && (
        <div className="flex items-center gap-2 bg-amber-100 text-amber-900 text-sm px-4 py-2">
          <TriangleAlert size={15} />
          {human ? "Ops has taken over this chat · the agent is paused" : "Escalated to Ops Team · Manual call queued"}
        </div>
      )}

      <div className="flex-1 overflow-y-auto p-4 space-y-2 bg-[#efeae2] dark:bg-[#0b141a]">
        {detail.messages.map((m, i) => (
          <Bubble key={i} role={m.role} text={m.text} time={clock(m.at)} />
        ))}
        {optimistic && <Bubble role="customer" text={optimistic} time="" />}
        {typing && (
          <div className="max-w-[60%] rounded-lg bg-white dark:bg-[#202c33] px-3 py-2 text-sm text-neutral-500">typing…</div>
        )}
        <div ref={bottom} />
      </div>

      <div className="border-t border-neutral-200 dark:border-neutral-800 p-3 space-y-2">
        {!human && (
          <div className="flex flex-wrap gap-1.5">
            {quick.map((q) => (
              <button key={q} onClick={() => send(q)} className="text-xs border border-neutral-300 dark:border-neutral-700 rounded-full px-3 py-1 hover:bg-neutral-100 dark:hover:bg-neutral-900">
                {q.length > 28 ? q.slice(0, 26) + "…" : q}
              </button>
            ))}
          </div>
        )}
        <div className="flex gap-2">
          {human && (
            <select value={as} onChange={(e) => setAs(e.target.value as "customer" | "ops")} className="border border-neutral-300 dark:border-neutral-700 bg-transparent rounded px-2 text-xs">
              <option value="ops">Reply as Ops</option>
              <option value="customer">Type as customer</option>
            </select>
          )}
          <input
            value={text}
            onChange={(e) => setText(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && send(text)}
            placeholder={human && as === "ops" ? "Message the customer as Ops" : "Type the customer's reply"}
            className="flex-1 border border-neutral-300 dark:border-neutral-700 bg-transparent rounded px-3 py-2 text-sm"
          />
          <button onClick={() => send(text)} className="rounded bg-[#10B981] text-white px-3" aria-label="Send">
            <Send size={16} />
          </button>
        </div>
      </div>
    </div>
  );
}

function Bubble({ role, text, time }: { role: string; text: string; time: string }) {
  const mine = role === "customer";
  const style = mine
    ? "ml-auto bg-[#d9fdd3] dark:bg-[#005c4b]"
    : role === "human"
    ? "bg-sky-100 dark:bg-sky-900"
    : "bg-white dark:bg-[#202c33]";
  return (
    <div className={`max-w-[75%] rounded-lg px-3 py-2 text-sm whitespace-pre-wrap text-neutral-900 dark:text-neutral-100 ${style}`}>
      {role === "human" && <div className="text-[11px] font-medium text-sky-700 dark:text-sky-300 mb-0.5">Ops</div>}
      {text}
      <div className="flex justify-end items-center gap-1 text-[10px] text-neutral-500 mt-1">
        {time}
        {mine && time && <CheckCheck size={12} />}
      </div>
    </div>
  );
}
