import { useState } from "react";
import type { RunRequest } from "../types";

interface Props {
  onSubmit: (req: RunRequest) => void;
  loading: boolean;
  initial: RunRequest | null;
  compact?: boolean;
}

const SENIORITY = ["any", "junior", "mid", "senior", "lead"];
const WORK_MODE = ["any", "remote", "hybrid", "onsite"];
const CURRENCY = ["local", "USD", "INR"];

export default function RequestForm({ onSubmit, loading, initial, compact }: Props) {
  const [role, setRole] = useState(initial?.role ?? "");
  const [location, setLocation] = useState(initial?.location ?? "");
  const [seniority, setSeniority] = useState(initial?.seniority ?? "any");
  const [workMode, setWorkMode] = useState(initial?.work_mode ?? "any");
  const [currency, setCurrency] = useState(initial?.currency ?? "local");
  const [details, setDetails] = useState(initial?.details ?? "");

  function submit(e: React.FormEvent) {
    e.preventDefault();
    if (!role.trim() || !location.trim()) return;
    onSubmit({
      role: role.trim(),
      location: location.trim(),
      seniority,
      work_mode: workMode,
      currency,
      details: details.trim(),
      country_code: "in",
    });
  }

  return (
    <form className={compact ? "request-form" : "card request-form"} onSubmit={submit}>
      <div className="field">
        <label htmlFor="role">Role</label>
        <input
          id="role"
          value={role}
          onChange={(e) => setRole(e.target.value)}
          placeholder="Data Analyst"
          required
        />
      </div>

      <div className="field">
        <label htmlFor="location">Location</label>
        <input
          id="location"
          value={location}
          onChange={(e) => setLocation(e.target.value)}
          placeholder="Bangalore"
          required
        />
      </div>

      <div className="row">
        <div className="field">
          <label htmlFor="seniority">Seniority</label>
          <select id="seniority" value={seniority} onChange={(e) => setSeniority(e.target.value)}>
            {SENIORITY.map((s) => (
              <option key={s} value={s}>
                {s}
              </option>
            ))}
          </select>
        </div>

        <div className="field">
          <label htmlFor="work-mode">Work mode</label>
          <select id="work-mode" value={workMode} onChange={(e) => setWorkMode(e.target.value)}>
            {WORK_MODE.map((w) => (
              <option key={w} value={w}>
                {w}
              </option>
            ))}
          </select>
        </div>

        <div className="field">
          <label htmlFor="currency">Currency</label>
          <select id="currency" value={currency} onChange={(e) => setCurrency(e.target.value)}>
            {CURRENCY.map((c) => (
              <option key={c} value={c}>
                {c}
              </option>
            ))}
          </select>
        </div>
      </div>

      <div className="field">
        <label htmlFor="details">Details (optional)</label>
        <textarea
          id="details"
          value={details}
          onChange={(e) => setDetails(e.target.value)}
          rows={3}
          placeholder="Anything the brief should focus on"
        />
      </div>

      <button type="submit" className="primary" disabled={loading || !role.trim() || !location.trim()}>
        {loading ? "Working..." : compact ? "Run again" : "Create brief"}
      </button>
    </form>
  );
}
