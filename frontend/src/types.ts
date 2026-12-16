export type Confidence = "High" | "Medium" | "Low";
export type Outlook = "Favourable" | "Competitive" | "Hard to fill";
export type RunStatus = "needs_input" | "done" | "error";

export interface EmployerCount {
  name: string;
  count: number;
}

export interface Demand {
  relevant_postings: number;
  total_available: number;
  posted_last_7_days: number;
  posted_last_30_days: number;
  unique_employers: number;
  top_employers: EmployerCount[];
  confidence: Confidence;
}

export interface SalaryBand {
  low: number;
  high: number;
  currency: string;
  basis: string;
}

export interface Compensation {
  status: "ok" | "insufficient_data";
  currency: string;
  median: number | null;
  p25: number | null;
  p75: number | null;
  sample_size: number;
  disclosure_rate: number;
  band: SalaryBand | null;
  confidence: Confidence;
  note: string;
}

export interface SkillItem {
  name: string;
  count: number;
  share: number;
}

export interface Skills {
  total_postings_analysed: number;
  top_skills: SkillItem[];
  confidence: Confidence;
}

export interface Insight {
  finding: string;
  confidence: Confidence;
  evidence_count: number;
  posting_ids: string[];
}

export interface Recommendation {
  job_title: string;
  salary_band: SalaryBand | null;
  top_skills: string[];
}

export interface HiringOutlook {
  value: Outlook;
  reason: string;
  rule: string;
}

export interface QAPair {
  question: string;
  answer: string;
}

export interface RunNotes {
  questions_and_answers: QAPair[];
  postings_analysed: number;
  retries: number;
  assumptions: string[];
  errors: string[];
  limitations: string[];
  model: string;
  generated_at: string;
}

export interface Brief {
  role: string;
  location: string;
  summary: string;
  demand: Demand;
  compensation: Compensation;
  skills: Skills;
  insights: Insight[];
  recommendation: Recommendation;
  hiring_outlook: HiringOutlook;
  run_notes: RunNotes;
}

export interface RunRequest {
  role: string;
  location: string;
  seniority: string;
  work_mode: string;
  currency: string;
  details: string;
  country_code: string;
}

export interface RunResponse {
  thread_id: string;
  status: RunStatus;
  questions?: string[];
  brief?: Brief;
  markdown?: string;
  error?: string;
}
