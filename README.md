# HydroPulse - Multi-Agent Orchestrator

A LangGraph-powered multi-agent swarm for evaluating hydropower and infrastructure projects. Uses **Groq/Llama3** for fast, free LLM inference.

## 🎯 Workflow Overview

```
Scout (DoED Scraper)
    ↓ [New license found]
Auditor Agent (Company financials & track record)
    ↓ [Findings passed]
Skeptic Agent (Risk assessment: geological, political, supply chain)
    ↓ [All findings aggregated]
GP Agent (Investment Memo synthesis)
    ↓
📋 Final Investment Memo (Markdown)
```

## 📋 Components

### Agents
- **Scout**: Monitors DoED for new hydropower licenses
- **Auditor** (`src/agents/auditor.py`): Validates promoter company financials using company research tools
- **Skeptic** (`src/agents/skeptic.py`): Red-teams project risks (geological, political, supply chain)
- **GP** (`src/agents/gp.py`): Synthesizes findings into professional Investment Memo

### Core Modules
- `src/orchestrator.py` - LangGraph workflow coordinator
- `src/llm_client.py` - Groq/Llama3 client wrapper
- `src/doed_scraper.py` - DoED project data (sample/mock)
- `src/company_research.py` - Company research tools (Tavily/Serper wrapper)
- `src/agents/base_agent.py` - Base agent class with LLM integration

## 🚀 Quick Start

### 1. Prerequisites
- Python 3.10+
- uv (https://docs.astral.sh/uv/)
- Groq API key (free from https://console.groq.com)
- (Optional) Tavily AI or Serper API key for company research

### 2. Setup

```bash
# Clone repo
git clone <repo>
cd hydropulse

# Install uv (if missing)
# Windows PowerShell: powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
# macOS/Linux: curl -LsSf https://astral.sh/uv/install.sh | sh

# Sync dependencies and create .venv
uv sync --all-extras

# Install Playwright browser runtime
uv run playwright install chromium

# Create .env file
cp .env.example .env

# Edit .env and add your Groq API key
# GROQ_API_KEY=your_key_here
```

### 3. Run the Orchestrator

```bash
# Run main orchestrator
uv run python main.py

# Or directly
uv run python -m src.orchestrator
```

### 4. Output

Results are saved to:
- `investment_memo_*.md` - Human-readable Investment Memo
- `workflow_state_*.json` - Full state and findings

## 📊 Example Output

### Investment Memo Structure

```markdown
# Investment Memo

**Memo ID:** MEMO-20260411-143000
**Project:** Upper Volta Hydro Dam Phase 2
**Date:** 2026-04-11T14:30:00
**Viability Score:** 72/100
**Recommendation:** CONDITIONAL_GO

---

## Executive Summary
Moderately attractive opportunity with manageable risks...

## Project Overview
- **Location:** Burkina Faso
- **Capacity:** 120 MW
- **Promoter:** Volta Energy Ltd.
- **Est. CAPEX:** $350M

## Financial Assessment
- Financial Score: 0.85
- Track Record Score: 0.75
- Recommendation: GO

## Risk Assessment
- Overall Risk Score: 0.72 (HIGH)
- Key Risks:
  - Seismic zone 3 (medium)
  - Government instability (high)
  - Turbine sourcing delays (medium)

## Recommendation & Next Steps
1. Secure contingency budget for 15% CAPEX overrun
2. Lock in turbine supply contracts
3. Strengthen political relationships
```

## 🔧 Advanced Usage

### Process Custom Project

```python
from src.orchestrator import HydroPulseOrchestrator

orchestrator = HydroPulseOrchestrator()

# Custom project
project = {
    "project_id": "PRJ-CUSTOM-001",
    "project_name": "Custom Hydro Project",
    "location": "Location",
    "country": "XX",
    "capacity_mw": 100,
    "estimated_capex_millions": 250,
    "promoter": "Company Name",
    "project_stage": "feasibility",
}

final_state = orchestrator.process_project(project)
```

### Run Individual Agents

```python
from src.agents.auditor import AuditorAgent
from src.agents.skeptic import SkepticAgent
from src.agents.gp import GPAgent

# Create agents
auditor = AuditorAgent()
skeptic = SkepticAgent()
gp = GPAgent()

# Create initial state
state = {
    "project": your_project_dict,
    "auditor_findings": None,
    "skeptic_findings": None,
    "investment_memo": None,
}

# Run agents sequentially
state = auditor.run(state)
state = skeptic.run(state)
state = gp.run(state)

# Access results
print(state["investment_memo"]["memo_content"])
```

## 📝 API Structure

### State Dictionary

```python
{
    "project": {                    # Current project being evaluated
        "project_id": "PRJ-2026-00123",
        "project_name": "Upper Volta Hydro",
        "location": "Burkina Faso",
        "country": "BF",
        "capacity_mw": 120,
        "promoter": "Volta Energy Ltd.",
        "estimated_capex_millions": 350,
        # ... more fields
    },
    "auditor_findings": {           # From AuditorAgent
        "financial_score": 0.85,
        "track_record_score": 0.75,
        "recommendation": "CONDITIONAL_GO",
        "risks_identified": ["Risk 1", "Risk 2"],
    },
    "skeptic_findings": {           # From SkepticAgent
        "overall_risk_score": 0.72,
        "risk_categories": {...},
        "red_flags": ["Flag 1", "Flag 2"],
        "recommendation": "HIGH_RISK",
    },
    "investment_memo": {            # From GPAgent
        "memo_id": "MEMO-20260411-143000",
        "recommendation": "CONDITIONAL_GO",
        "viability_score": 72.5,
        "memo_content": "# Investment Memo\n...",
    },
    "error": None,                   # If any agent fails
}
```

## 🔌 Extending the System

### Add Custom Tool

```python
from src.agents.base_agent import BaseAgent

class CustomAgent(BaseAgent):
    def system_prompt(self) -> str:
        return "You are a custom agent..."
    
    def run(self, state):
        # Your logic here
        result = self._call_llm(user_message)
        state["custom_findings"] = result
        return state

# Add to orchestrator
orchestrator.custom_agent = CustomAgent()
```

### Modify LLM Model

```python
from src.llm_client import GroqLLMClient

# Use different Llama model
client = GroqLLMClient(model="llama-3.1-8b-instant")
```

## 🧪 Testing

```bash
# Run all tests
uv run pytest tests/

# Run specific test
uv run pytest tests/test_agents.py::test_auditor

# With coverage
uv run pytest --cov=src/ tests/
```

## 📚 Environment Variables

| Variable | Description | Example |
|----------|-------------|---------|
| `GROQ_API_KEY` | Groq API key (required) | `gsk_xxx...` |
| `TAVILY_API_KEY` | Tavily search API key | Optional |
| `SERPER_API_KEY` | Serper search API key | Optional |
| `LLM_MODEL` | Llama model to use | `llama-3.3-70b-versatile` |
| `LLM_TEMPERATURE` | LLM sampling temperature | `0.7` |
| `OUTPUT_DIR` | Output directory | `./output` |

## 🎓 How LangGraph Works

The orchestrator uses **LangGraph** for workflow coordination:

```python
# Workflow graph structure
workflow.add_node("scout", scout_function)     # Node 1
workflow.add_node("auditor", auditor_function) # Node 2
workflow.add_node("skeptic", skeptic_function) # Node 3
workflow.add_node("gp", gp_function)           # Node 4

# Define edges (connections)
workflow.add_edge("scout", "auditor")
workflow.add_edge("auditor", "skeptic")
workflow.add_edge("skeptic", "gp")
workflow.add_edge("gp", END)

# State flows through graph
# Each node can update state and pass to next
```

## 💡 Key Features

✅ **Fast Inference**: Groq API provides sub-second latency  
✅ **Cost Effective**: Llama3 open-source model, free tier available  
✅ **Scalable**: LangGraph handles agent orchestration  
✅ **Professional Output**: Markdown investment memos suitable for LPs  
✅ **Extensible**: Easy to add new agents or tools  
✅ **State Persistence**: Full workflow state saved for audit trail

## 🐛 Troubleshooting

### "GROQ_API_KEY not set"
```bash
# Make sure your .env file has:
GROQ_API_KEY=your_actual_key
```

### Slow responses
- Check Groq API status at https://status.groq.com
- Try smaller model: `llama-3.1-8b-instant`
- Reduce `max_tokens` in `llm_client.py`

### JSON parsing errors
- Ensure LLM response format is valid JSON
- Check agent system prompts include JSON format instructions

## 📞 Support

For issues or questions:
1. Check `.env` configuration
2. Verify Groq API key permissions
3. Review agent logs for specific errors
4. Check `src/orchestrator.py` for workflow logic

## 📄 License

Internal HydroPulse project

## 🎯 Next Steps

1. ✅ Implement initial 4-agent swarm (HERE)
2. ⬜ Add real DoED data API integration
3. ⬜ Integrate Tavily/Serper for company research
4. ⬜ Build Streamlit dashboard
5. ⬜ Add database persistence (SQLite/Supabase)
6. ⬜ Deploy to cloud (AWS/GCP)
7. ⬜ Add advanced features (ESG scoring, ML prediction)

---

**Created:** 2026-04-11  
**Version:** 0.1.0-alpha
