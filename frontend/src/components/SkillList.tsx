import type { Skills } from "../types";
import { pct } from "../format";

interface Props {
  skills: Skills;
}

export default function SkillList({ skills }: Props) {
  if (!skills.top_skills.length) {
    return <p className="muted">No skills were extracted from these postings.</p>;
  }
  return (
    <div className="skills">
      {skills.top_skills.slice(0, 10).map((s) => (
        <div className="skill" key={s.name}>
          <span className="skill-name">{s.name}</span>
          <span className="skill-bar">
            <span className="skill-fill" style={{ width: pct(s.share) }} />
          </span>
          <span className="skill-share">{pct(s.share)}</span>
        </div>
      ))}
      <p className="muted">Confidence: {skills.confidence}</p>
    </div>
  );
}
