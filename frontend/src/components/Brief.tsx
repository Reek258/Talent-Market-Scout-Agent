import { useState } from "react";
import type { Brief as BriefModel } from "../types";
import { fmtMoney, outlookClass } from "../format";
import SalaryBar from "./SalaryBar";
import SkillList from "./SkillList";
import InsightList from "./InsightList";
import RunNotesSection from "./RunNotes";

interface Props {
  brief: BriefModel;
  markdown: string;
}

export default function Brief({ brief, markdown }: Props) {
  const [copied, setCopied] = useState(false);

  async function copy() {
    try {
      await navigator.clipboard.writeText(markdown || "");
      setCopied(true);
      window.setTimeout(() => setCopied(false), 2000);
    } catch {
      setCopied(false);
    }
  }

  const { demand, compensation, skills, recommendation, hiring_outlook } = brief;

  return (
    <article className="brief card">
      <header className="brief-head">
        <h2>
          {brief.role}
          {brief.location ? `, ${brief.location}` : ""}
        </h2>
        <p className={`outlook ${outlookClass(hiring_outlook.value)}`}>
          <strong>{hiring_outlook.value}:</strong> {hiring_outlook.reason}
        </p>
        {brief.summary && <p className="summary">{brief.summary}</p>}
      </header>

      <section className="section">
        <h3>Demand</h3>
        <div className="stat-grid">
          <div className="stat">
            <span className="stat-num">{demand.relevant_postings}</span>
            <span className="stat-label">relevant postings</span>
          </div>
          <div className="stat">
            <span className="stat-num">{demand.posted_last_7_days}</span>
            <span className="stat-label">posted last 7 days</span>
          </div>
          <div className="stat">
            <span className="stat-num">{demand.posted_last_30_days}</span>
            <span className="stat-label">posted last 30 days</span>
          </div>
          <div className="stat">
            <span className="stat-num">{demand.unique_employers}</span>
            <span className="stat-label">unique employers</span>
          </div>
        </div>
        {demand.top_employers.length > 0 && (
          <p className="muted">
            Top employers: {demand.top_employers.slice(0, 5).map((e) => e.name).join(", ")}
          </p>
        )}
        <p className="muted">Confidence: {demand.confidence}</p>
      </section>

      <section className="section">
        <h3>Pay</h3>
        <SalaryBar compensation={compensation} />
      </section>

      <section className="section">
        <h3>Skills</h3>
        <SkillList skills={skills} />
      </section>

      <section className="section">
        <h3>Insights</h3>
        <InsightList insights={brief.insights} />
      </section>

      <section className="section">
        <h3>Recommendation</h3>
        <p>
          <strong>{recommendation.job_title || "n/a"}</strong>
        </p>
        <p className="muted">
          {recommendation.salary_band
            ? `Band: ${fmtMoney(recommendation.salary_band.low, recommendation.salary_band.currency)} – ${fmtMoney(
                recommendation.salary_band.high,
                recommendation.salary_band.currency,
              )}`
            : "Salary band: not enough disclosed pay"}
        </p>
        {recommendation.top_skills.length > 0 && (
          <p className="muted">Lead skills: {recommendation.top_skills.join(", ")}</p>
        )}
      </section>

      <RunNotesSection notes={brief.run_notes} />

      <div className="brief-actions">
        <button type="button" className="primary" onClick={copy}>
          {copied ? "Copied" : "Copy Markdown"}
        </button>
      </div>
    </article>
  );
}
