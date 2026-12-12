# UI Design: Talent Market Scout

For the React app. Build it only after the agent works in the CLI.

## Who and what

A customer success manager enters a role, answers questions if asked, and reads a brief they can give a client. The brief should look like a clear report, not a dashboard or chat app.

## Style

| Token | Value | Use |
|---|---|---|
| `--paper` | `#FFFFFF` | Report surface |
| `--mist` | `#EEF2F6` | Page background |
| `--ink` | `#17212F` | Text |
| `--muted` | `#566374` | Secondary text |
| `--blue` | `#1F4FB2` | Buttons, links, salary bar |
| `--good` / `--warn` / `--hard` | `#1E6B45` / `#8A5A00` / `#A32F2F` | Outlook |

- Fonts: Source Serif 4 for headings, Source Sans 3 for everything else, with `serif` and `sans-serif` fallbacks.
- One centred column, max width 760px, left-aligned text, 8px spacing steps.
- No animations, gradients or icon library.
- The one standout element is the salary range bar.

## Screens

**1. Request**

```
Talent Market Scout
Role        [ Data Analyst                ]
Location    [ Bangalore                   ]
Seniority   [ Any v ]   Work mode [ Any v ]
Currency    [ Local v ]
Details     [                             ]
                          [ Create brief ]
```

**2. Questions** (only when the agent pauses)

```
A few details before searching
1. Which kind of engineer?
   [                                      ]
2. Which city in Texas, or the whole state?
   [                                      ]
                          [ Continue ]
```

**3. Brief**

```
Data Analyst, Bangalore
Competitive: <one-line reason>

<summary>

Demand        relevant postings, recency, top employers
Pay           25th |=====median=====| 75th
              based on N postings with stated pay
Skills        SQL      ######## 72%
              Python   ######   55%
Insights      finding                [High]  N postings
Recommendation  title, salary band, lead skills
Run notes     (collapsed) questions, assumptions, errors
[ Copy Markdown ]   Jobs by Adzuna
```

The values in the wireframes are examples only. The app shows real results.

## States

| State | Show |
|---|---|
| Loading | "Searching and analysing postings. This can take a minute or two." and disable the button |
| No salary data | "Not enough postings state pay to give a range." |
| Few postings | "Only N relevant postings found. Treat this as directional." |
| Error | What failed and a "Try again" button; keep the form values |

## Components

`RequestForm`, `QuestionsForm`, `Brief`, `SalaryBar`, `SkillList`, `InsightList`, `RunNotes`. Use `useState` only.

## Quality checks

- Works on a narrow phone screen.
- Every input has a label and keyboard focus is visible.
- Outlook and confidence are written in words, not shown by colour alone.
