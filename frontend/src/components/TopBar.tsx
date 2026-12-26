import { Moon, Play, Plus, Sun } from "lucide-react";
import type { Metrics } from "../types";
import { SAVED_PER_ORDER, seconds } from "../helpers";

interface Props {
  metrics: Metrics | null;
  dark: boolean;
  busy: boolean;
  onToggleTheme: () => void;
  onTrigger: () => void;
  onDemo: () => void;
}

export default function TopBar({ metrics, dark, busy, onToggleTheme, onTrigger, onDemo }: Props) {
  const rescued = metrics?.rescued ?? 0;
  const contacted = metrics?.contacted ?? 0;
  const btn = "flex items-center gap-1.5 rounded border border-neutral-300 dark:border-neutral-700 px-3 py-1.5 text-sm disabled:opacity-50";
  return (
    <header className="border-b border-neutral-200 dark:border-neutral-800 px-5 py-3 flex flex-wrap items-center gap-x-6 gap-y-2">
      <h1 className="font-semibold">Dellivery · NDR Rescue</h1>
      <div className="flex gap-5 text-sm">
        <span>Rescued: <b className="text-[#10B981]">{rescued}</b> / {contacted}</span>
        <span>₹ Saved: <b>₹{(rescued * SAVED_PER_ORDER).toLocaleString("en-IN")}</b></span>
        <span className="hidden lg:inline text-neutral-500">
          Rescue rate {metrics?.rescued_pct ?? 0}% · Resolved {metrics?.resolved ?? 0} · Avg time {seconds(metrics?.avg_time_to_resolve_sec ?? null)} · With ops {metrics?.handed_to_ops ?? 0}
        </span>
      </div>
      <div className="ml-auto flex gap-2">
        <button className={btn} onClick={onDemo} disabled={busy}><Play size={14} /> Run Demo</button>
        <button className={btn} onClick={onTrigger} disabled={busy}><Plus size={14} /> Trigger NDR</button>
        <button className={btn} onClick={onToggleTheme} aria-label="Toggle theme">
          {dark ? <Sun size={14} /> : <Moon size={14} />}
        </button>
      </div>
    </header>
  );
}
