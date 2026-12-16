import { useState } from "react";
import { createRun, resumeRun } from "./api";
import type { Brief as BriefModel, RunRequest, RunResponse } from "./types";
import RequestForm from "./components/RequestForm";
import QuestionsForm from "./components/QuestionsForm";
import Brief from "./components/Brief";

type Msg =
  | { id: string; role: "user"; text: string }
  | { id: string; role: "agent"; text: string; questions?: string[] }
  | { id: string; role: "status"; text: string };

const uid = () => Math.random().toString(36).slice(2);

function requestSummary(r: RunRequest): string {
  const bits = [r.role, r.location, r.seniority !== "any" ? r.seniority : "", r.work_mode !== "any" ? r.work_mode : "", r.details]
    .filter(Boolean);
  return `Find talent market brief for: ${bits.join(" · ")}`;
}

export default function App() {
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [threadId, setThreadId] = useState("");
  const [messages, setMessages] = useState<Msg[]>([]);
  const [pendingQuestions, setPendingQuestions] = useState<string[]>([]);
  const [brief, setBrief] = useState<BriefModel | null>(null);
  const [markdown, setMarkdown] = useState("");
  const [lastRequest, setLastRequest] = useState<RunRequest | null>(null);

  const awaitingInput = pendingQuestions.length > 0 && !loading;

  function apply(res: RunResponse) {
    setThreadId(res.thread_id);
    if (res.status === "needs_input") {
      const qs = res.questions ?? [];
      setPendingQuestions(qs);
      setMessages((m) => [...m.filter((x) => x.role !== "status"), { id: uid(), role: "agent", text: "I need a bit more detail before searching.", questions: qs }]);
      return;
    }
    if (res.status === "error") {
      setError(res.error ?? "The run failed.");
      setMessages((m) => m.filter((x) => x.role !== "status"));
      return;
    }
    setPendingQuestions([]);
    setBrief(res.brief ?? null);
    setMarkdown(res.markdown ?? "");
    setMessages((m) => [...m.filter((x) => x.role !== "status"), { id: uid(), role: "agent", text: "Brief ready." }]);
  }

  async function handleCreate(req: RunRequest) {
    setLoading(true);
    setError(null);
    setLastRequest(req);
    setBrief(null);
    setMarkdown("");
    setPendingQuestions([]);
    setMessages([{ id: uid(), role: "user", text: requestSummary(req) }, { id: uid(), role: "status", text: "Agent is planning the search..." }]);
    try {
      apply(await createRun(req));
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
      setMessages((m) => m.filter((x) => x.role !== "status"));
    } finally {
      setLoading(false);
    }
  }

  async function handleAnswers(answer: string) {
    setLoading(true);
    setError(null);
    setMessages((m) => [...m, { id: uid(), role: "user", text: answer }, { id: uid(), role: "status", text: "Resuming agent with your input..." }]);
    setPendingQuestions([]);
    try {
      apply(await resumeRun(threadId, answer));
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
      setMessages((m) => m.filter((x) => x.role !== "status"));
    } finally {
      setLoading(false);
    }
  }

  function reset() {
    setError(null);
    setBrief(null);
    setMarkdown("");
    setPendingQuestions([]);
    setThreadId("");
    setMessages([]);
  }

  return (
    <main className="page">
      <header className="masthead">
        <div>
          <p className="eyebrow">Human-in-the-loop market research</p>
          <h1>Talent Market Scout</h1>
        </div>
        {messages.length > 0 && <button type="button" className="ghost" onClick={reset}>New brief</button>}
      </header>

      <div className="workspace">
        <section className="panel">
          <h2 className="panel-title">Request</h2>
          <RequestForm onSubmit={handleCreate} loading={loading} initial={lastRequest} compact={messages.length > 0} />
        </section>

        <section className="panel conversation">
          <div className="panel-title-row">
            <h2 className="panel-title">Agent conversation</h2>
            {awaitingInput && <span className="badge badge-wait">Your input needed</span>}
            {loading && <span className="badge">Working</span>}
          </div>

          {messages.length === 0 ? (
            <p className="muted empty">Submit a request to start. If the agent is unsure, it will pause here and ask you.</p>
          ) : (
            <div className="messages" aria-live="polite">
              {messages.map((m) => (
                <div key={m.id} className={`msg msg-${m.role}`}>
                  <div className="msg-meta">{m.role === "user" ? "You" : m.role === "agent" ? "Scout agent" : "Status"}</div>
                  <div className="msg-body">
                    <p>{m.text}</p>
                    {m.role === "agent" && m.questions && m.questions.length > 0 && (
                      <ul className="question-list">
                        {m.questions.map((q, i) => <li key={i}>{q}</li>)}
                      </ul>
                    )}
                  </div>
                </div>
              ))}
            </div>
          )}

          {error && (
            <div className="error" role="alert">
              <p>{error}</p>
              <button type="button" className="ghost" onClick={() => setError(null)}>Dismiss</button>
            </div>
          )}

          {awaitingInput && (
            <QuestionsForm questions={pendingQuestions} onSubmit={handleAnswers} loading={loading} />
          )}
        </section>
      </div>

      {brief && (
        <>
          <Brief brief={brief} markdown={markdown} />
          <button type="button" className="ghost start-over" onClick={reset}>Start another brief</button>
        </>
      )}

      <footer className="attribution">Jobs by Adzuna</footer>
    </main>
  );
}
