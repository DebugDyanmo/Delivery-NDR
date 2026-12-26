import { useEffect, useState } from "react";
import * as api from "./api";
import type { Metrics, Order, OrderDetail } from "./types";
import { nextDeliveryDay, statusOf } from "./helpers";
import type { Status } from "./helpers";
import Login from "./components/Login";
import TopBar from "./components/TopBar";
import OrderList from "./components/OrderList";
import WhatsAppChat from "./components/WhatsAppChat";
import TmsLogDrawer from "./components/TmsLogDrawer";

const wait = (ms: number) => new Promise((r) => setTimeout(r, ms));

export default function App() {
  const [authed, setAuthed] = useState(false);
  const [dark, setDark] = useState(window.matchMedia("(prefers-color-scheme: dark)").matches);
  const [orders, setOrders] = useState<Order[]>([]);
  const [metrics, setMetrics] = useState<Metrics | null>(null);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [detail, setDetail] = useState<OrderDetail | null>(null);
  const [typing, setTyping] = useState(false);
  const [optimistic, setOptimistic] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState("");
  const [status, setStatus] = useState<Status | "All">("All");
  const [reason, setReason] = useState("");
  const [search, setSearch] = useState("");

  useEffect(() => {
    document.documentElement.classList.toggle("dark", dark);
  }, [dark]);

  function say(msg: string) {
    setNotice(msg);
    setTimeout(() => setNotice(""), 5000);
  }

  // Run an API call; a 401 sends the user back to the login screen.
  async function safe<T>(fn: () => Promise<T>): Promise<T | undefined> {
    try {
      return await fn();
    } catch (e) {
      if ((e as { status?: number }).status === 401) setAuthed(false);
      else say("Something went wrong talking to the server. Try again.");
    }
  }

  async function refresh() {
    const [o, m] = await Promise.all([api.listOrders(), api.getMetrics()]);
    setOrders(o);
    setMetrics(m);
  }

  async function loadDetail(id: string) {
    setDetail(await api.getDetail(id));
  }

  // Live list: poll every 5 seconds.
  useEffect(() => {
    if (!authed) return;
    safe(refresh);
    const t = setInterval(() => safe(refresh), 5000);
    return () => clearInterval(t);
  }, [authed]);

  // Open chat: poll every 3 seconds so reminders and ops messages show up.
  useEffect(() => {
    if (!authed || !selectedId) {
      setDetail(null);
      return;
    }
    safe(() => loadDetail(selectedId));
    const t = setInterval(() => safe(() => loadDetail(selectedId)), 3000);
    return () => clearInterval(t);
  }, [authed, selectedId]);

  async function send(text: string, as: "customer" | "ops") {
    if (!selectedId) return;
    if (as === "ops") {
      await safe(() => api.opsReply(selectedId, text));
    } else {
      setOptimistic(text);
      setTyping(true);
      await safe(() => api.customerSend(selectedId, text));
      setTyping(false);
      setOptimistic(null);
    }
    await safe(() => loadDetail(selectedId));
    safe(refresh);
  }

  async function takeover() {
    if (!selectedId) return;
    await safe(() => api.takeover(selectedId));
    await safe(() => loadDetail(selectedId));
  }

  async function release() {
    if (!selectedId) return;
    await safe(() => api.release(selectedId));
    await safe(() => loadDetail(selectedId));
  }

  // "+ Trigger NDR": ask the server to pull one more open NDR from the TMS.
  async function trigger() {
    setBusy(true);
    const r = await safe(() => api.syncOrders(1));
    if (r) {
      if (r.started === 0) say("Every open NDR already has a conversation.");
      else say("New failed order pulled from the TMS.");
      await safe(refresh);
    }
    setBusy(false);
  }

  // "Run Demo": a real conversation on a real waiting order, played step by step.
  async function demo() {
    const target = orders.find((o) => statusOf(o) === "Waiting" && o.owner === "bot" && o.reason === "CUSTOMER_NOT_REACHABLE")
      ?? orders.find((o) => statusOf(o) === "Waiting" && o.owner === "bot");
    if (!target) {
      say("No waiting order to demo. Click + Trigger NDR first.");
      return;
    }
    setBusy(true);
    setSelectedId(target.id);
    await wait(1200);
    for (const line of [`Deliver ${nextDeliveryDay()} evening`, "Yes"]) {
      setOptimistic(line);
      setTyping(true);
      await safe(() => api.customerSend(target.id, line));
      setTyping(false);
      setOptimistic(null);
      await safe(() => loadDetail(target.id));
      await wait(1500);
    }
    await safe(refresh);
    setBusy(false);
  }

  if (!authed) return <Login onDone={() => setAuthed(true)} />;

  const shown = orders.filter(
    (o) =>
      (status === "All" || statusOf(o) === status) &&
      (!reason || o.reason === reason) &&
      (!search || o.awb.toLowerCase().includes(search.toLowerCase()))
  );

  return (
    <div className="h-screen flex flex-col">
      <TopBar metrics={metrics} dark={dark} busy={busy} onToggleTheme={() => setDark(!dark)} onTrigger={trigger} onDemo={demo} />
      {notice && <div className="bg-neutral-100 dark:bg-neutral-900 text-sm px-5 py-2 border-b border-neutral-200 dark:border-neutral-800">{notice}</div>}
      <div className="flex-1 min-h-0 grid grid-cols-1 md:grid-cols-[38%_62%]">
        <aside className="border-r border-neutral-200 dark:border-neutral-800 min-h-0">
          <OrderList
            orders={shown}
            selectedId={selectedId}
            onSelect={setSelectedId}
            status={status}
            reason={reason}
            search={search}
            onStatus={setStatus}
            onReason={setReason}
            onSearch={setSearch}
          />
        </aside>
        <main className="flex flex-col min-h-0">
          <div className="flex-1 min-h-0">
            <WhatsAppChat detail={detail} typing={typing} optimistic={optimistic} onSend={send} onTakeover={takeover} onRelease={release} />
          </div>
          <TmsLogDrawer detail={detail} />
        </main>
      </div>
    </div>
  );
}
