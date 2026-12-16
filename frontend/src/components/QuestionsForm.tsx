import { useState } from "react";

interface Props {
  questions: string[];
  onSubmit: (answer: string) => void;
  loading: boolean;
}

export default function QuestionsForm({ questions, onSubmit, loading }: Props) {
  const [answers, setAnswers] = useState<string[]>(() => questions.map(() => ""));

  function setAnswer(index: number, value: string) {
    setAnswers((prev) => prev.map((a, i) => (i === index ? value : a)));
  }

  function submit(e: React.FormEvent) {
    e.preventDefault();
    const lines = questions.map((q, i) => {
      const a = answers[i]?.trim() || "(no answer)";
      return `${i + 1}. ${q}\n   ${a}`;
    });
    onSubmit(lines.join("\n"));
  }

  return (
    <form className="hitl-form" onSubmit={submit}>
      <p className="hitl-prompt">Reply to the agent to continue the run:</p>
      {questions.map((q, i) => (
        <div className="field" key={`${i}-${q}`}>
          <label htmlFor={`q-${i}`}>{q}</label>
          <input
            id={`q-${i}`}
            value={answers[i] ?? ""}
            onChange={(e) => setAnswer(i, e.target.value)}
            placeholder="Your answer..."
            autoFocus={i === 0}
          />
        </div>
      ))}
      <div className="hitl-actions">
        <button type="submit" className="primary" disabled={loading}>
          {loading ? "Working..." : "Send answer & resume"}
        </button>
      </div>
    </form>
  );
}
