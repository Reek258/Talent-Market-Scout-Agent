import type { RunNotes } from "../types";

interface Props {
  notes: RunNotes;
}

export default function RunNotesSection({ notes }: Props) {
  return (
    <details className="run-notes">
      <summary>Run notes</summary>
      <div className="run-notes-body">
        {notes.questions_and_answers.length > 0 && (
          <>
            <h4>Clarifications</h4>
            <ul>
              {notes.questions_and_answers.map((qa, i) => (
                <li key={i}>
                  <strong>Q:</strong> {qa.question}
                  <br />
                  <strong>A:</strong> {qa.answer}
                </li>
              ))}
            </ul>
          </>
        )}

        <h4>Summary</h4>
        <ul>
          <li>Postings analysed: {notes.postings_analysed}</li>
          <li>Search retries: {notes.retries}</li>
          {notes.model && <li>Model: {notes.model}</li>}
          {notes.generated_at && <li>Generated: {notes.generated_at}</li>}
        </ul>

        {notes.assumptions.length > 0 && (
          <>
            <h4>Assumptions</h4>
            <ul>
              {notes.assumptions.map((a, i) => (
                <li key={i}>{a}</li>
              ))}
            </ul>
          </>
        )}

        {notes.errors.length > 0 && (
          <>
            <h4>Errors</h4>
            <ul>
              {notes.errors.map((e, i) => (
                <li key={i}>{e}</li>
              ))}
            </ul>
          </>
        )}

        <h4>Limitations</h4>
        <ul>
          {notes.limitations.map((l, i) => (
            <li key={i}>{l}</li>
          ))}
        </ul>
      </div>
    </details>
  );
}
