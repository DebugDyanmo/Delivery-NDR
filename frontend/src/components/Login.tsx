import { useState } from "react";
import { setAuth, getMetrics } from "../api";

export default function Login({ onDone }: { onDone: () => void }) {
  const [user, setUser] = useState("ops");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");

  async function submit() {
    setAuth(user, password);
    try {
      await getMetrics(); // any ops call proves the login works
      onDone();
    } catch {
      setError("Wrong username or password");
    }
  }

  return (
    <div className="min-h-screen flex items-center justify-center p-6">
      <div className="w-full max-w-sm border border-neutral-200 dark:border-neutral-800 rounded-lg p-6 bg-white dark:bg-neutral-900">
        <h1 className="text-lg font-semibold">Dellivery · NDR Rescue</h1>
        <p className="text-sm text-neutral-500 mt-1 mb-5">Ops console login</p>
        <input
          className="w-full border border-neutral-300 dark:border-neutral-700 bg-transparent rounded px-3 py-2 text-sm mb-3"
          value={user}
          onChange={(e) => setUser(e.target.value)}
          placeholder="Username"
        />
        <input
          type="password"
          className="w-full border border-neutral-300 dark:border-neutral-700 bg-transparent rounded px-3 py-2 text-sm mb-3"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          onKeyDown={(e) => e.key === "Enter" && submit()}
          placeholder="Password"
        />
        {error && <p className="text-sm text-[#E63946] mb-3">{error}</p>}
        <button onClick={submit} className="w-full rounded bg-neutral-900 text-white dark:bg-white dark:text-neutral-900 py-2 text-sm font-medium">
          Sign in
        </button>
      </div>
    </div>
  );
}
