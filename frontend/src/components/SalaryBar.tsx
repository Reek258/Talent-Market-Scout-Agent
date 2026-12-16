import type { Compensation } from "../types";
import { fmtMoney } from "../format";

interface Props {
  compensation: Compensation;
}

export default function SalaryBar({ compensation }: Props) {
  if (compensation.status !== "ok" || !compensation.band) {
    return <p className="muted">{compensation.note || "Not enough postings state pay to give a range."}</p>;
  }

  const { low, high, currency } = compensation.band;
  const median = compensation.median ?? low;
  const span = high - low || 1;
  const medianPos = Math.min(100, Math.max(0, ((median - low) / span) * 100));

  return (
    <div className="salary">
      <div className="salary-track" aria-hidden="true">
        <div className="salary-fill" />
        <div className="salary-median" style={{ left: `${medianPos}%` }} />
      </div>
      <div className="salary-labels">
        <span>{fmtMoney(low, currency)}</span>
        <span className="salary-mid">median {fmtMoney(median, currency)}</span>
        <span>{fmtMoney(high, currency)}</span>
      </div>
      <p className="muted">
        25th–75th percentile, based on {compensation.sample_size} postings with stated pay
        {" · "}
        {Math.round(compensation.disclosure_rate * 100)}% disclose pay
        {" · confidence "}
        {compensation.confidence}
      </p>
    </div>
  );
}
