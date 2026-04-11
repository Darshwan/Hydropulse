# HydroPulse - System Design Document (SDD)

## Executive Summary

HydroPulse is a multi-agent intelligence platform designed for Private Equity firms to intelligently scout, evaluate, and invest in hydropower and infrastructure projects globally. The platform leverages a 4-agent swarm architecture powered by LangGraph, LLM inference via Groq/Llama3, and integrates data from DoED, WIPO, LinkedIn, and proprietary sources.

---

## 1. System Architecture Overview

### 1.1 High-Level Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                    HYDROPULSE PLATFORM                          │
├─────────────────────────────────────────────────────────────────┤
│                     Streamlit Dashboard                          │
│  (Portfolio View | Signals Board | Investment Memos | Reports)  │
├─────────────────────────────────────────────────────────────────┤
│                   Orchestration Layer                            │
│          (LangGraph Agentic Swarm Coordinator)                  │
├─────────────┬──────────────┬──────────────┬─────────────────────┤
│             │              │              │                     │
│  SCOUT      │   AUDITOR    │   SKEPTIC    │        GP           │
│  Agent      │   Agent      │   Agent      │   (Synthesis)       │
│             │              │              │                     │
├─────────────┼──────────────┼──────────────┼─────────────────────┤
│  Tasks:     │  Tasks:      │  Tasks:      │  Tasks:             │
│  - Monitor  │  - Financial │  - Geo-      │  - Aggregate       │
│    DoED/    │    Analysis  │    logical   │    findings         │
│    WIPO/    │  - Milestones│    Risk      │  - Generate        │
│    LinkedIn │  - Covenant  │    Assessment │    Investment     │
│  - Extract  │    Tracking  │  - Regulatory│    Memo            │
│    Licenses │  - CAPEX     │    Checks    │  - Score Project   │
│  - Talent   │    Valuation │  - Corruption│    Viability       │
│    Migration│               │    Indices   │  - Recommend      │
│             │               │  - Timeline  │    Next Steps      │
│             │               │    Delays    │                    │
├─────────────┴──────────────┴──────────────┴─────────────────────┤
│              Shared Data Layer (Signal Hub)                     │
│  ┌────────────────────────────────────────────────────────────┐ │
│  │ SQLite (Local) / Supabase (Cloud)                          │ │
│  │ - Projects Table  | Signals Table | Evaluations Table    │ │
│  │ - Sources Table   | Workflow State | User Preferences    │ │
│  └────────────────────────────────────────────────────────────┘ │
├─────────────────────────────────────────────────────────────────┤
│           External Data Source Layer                            │
│  ┌──────────────┬────────────────┬──────────────┬────────────┐  │
│  │    DoED      │      WIPO      │   LinkedIn   │  Internal  │  │
│  │   Data       │   Patent DB    │   Search     │  Databases │  │
│  │   Portal     │                │   API        │            │  │
│  └──────────────┴────────────────┴──────────────┴────────────┘  │
└─────────────────────────────────────────────────────────────────┘
```

### 1.2 Tech Stack

| Component | Technology | Purpose |
|-----------|-----------|---------|
| **Backend Language** | Python 3.10+ | Core agent logic and orchestration |
| **Agentic Framework** | LangGraph | Multi-agent coordination and state management |
| **LLM Inference** | Groq + Llama3 | Fast, cost-effective reasoning engine |
| **Frontend** | Streamlit | Real-time dashboard and user interface |
| **Data Layer** | SQLite/Supabase | Persistent storage for projects, signals, evaluations |
| **API Integration** | Python Requests/AsyncIO | External data source ingestion |
| **Authentication** | JWT (if cloud) | User and API access control |

---

## 2. Agent Swarm Architecture

### 2.1 Scout Agent

**Primary Role:** Real-time monitoring and intelligence gathering from public and proprietary sources.

**Responsibilities:**
- Monitor DoED (U.S. Department of Energy) publicly available hydropower development initiatives
- Track WIPO (World Intellectual Property Organization) patent filings for innovative hydro technologies
- Monitor LinkedIn for talent migration patterns in hydropower sector
- Extract project licenses, permits, and regulatory status
- Identify emerging projects in target geographies
- Flag high-caliber technical talent movements

**Data Sources:**
- DoED Project Database (API/Web Scraping)
- WIPO Patent Search Interface
- LinkedIn (Google Alerts as proxy or API)
- Government permit databases

**Output Signals:**
```
{
  "signal_type": "license_discovered",
  "project_id": "PRJ-2026-00123",
  "project_name": "Upper Volta Hydro Dam Phase 2",
  "location": "Burkina Faso",
  "license_type": "construction_permit",
  "issued_date": "2026-03-15",
  "authority": "Ministry of Water Resources",
  "confidence": 0.94,
  "source": "DoED_Database",
  "timestamp": "2026-04-11T14:32:00Z"
}
```

### 2.2 Auditor Agent

**Primary Role:** Financial and operational validation of projects.

**Responsibilities:**
- Verify financial documentation (feasibility studies, CAPEX breakdown, cost estimates)
- Track construction milestones against timeline
- Validate covenant compliance
- Perform valuation analysis (IRR, NPV, payback period)
- Cross-reference permit validity and regulatory standing
- Generate financial risk scores

**Data Sources:**
- Project financial statements (uploaded/ingested)
- Construction progress reports
- Regulatory compliance databases
- Publicly available project valuations

**Output Signals:**
```
{
  "signal_type": "financial_validation",
  "project_id": "PRJ-2026-00123",
  "capex_verified": true,
  "estimated_irr": 0.18,
  "estimated_npv_million_usd": 145.5,
  "timeline_variance_days": 23,
  "covenant_status": "compliant",
  "confidence": 0.87,
  "flags": ["capex_inflation_observed", "schedule_slip_q2"],
  "auditor_notes": "Project on track but material costs rising; recommend renegotiate supplier contracts.",
  "timestamp": "2026-04-11T14:45:00Z"
}
```

### 2.3 Skeptic Agent

**Primary Role:** Risk identification and red-teaming.

**Responsibilities:**
- Conduct geological risk assessment (earthquake zones, water scarcity, drought patterns)
- Evaluate corruption indices for host countries/regions
- Identify historical project delays in similar geographies
- Assess political stability and regulatory change risks
- Flag supply chain vulnerabilities
- Highlight climate and environmental risks

**Data Sources:**
- USGS Geological Databases
- Transparency International Corruption Index
- World Bank Governance Indicators
- Historical project databases (Hydro industry benchmarks)
- Climate models and historical data
- Risk management databases

**Output Signals:**
```
{
  "signal_type": "risk_assessment",
  "project_id": "PRJ-2026-00123",
  "risks": [
    {
      "category": "geological",
      "severity": "medium",
      "description": "Seismic zone 3 - moderate earthquake risk",
      "mitigation": "Enhanced structural engineering, insurance procurement"
    },
    {
      "category": "political",
      "severity": "high",
      "description": "Government instability; elections anticipated Q4 2026",
      "mitigation": "Diversify stakeholder relationships, secure long-term permits"
    },
    {
      "category": "supply_chain",
      "severity": "medium",
      "description": "Turbine suppliers facing delays; lead time extended to 18 months",
      "mitigation": "Pre-order critical components, identify alternate suppliers"
    }
  ],
  "overall_risk_score": 0.72,
  "confidence": 0.91,
  "skeptic_recommendation": "Proceed with caution; manage risks before funding commitment.",
  "timestamp": "2026-04-11T15:00:00Z"
}
```

### 2.4 GP Agent (Synthesis & Decision Making)

**Primary Role:** Consolidate all signals into an actionable Investment Memo.

**Responsibilities:**
- Aggregate Scout, Auditor, and Skeptic findings
- Synthesize contradictions and validate conclusions
- Generate comprehensive Investment Memo
- Assign viability score (0-100)
- Recommend go/no-go decision with confidence levels
- Suggest risk mitigation strategies
- Provide executive summary for LPs

**Output Signals:**
```
{
  "signal_type": "investment_memo",
  "project_id": "PRJ-2026-00123",
  "project_name": "Upper Volta Hydro Dam Phase 2",
  "executive_summary": "Moderately attractive opportunity with manageable risks. Recommend proceeding pending supply chain stabilization.",
  "opportunity_score": 72,
  "viability_assessment": {
    "financial_health": 0.85,
    "technical_feasibility": 0.88,
    "risk_profile": 0.65,
    "market_conditions": 0.79
  },
  "recommendation": "CONDITIONAL_GO",
  "conditions": [
    "Secure contingency budget for 15% CAPEX overrun",
    "Lock in turbine supply contracts before LP funding",
    "Strengthen political stakeholder relationships"
  ],
  "confidence": 0.89,
  "next_steps": [
    "Schedule site visit Q2 2026",
    "Initiate legal due diligence",
    "Engage construction audit firm"
  ],
  "timestamp": "2026-04-11T15:30:00Z",
  "memo_id": "MEMO-2026-00123"
}
```

---

## 3. Data Schema (Shared Signal Hub)

### 3.1 Core Tables

#### **Projects Table**
```sql
CREATE TABLE projects (
  project_id TEXT PRIMARY KEY,
  project_name TEXT NOT NULL,
  location GEOGRAPHY,
  country TEXT,
  capacity_mw FLOAT,
  project_stage TEXT, -- 'feasibility', 'permitting', 'construction', 'operational'
  capex_estimated_millions FLOAT,
  opex_annual_millions FLOAT,
  expected_irr FLOAT,
  primary_stakeholders JSONB,
  created_date TIMESTAMP,
  last_updated TIMESTAMP,
  source TEXT,
  metadata JSONB
);
```

#### **Signals Table**
```sql
CREATE TABLE signals (
  signal_id TEXT PRIMARY KEY,
  signal_type TEXT NOT NULL, -- 'license_discovered', 'financial_validation', 'risk_assessment', 'investment_memo'
  project_id TEXT NOT NULL REFERENCES projects(project_id),
  agent_id TEXT NOT NULL, -- 'scout', 'auditor', 'skeptic', 'gp'
  source_data JSONB NOT NULL,
  confidence FLOAT,
  severity TEXT, -- 'critical', 'high', 'medium', 'low'
  created_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  processed_date TIMESTAMP,
  FOREIGN KEY (project_id) REFERENCES projects(project_id)
);
```

#### **Evaluations Table**
```sql
CREATE TABLE evaluations (
  evaluation_id TEXT PRIMARY KEY,
  project_id TEXT NOT NULL REFERENCES projects(project_id),
  agent_id TEXT NOT NULL,
  evaluation_type TEXT, -- 'financial', 'geological', 'political', 'technical'
  score FLOAT, -- 0-100
  recommendation TEXT, -- 'GO', 'NO_GO', 'CONDITIONAL_GO'
  details JSONB,
  created_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  FOREIGN KEY (project_id) REFERENCES projects(project_id)
);
```

#### **Sources Table**
```sql
CREATE TABLE sources (
  source_id TEXT PRIMARY KEY,
  source_name TEXT, -- 'DoED', 'WIPO', 'LinkedIn', 'World Bank', etc.
  source_type TEXT, -- 'api', 'database', 'web_scrape', 'manual'
  endpoint_url TEXT,
  last_sync TIMESTAMP,
  sync_status TEXT, -- 'active', 'failed', 'paused'
  metadata JSONB
);
```

#### **Workflow State Table**
```sql
CREATE TABLE workflow_state (
  workflow_id TEXT PRIMARY KEY,
  project_id TEXT NOT NULL REFERENCES projects(project_id),
  current_stage TEXT, -- 'scout_review', 'auditor_review', 'skeptic_review', 'gp_synthesis', 'complete'
  execution_graph JSONB, -- Full LangGraph state for recovery
  created_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  last_executed TIMESTAMP,
  status TEXT, -- 'running', 'completed', 'failed', 'paused'
  error_log TEXT,
  FOREIGN KEY (project_id) REFERENCES projects(project_id)
);
```

#### **User Preferences Table**
```sql
CREATE TABLE user_preferences (
  user_id TEXT PRIMARY KEY,
  portfolio_filters JSONB, -- {'country': ['BF', 'SN'], 'min_capacity_mw': 50}
  notification_settings JSONB,
  risk_tolerance TEXT, -- 'conservative', 'moderate', 'aggressive'
  created_date TIMESTAMP,
  updated_date TIMESTAMP
);
```

### 3.2 Signal Data Structure (JSON)

All signals follow this structure:

```json
{
  "signal_id": "SIG-2026-00567",
  "signal_type": "license_discovered | financial_validation | risk_assessment | investment_memo",
  "project_id": "PRJ-2026-00123",
  "agent_id": "scout | auditor | skeptic | gp",
  "timestamp": "2026-04-11T14:32:00Z",
  "confidence": 0.94,
  "severity": "critical | high | medium | low",
  "source": "DoED_Database | WIPO_Patents | LinkedIn | Internal",
  "payload": {
    "key": "value",
    "nested": {
      "data": "structure"
    }
  },
  "tags": ["urgent", "new_license", "Burkina_Faso"],
  "requires_human_review": false,
  "linked_signals": ["SIG-2026-00550", "SIG-2026-00551"]
}
```

---

## 4. Directory Structure

```
hydropulse/
├── .start/
│   └── specs/
│       └── architecture.md                 # This document
├── src/
│   ├── __init__.py
│   ├── config.py                          # Configuration management
│   ├── database/
│   │   ├── __init__.py
│   │   ├── models.py                      # SQLAlchemy ORM models
│   │   ├── migrations/                    # Alembic migration scripts
│   │   └── connection.py                  # DB connection handler
│   ├── agents/
│   │   ├── __init__.py
│   │   ├── base_agent.py                  # Abstract base class
│   │   ├── scout_agent.py                 # Scout implementation
│   │   ├── auditor_agent.py               # Auditor implementation
│   │   ├── skeptic_agent.py               # Skeptic implementation
│   │   ├── gp_agent.py                    # GP/Synthesis implementation
│   │   └── tools/
│   │       ├── __init__.py
│   │       ├── doed_scraper.py            # DoED data retrieval
│   │       ├── wipo_scraper.py            # WIPO patent search
│   │       ├── linkedin_monitor.py        # LinkedIn talent tracking
│   │       ├── financial_analyzer.py      # Financial calculations
│   │       ├── risk_evaluator.py          # Risk assessment tools
│   │       └── synthesis_tools.py         # GP synthesis utilities
│   ├── orchestration/
│   │   ├── __init__.py
│   │   ├── workflow.py                    # LangGraph workflow definition
│   │   ├── state_manager.py               # State management
│   │   └── coordinator.py                 # Main orchestrator
│   ├── api/
│   │   ├── __init__.py
│   │   ├── routes.py                      # REST API endpoints
│   │   ├── schemas.py                     # Request/response schemas
│   │   └── auth.py                        # Authentication
│   ├── llm/
│   │   ├── __init__.py
│   │   ├── groq_client.py                 # Groq/Llama3 client
│   │   ├── prompts/
│   │   │   ├── scout_system.txt
│   │   │   ├── auditor_system.txt
│   │   │   ├── skeptic_system.txt
│   │   │   └── gp_system.txt
│   │   └── response_parser.py             # JSON response parsing
│   └── utils/
│       ├── __init__.py
│       ├── logger.py                      # Logging configuration
│       ├── validators.py                  # Data validation
│       └── formatters.py                  # Output formatting
├── dashboard/
│   ├── __init__.py
│   ├── app.py                             # Streamlit main app
│   ├── pages/
│   │   ├── portfolio.py                   # Portfolio dashboard
│   │   ├── signals_board.py               # Real-time signals board
│   │   ├── investment_memos.py            # Memo viewer
│   │   └── reports.py                     # Report generation
│   └── components/
│       ├── project_card.py
│       ├── signal_alert.py
│       ├── risk_gauge.py
│       └── memo_renderer.py
├── tests/
│   ├── __init__.py
│   ├── unit/
│   │   ├── test_agents.py
│   │   ├── test_database.py
│   │   └── test_orchestration.py
│   ├── integration/
│   │   ├── test_workflow_e2e.py
│   │   └── test_data_flow.py
│   └── fixtures/
│       ├── sample_projects.json
│       └── sample_signals.json
├── requirements.txt                       # Python dependencies
├── Dockerfile                             # Container configuration
├── docker-compose.yml                     # Local dev environment
├── .env.example                           # Environment variables template
├── README.md                              # Project overview
└── .gitignore


```

---

## 5. Agent Communication & Data Flow

### 5.1 Multi-Agent Workflow (LangGraph)

```
┌──────────────────────────────────────────────────────────────────┐
│                    WORKFLOW EXECUTION                            │
└──────────────────────────────────────────────────────────────────┘

1. INTAKE PHASE
   ├─ Project discovered (Scout sources)
   ├─ Project data validated and ingested
   └─ Workflow state initialized

2. PARALLEL AGENT PHASE
   ├─ Scout Agent (Async)
   │  ├─ Check for new licenses
   │  ├─ Monitor talent migration
   │  └─ [Output: license_discovered signals]
   │
   ├─ Auditor Agent (Async, depends on Scout completion)
   │  ├─ Pull financial documents
   │  ├─ Calculate key metrics (IRR, NPV, CAPEX)
   │  └─ [Output: financial_validation signals]
   │
   └─ Skeptic Agent (Async, parallel to Auditor)
      ├─ Evaluate geological risks
      ├─ Check political stability
      ├─ Assess supply chain
      └─ [Output: risk_assessment signals]

3. SYNTHESIS PHASE
   ├─ GP Agent receives all signals
   ├─ Aggregate and cross-validate
   ├─ Generate Investment Memo
   └─ [Output: investment_memo signal]

4. STORAGE & NOTIFICATION
   ├─ Write signals to database
   ├─ Update workflow state
   └─ Notify dashboard of updates
```

### 5.2 Inter-Agent Communication Protocol

**Message Schema (via LangGraph):**
```python
{
    "from_agent": "scout",
    "to_agents": ["gp"],
    "message_type": "signal_ready",
    "payload": {
        "signal_id": "SIG-2026-00567",
        "project_id": "PRJ-2026-00123",
        "data": {...}
    },
    "timestamp": "2026-04-11T14:32:00Z",
    "requires_response": False
}
```

---

## 6. Technology Integration Details

### 6.1 LangGraph Orchestration

```python
# Pseudo-code: LangGraph workflow structure
from langgraph.graph import StateGraph, END

graph = StateGraph(AgentState)

# Define agent nodes
graph.add_node("scout", scout_agent.run)
graph.add_node("auditor", auditor_agent.run)
graph.add_node("skeptic", skeptic_agent.run)
graph.add_node("gp", gp_agent.run)

# Define edges (execution flow)
graph.add_edge("START", "scout")
graph.add_edge("scout", "auditor")
graph.add_edge("scout", "skeptic")
graph.add_edge("auditor", "gp")
graph.add_edge("skeptic", "gp")
graph.add_edge("gp", END)

# Compile and execute
app = graph.compile()
result = app.invoke({"project_id": "PRJ-2026-00123"})
```

### 6.2 Groq/Llama3 Integration

- **Model:** Llama3 (70B or 8B depending on latency requirements)
- **Inference Endpoint:** Groq API (sub-second latency)
- **Rate Limiting:** Agent-level request batching to respect API quotas
- **Cost Optimization:** Reuse cached prompts for similar project types

### 6.3 Streamlit Dashboard

**Key Pages:**
1. **Portfolio View:** Grid of all projects with key metrics, filtering, sorting
2. **Signals Board:** Real-time updates from all agents, severity indicators
3. **Investment Memos:** Deep-dive view of completed analyses
4. **Reports:** Generate LP-ready summary reports

---

## 7. Data Flow & Processing

### 7.1 Signal Ingestion Pipeline

```
External Sources (DoED, WIPO, LinkedIn)
    ↓
Source Scrapers/APIs
    ↓
Data Validation & Normalization
    ↓
Signal Database (Signals Table)
    ↓
Agent Processing (Route to appropriate agent)
    ↓
Agent Output Signals (database write)
    ↓
Dashboard Real-time Updates (WebSocket/polling)
```

### 7.2 Error Handling & Resilience

- **Retry Logic:** Exponential backoff for external API failures
- **State Persistence:** LangGraph state serialized to database for recovery
- **Dead Letter Queue:** Failed signals stored for manual review
- **Audit Trail:** All signal transformations logged immutably

---

## 8. Deployment & Infrastructure

### 8.1 Local Development

```bash
# Use docker-compose for local setup
docker-compose up

# Services:
# - FastAPI backend (port 8000)
# - Streamlit dashboard (port 8501)
# - SQLite database (local file)
```

### 8.2 Cloud Deployment (Recommended)

- **Backend:** AWS Lambda / GCP Cloud Run (serverless agents)
- **Frontend:** Streamlit Cloud / Vercel
- **Database:** Supabase (PostgreSQL with real-time subscriptions)
- **LLM Inference:** Groq API (managed)
- **Storage:** S3 / GCS for project documents

### 8.3 Scaling Considerations

- **Concurrency:** Run multiple agent instances via LangGraph's async capabilities
- **Caching:** Redis for LLM prompt caching and signal deduplication
- **Monitoring:** CloudWatch / DataDog for agent health and performance metrics
- **Database:** Indexes on project_id, signal_type, created_date for query optimization

---

## 9. Security & Compliance

### 9.1 Data Protection

- **Encryption:** TLS for data in transit, AES-256 for data at rest
- **API Authentication:** JWT tokens with 1-hour expiry
- **Database Access:** Role-based access control (RBAC)
- **Audit Logging:** All user and agent actions logged with timestamps

### 9.2 Regulatory Compliance

- **GDPR:** Anonymization of talent/personal data from LinkedIn
- **Data Retention:** 90-day retention policy for signals (configurable)
- **Access Control:** Multi-factor authentication for admin users
- **Third-party Risk:** Vendor security assessments for external data sources

---

## 10. Testing & Quality Assurance

### 10.1 Unit Testing

- Test each agent's signal generation logic
- Validate LLM prompt effectiveness with test projects
- Verify database schema integrity

### 10.2 Integration Testing

- End-to-end workflow execution (Scout → Auditor → Skeptic → GP)
- Database transactions and state consistency
- External API mocking and error scenarios

### 10.3 Performance Benchmarks

- Average agent execution time: < 10 seconds per project
- Dashboard page load: < 2 seconds
- Data ingestion throughput: > 100 projects/hour

---

## 11. Future Roadmap

### Phase 2 (Q3 2026)
- Advanced financial modeling (DCF simulations)
- Sustainability scoring (ESG metrics)
- Regulatory change monitoring (new hydropower policies)

### Phase 3 (Q4 2026)
- ML model for project success prediction
- Automated due diligence report generation
- Integration with LP reporting platforms (Carta, Eqvista)

### Phase 4 (2027)
- Multi-language support for non-English projects
- Geospatial analysis integration (satellite imagery for dam monitoring)
- Real-time commodity price indexing (turbine steel, concrete costs)

---

## 12. Appendix: Sample API Endpoints

### Scout Agent
```
GET  /api/projects/{project_id}/licenses
POST /api/agents/scout/scan-doed
POST /api/agents/scout/scan-wipo
```

### Auditor Agent
```
GET  /api/projects/{project_id}/financials
POST /api/agents/auditor/validate
```

### Skeptic Agent
```
GET  /api/projects/{project_id}/risks
POST /api/agents/skeptic/assess
```

### GP Agent
```
POST /api/agents/gp/synthesize
GET  /api/memos/{memo_id}
```

---

## Document Metadata

- **Version:** 1.0
- **Author:** HydroPulse Architecture Team
- **Date Created:** 2026-04-11
- **Last Updated:** 2026-04-11
- **Status:** APPROVED
- **Classification:** Internal Use

