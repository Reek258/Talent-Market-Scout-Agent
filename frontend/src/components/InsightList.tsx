import type { Insight } from "../types";

interface Props {
  insights: Insight[];
}

export default function InsightList({ insights }: Props) {
  if (!insights.length) {
    return <p className="muted">No insights for this run.</p>;
  }
  return (
    <ul className="insights">
      {insights.map((ins, i) => (
        <li key={i}>
          <span>{ins.finding}</span>
          <span className="insight-meta">
            [{ins.confidence}, {ins.evidence_count} postings]
          </span>
        </li>
      ))}
    </ul>
  );
}
