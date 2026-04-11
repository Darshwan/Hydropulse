# HydroPulse Architecture Diagrams

## 1. Agent Swarm Workflow

```
┌─────────────────────────────────────────────────────────────────────┐
│                    HYDROPULSE ORCHESTRATOR                          │
│                        (LangGraph)                                   │
└─────────────────────────────────────────────────────────────────────┘

                         WORKFLOW EXECUTION

    ┌──────────────────────────────────────────────────────────┐
    │                    START                                  │
    └────────────────────┬─────────────────────────────────────┘
                         │
                         ▼
    ┌──────────────────────────────────────────────────────────┐
    │  🔍 SCOUT AGENT                                          │
    │  - Check DoED for new hydropower licenses                │
    │  - Extract project metadata                              │
    │  - Filter new discoveries                                │
    │                                                           │
    │  INPUT:  (None - autonomous discovery)                   │
    │  OUTPUT: Project with license info                       │
    │  TIME:   ~100ms                                          │
    └────────────────────┬─────────────────────────────────────┘
                         │
                         ▼
    ┌──────────────────────────────────────────────────────────┐
    │  💰 AUDITOR AGENT                                        │
    │  - Research promoter company                             │
    │  - Analyze financials (revenue, debt, margins)           │
    │  - Review project track record                           │
    │  - Assess CAPEX feasibility                              │
    │                                                           │
    │  INPUT:  Project + Promoter name                         │
    │  OUTPUT: financial_score, track_record_score             │
    │           recommendation, risks_identified               │
    │  TIME:   3-5 seconds (LLM inference)                     │
    └────────────────────┬─────────────────────────────────────┘
                         │
                         ▼
    ┌──────────────────────────────────────────────────────────┐
    │  ⚠️  SKEPTIC AGENT                                       │
    │  - Assess geological risks (earthquakes, water)          │
    │  - Check political stability & corruption                │
    │  - Identify supply chain vulnerabilities                 │
    │  - Review historical delays in region                    │
    │                                                           │
    │  INPUT:  Project + Auditor findings                      │
    │  OUTPUT: risk_score, risk_categories                     │
    │           red_flags, confidence level                    │
    │  TIME:   3-5 seconds (LLM inference)                     │
    └────────────────────┬─────────────────────────────────────┘
                         │
                         ▼
    ┌──────────────────────────────────────────────────────────┐
    │  📋 GP AGENT (Synthesis)                                 │
    │  - Integrate Auditor + Skeptic findings                  │
    │  - Calculate viability score (weighted)                  │
    │  - Generate Investment Memo (Markdown)                   │
    │  - Provide final recommendation                          │
    │                                                           │
    │  INPUT:  All prior agent findings                        │
    │  OUTPUT: Investment memo + metadata                      │
    │  TIME:   3-5 seconds (LLM inference)                     │
    └────────────────────┬─────────────────────────────────────┘
                         │
                         ▼
    ┌──────────────────────────────────────────────────────────┐
    │  💾 EXPORT RESULTS                                       │
    │  - Markdown memo (investment_memo_*.md)                  │
    │  - JSON state (workflow_state_*.json)                    │
    └────────────────────┬─────────────────────────────────────┘
                         │
                         ▼
    ┌──────────────────────────────────────────────────────────┐
    │                    END                                    │
    └──────────────────────────────────────────────────────────┘

TOTAL TIME: ~15 seconds per project
```

## 2. State Flow Through Agents

```
┌────────────────────────────────────────────────────────────┐
│                    INITIAL STATE                           │
├────────────────────────────────────────────────────────────┤
│ {                                                          │
│   "project": {...},               ← Scout adds project    │
│   "auditor_findings": None,                               │
│   "skeptic_findings": None,                               │
│   "investment_memo": None,                                │
│   "error": None                                           │
│ }                                                          │
└────────────────────────────────────────────────────────────┘
                         │
        SCOUT AGENT ────▶│
                         ▼
┌────────────────────────────────────────────────────────────┐
│              AFTER SCOUT                                  │
├────────────────────────────────────────────────────────────┤
│ {                                                          │
│   "project": {                                            │
│     "project_id": "PRJ-2026-00123",                       │
│     "project_name": "Upper Volta...",                     │
│     "promoter": "Volta Energy Ltd.",                      │
│     "capacity_mw": 120,                                   │
│     ...                                                   │
│   },                                                       │
│   "auditor_findings": None,                               │
│   "skeptic_findings": None,                               │
│   "investment_memo": None,                                │
│   "error": None                                           │
│ }                                                          │
└────────────────────────────────────────────────────────────┘
                         │
       AUDITOR AGENT ───▶│
                         ▼
┌────────────────────────────────────────────────────────────┐
│             AFTER AUDITOR                                 │
├────────────────────────────────────────────────────────────┤
│ {                                                          │
│   "project": {...},                                       │
│   "auditor_findings": {                                   │
│     "financial_score": 0.85,                              │
│     "track_record_score": 0.75,                           │
│     "capex_feasibility": "high",                          │
│     "recommendation": "CONDITIONAL_GO",                   │
│     "risks_identified": [                                 │
│       "past_cost_overruns",                               │
│       "regulatory_violations"                             │
│     ]                                                      │
│   },                                                       │
│   "skeptic_findings": None,                               │
│   "investment_memo": None,                                │
│   "error": None                                           │
│ }                                                          │
└────────────────────────────────────────────────────────────┘
                         │
       SKEPTIC AGENT ───▶│
                         ▼
┌────────────────────────────────────────────────────────────┐
│             AFTER SKEPTIC                                 │
├────────────────────────────────────────────────────────────┤
│ {                                                          │
│   "project": {...},                                       │
│   "auditor_findings": {...},                              │
│   "skeptic_findings": {                                   │
│     "overall_risk_score": 0.72,                           │
│     "risk_categories": {                                  │
│       "geological": {"score": 0.65, ...},                 │
│       "political": {"score": 0.8, ...},                   │
│       "supply_chain": {"score": 0.5, ...}                 │
│     },                                                     │
│     "red_flags": [                                        │
│       "Seismic zone 3",                                   │
│       "Government instability - elections Q4"             │
│     ],                                                     │
│     "recommendation": "HIGH_RISK"                         │
│   },                                                       │
│   "investment_memo": None,                                │
│   "error": None                                           │
│ }                                                          │
└────────────────────────────────────────────────────────────┘
                         │
         GP AGENT ──────▶│
                         ▼
┌────────────────────────────────────────────────────────────┐
│             FINAL STATE (AFTER GP)                        │
├────────────────────────────────────────────────────────────┤
│ {                                                          │
│   "project": {...},                                       │
│   "auditor_findings": {...},                              │
│   "skeptic_findings": {...},                              │
│   "investment_memo": {                                    │
│     "memo_id": "MEMO-20260411-143000",                    │
│     "recommendation": "CONDITIONAL_GO",                   │
│     "viability_score": 72.0,                              │
│     "memo_content": "# Investment Memo\n\n..."           │
│   },                                                       │
│   "error": None                                           │
│ }                                                          │
└────────────────────────────────────────────────────────────┘
```

## 3. Data Flow Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                   EXTERNAL SOURCES                         │
├─────────────────────────────────────────────────────────────┤
│  DoED Database │ WIPO Patents │ LinkedIn │ World Bank      │
│  (Licenses)    │ (IP Trends)  │ (Talent) │ (Risk Data)     │
└────────┬────────────────┬──────────────┬────────────────────┘
         │                │              │
         └────────────────┼──────────────┘
                          │
         ┌────────────────▼───────────────┐
         │   SCOUT AGENT                  │
         │   (DoED Scraper)               │
         │                                │
         │   Input: None                  │
         │   Output: [Project, ...]       │
         └────────────────┬───────────────┘
                          │
         ┌────────────────▼──────────────────┐
         │   PROJECT DATA                    │
         │                                   │
         ├───────────────────────────────────┤
         │ {                                 │
         │   "project_id": "PRJ-...",        │
         │   "project_name": "...",          │
         │   "promoter": "Company",          │
         │   "location": "Country",          │
         │   "capacity_mw": 120,             │
         │   "estimated_capex_millions": 350│
         │ }                                 │
         └────────┬──────────────────────────┘
                  │
      ┌───────────┴────────────┐
      │                        │
      ▼                        ▼
┌─────────────────────┐  ┌──────────────────┐
│ AUDITOR              │  │ COMPANY RESEARCH │
│ + {Company Research} │  │ Tool             │
│                      │  │                  │
│ Search company       │  │ Financial data   │
│ Get financials  ────▶│◀─┤ Project history  │
│ Assess viability     │  │ Regulatory check │
│                      │  └──────────────────┘
└─────────┬────────────┘
          │
          ▼
   ┌──────────────────┐
   │ auditor_findings │
   │ {                │
   │  financial: 0.85 │
   │  track_rec: 0.75 │
   │  recommend: "..." │
   │  risks: [...]    │
   │ }                │
   └──────┬───────────┘
          │
          ▼
┌──────────────────────────────────────────┐
│ SKEPTIC AGENT                            │
│ (Red-teaming & Risk Assessment)          │
│                                          │
│ ✓ Geological risks (earthquakes)        │
│ ✓ Political stability                    │
│ ✓ Supply chain vulnerabilities           │
│ ✓ Historical project delays              │
│                                          │
│ Input: auditor_findings                 │
│ Output: skeptic_findings                │
└──────────┬───────────────────────────────┘
           │
           ▼
   ┌──────────────────┐
   │ skeptic_findings │
   │ {                │
   │  risk_score: 0.72│
   │  categories: {...}│
   │  red_flags: [...]│
   │ }                │
   └──────┬───────────┘
          │
          ▼
┌──────────────────────────────────────────┐
│ GP AGENT (Synthesis)                     │
│                                          │
│ • Aggregate auditor + skeptic findings  │
│ • Calculate viability score (weighted)   │
│ • Generate Markdown memo                 │
│ • Provide recommendation                 │
│                                          │
│ Input: All prior findings                │
│ Output: Investment Memo                 │
└──────────┬───────────────────────────────┘
           │
           ▼
   ┌──────────────────────────┐
   │   INVESTMENT MEMO        │
   ├──────────────────────────┤
   │ # Investment Memo        │
   │ Memo ID: MEMO-...        │
   │ Recommendation: COND_GO  │
   │ Viability: 72/100        │
   │                          │
   │ ## Executive Summary     │
   │ ...                      │
   │ ## Risk Assessment       │
   │ ...                      │
   └──────────────────────────┘
```

## 4. LangGraph Node Structure

```
     ┌─────────────────────────────┐
     │      START                  │
     └─────────────┬───────────────┘
                   │
                   ▼
     ┌──────────────────────────────────┐
     │  "scout"                         │
     │  Node: _node_scout()             │
     │  Function: scrape_doed_projects()│
     └─────────────┬────────────────────┘
                   │
                   ├─▶[Edge: "scout" → "auditor"]
                   │
                   ▼
     ┌──────────────────────────────────┐
     │  "auditor"                       │
     │  Node: _node_auditor()           │
     │  Function: AuditorAgent.run()    │
     └─────────────┬────────────────────┘
                   │
                   ├─▶[Edge: "auditor" → "skeptic"]
                   │
                   ▼
     ┌──────────────────────────────────┐
     │  "skeptic"                       │
     │  Node: _node_skeptic()           │
     │  Function: SkepticAgent.run()    │
     └─────────────┬────────────────────┘
                   │
                   ├─▶[Edge: "skeptic" → "gp"]
                   │
                   ▼
     ┌──────────────────────────────────┐
     │  "gp"                            │
     │  Node: _node_gp()                │
     │  Function: GPAgent.run()         │
     └─────────────┬────────────────────┘
                   │
                   ├─▶[Edge: "gp" → END]
                   │
                   ▼
     ┌─────────────────────────────┐
     │      END                    │
     │  Return final state         │
     └─────────────────────────────┘
```

## 5. File Dependencies

```
main.py
  │
  └─▶ src/orchestrator.py
       ├─▶ src/doed_scraper.py
       ├─▶ src/agents/auditor.py
       │   └─▶ src/company_research.py
       │       └─▶ src/llm_client.py
       ├─▶ src/agents/skeptic.py
       │   └─▶ src/llm_client.py
       └─▶ src/agents/gp.py
           └─▶ src/llm_client.py

demo.py
  │
  ├─▶ src/orchestrator.py [same as above]
  ├─▶ src/doed_scraper.py
  └─▶ src/agents/*

test_setup.py
  │
  ├─▶ groq (external)
  ├─▶ langgraph (external)
  ├─▶ src/* (all modules)
  └─▶ config.py

config.py
  │
  └─▶ .env (configuration file)
```

## 6. Agent Specialization Matrix

```
┌──────────────┬──────────────┬──────────────┬──────────────┐
│    SCOUT     │    AUDITOR   │   SKEPTIC    │      GP      │
├──────────────┼──────────────┼──────────────┼──────────────┤
│ ROLE:        │ ROLE:        │ ROLE:        │ ROLE:        │
│ Discover     │ Validate     │ Red-team     │ Synthesize   │
│ Projects     │ Financials   │ Risks        │ Recommend    │
├──────────────┼──────────────┼──────────────┼──────────────┤
│ INPUT:       │ INPUT:       │ INPUT:       │ INPUT:       │
│ None (auto)  │ Project      │ Project +    │ All prior    │
│              │ + Promoter   │ Auditor      │ findings     │
├──────────────┼──────────────┼──────────────┼──────────────┤
│ SOURCES:     │ SOURCES:     │ SOURCES:     │ SOURCES:     │
│ DoED DB      │ Company info │ Geological   │ LLM reasoning│
│ WIPO         │ Financials   │ Political    │ Integration  │
│ LinkedIn     │ Track record │ Supply chain │ Weighting    │
├──────────────┼──────────────┼──────────────┼──────────────┤
│ OUTPUT:      │ OUTPUT:      │ OUTPUT:      │ OUTPUT:      │
│ Projects[]   │ financial  0-1│ risk_score 0-1│ Memo {:}    │
│ with license │ track_rec 0-1 │ categories {} │ viability   │
│ info         │ capex feasib  │ red_flags [] │ recommend   │
│              │ recommen.     │ confidence   │ next_steps  │
├──────────────┼──────────────┼──────────────┼──────────────┤
│ LLM USAGE:   │ LLM USAGE:   │ LLM USAGE:   │ LLM USAGE:   │
│ None         │ JSON format  │ JSON format  │ Markdown    │
│              │ Thinking: 70b│ Thinking: 70b│ writing: 70b│
└──────────────┴──────────────┴──────────────┴──────────────┘
```

## 7. Scoring Methodology

```
AUDITOR SCORE (Financial)
┌─────────────────────────────────────┐
│ financial_score = f(                │
│   revenue_size,                     │
│   operating_margin,                 │
│   debt_to_equity_ratio,             │
│   payment_defaults_history,         │
│   credit_rating                     │
│ )                                   │
│ Output: 0.0 - 1.0                  │
└─────────────────────────────────────┘

AUDITOR SCORE (Track Record)
┌─────────────────────────────────────┐
│ track_record_score = f(             │
│   completed_projects,               │
│   on_time_percentage,               │
│   on_budget_percentage,             │
│   project_success_rate              │
│ )                                   │
│ Output: 0.0 - 1.0                  │
└─────────────────────────────────────┘

SKEPTIC SCORE (Risk)
┌─────────────────────────────────────┐
│ risk_score = f(                     │
│   geological_risk,                  │
│   political_risk,                   │
│   supply_chain_risk,                │
│   historical_delays,                │
│   force_majeure_risk                │
│ )                                   │
│ Output: 0.0 - 1.0 (higher = riskier)│
└─────────────────────────────────────┘

GP FINAL SCORE (Viability 0-100)
┌─────────────────────────────────────┐
│ viability_score = 100 * (           │
│   0.40 * financial_score +          │
│   0.30 * track_record_score +       │
│   0.30 * (1 - risk_score)           │
│ )                                   │
│                                     │
│ Example:                            │
│   financial: 0.85                   │
│   track_rec: 0.75                   │
│   risk: 0.72                        │
│                                     │
│   = 100 * (0.40*0.85 + 0.30*0.75 + │
│            0.30*(1-0.72))           │
│   = 100 * (0.34 + 0.225 + 0.084)    │
│   = 71.9 ≈ 72/100                   │
└─────────────────────────────────────┘
```

---

**Diagrams v0.1** | HydroPulse Architecture | 2026-04-11
