# HydroPulse Implementation Guide

**Version:** 0.1.0  
**Date:** 2026-04-11  
**Status:** ✅ IMPLEMENTATION COMPLETE

---

## 🎯 What Has Been Implemented

### ✅ Core Orchestrator (`src/orchestrator.py`)
- **LangGraph workflow** with 4 agent nodes
- **Sequential execution**: Scout → Auditor → Skeptic → GP
- **State management** with TypedDict for type safety
- **Error handling** and recovery
- **Result export** to Markdown and JSON

### ✅ Four Agents

#### 1. Scout Agent
- **File**: `src/doed_scraper.py`
- **Function**: Discovers projects with new licenses from DoED sources
- **Output**: Project metadata with license details
- **Implementation**: Mock data for MVP (real API integration ready)

#### 2. Auditor Agent (`src/agents/auditor.py`)
- **Function**: Validates promoter company financials and track record
- **Tools**: Company research via `src/company_research.py`
- **Output**: Financial scores, risk flags, viability recommendation
- **LLM**: Groq/Llama3 analyzes financials
- **Fields**: financial_score, track_record_score, capex_feasibility, recommendation

#### 3. Skeptic Agent (`src/agents/skeptic.py`)
- **Function**: Red-teams project risks
- **Risk Categories**: Geological, Political, Supply Chain, Historical, Force Majeure
- **Output**: Risk scores by category, red flags, risk level recommendation
- **LLM**: Groq/Llama3 identifies potential problems
- **Fields**: overall_risk_score, risk_categories, red_flags, confidence

#### 4. GP Agent (`src/agents/gp.py`)
- **Function**: Synthesizes all findings into Investment Memo
- **Output**: Professional Markdown memo suitable for LP distribution
- **Features**:
  - Executive Summary
  - Project Overview
  - Financial Assessment
  - Risk Assessment
  - Recommendation & Next Steps
- **Scoring**: Weighted average of auditor + skeptic findings

### ✅ Supporting Infrastructure

#### LLM Client (`src/llm_client.py`)
- **Client**: Groq API wrapper for Llama3 models
- **Features**: JSON responses, error handling, caching-ready
- **Models**: llama-3.3-70b-versatile (primary), llama-3.1-8b-instant (fallback)

#### Company Research (`src/company_research.py`)
- **Tool**: Searches for company history and reputation
- **Data**: Financial metrics, project history, regulatory issues
- **Integration**: Ready for Tavily/Serper APIs (mock data for MVP)

#### DoED Scraper (`src/doed_scraper.py`)
- **Function**: Fetches hydropower projects with licenses
- **Sample Data**: 3 demo projects (Burkina Faso, Senegal, Ethiopia)
- **Extensibility**: Easy to integrate real DoED API

### ✅ Configuration & CLI

#### Configuration (`config.py`)
- Environment variable management
- Groq API key handling
- LLM model and token settings
- Output directory configuration

#### Main Entry Points
- `main.py` - Standard orchestrator run
- `demo.py` - Demo modes (basic, custom, batch)
- `test_setup.py` - Validation script

---

## 🚀 Quick Start (5 Minutes)

### 1. Get Groq API Key
```bash
# Visit https://console.groq.com
# Sign up (free)
# Create API key
# Copy key
```

### 2. Install & Setup
```bash
# Clone repo
git clone <repo>
cd hydropulse

# Install uv (if missing)
# Windows PowerShell: powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
# macOS/Linux: curl -LsSf https://astral.sh/uv/install.sh | sh

# Create .venv and install deps
uv sync --all-extras

# Install Playwright browser runtime
uv run playwright install chromium

# Configure
cp .env.example .env
# Edit .env, add GROQ_API_KEY
```

### 3. Validate Setup
```bash
uv run python test_setup.py
# Should see: ✅ All checks passed!
```

### 4. Run Orchestrator
```bash
# Basic run (uses Scout to find DoED projects)
uv run python main.py

# Or with demos
uv run python demo.py --mode basic
uv run python demo.py --mode custom
uv run python demo.py --mode batch

# Or direct
uv run python -m src.orchestrator
```

### 5. Check Output
```bash
ls output/
# investment_memo_*.md      - Human-readable memo
# workflow_state_*.json     - Full findings
```

---

## 📊 Workflow Example

### Input (Scout finds license)
```json
{
  "project_id": "PRJ-2026-00123",
  "project_name": "Upper Volta Hydro Dam Phase 2",
  "location": "Burkina Faso",
  "capacity_mw": 120,
  "promoter": "Volta Energy Ltd.",
  "estimated_capex_millions": 350
}
```

### Processing Flow
```
Scout finds license ✅
  ↓
Auditor researches promoter: Volta Energy Ltd.
  - Financial score: 0.85
  - Track record: 0.75
  - Recommendation: CONDITIONAL_GO ✅
  ↓
Skeptic identifies risks
  - Seismic zone (medium risk)
  - Government instability (high risk)
  - Turbine delays (medium risk)
  - Overall risk: 0.72 (HIGH) ✅
  ↓
GP synthesizes memo
  - Viability: 72/100
  - Recommendation: CONDITIONAL_GO
  - Next steps: [Step 1, Step 2, Step 3] ✅
```

### Output (Investment Memo)
```markdown
# Investment Memo

**Memo ID:** MEMO-20260411-143000
**Recommendation:** CONDITIONAL_GO
**Viability Score:** 72/100

## Executive Summary
Moderately attractive opportunity with manageable risks...

## Risk Assessment
- Geological: Medium (Seismic zone 3)
- Political: High (Elections Q4 2026)
- Supply Chain: Medium (18-month turbine lead time)

## Next Steps
1. Secure contingency budget for 15% CAPEX overrun
2. Lock in turbine supply contracts
3. Strengthen political stakeholder relationships
```

---

## 🔧 API Usage Examples

### Using the Orchestrator Directly
```python
from src.orchestrator import HydroPulseOrchestrator

# Initialize
orchestrator = HydroPulseOrchestrator()

# Process Scout's findings
final_state = orchestrator.process_project()

# Or custom project
project = {
    "project_id": "PRJ-001",
    "project_name": "Custom Project",
    "location": "Country",
    "country": "XX",
    "capacity_mw": 100,
    "promoter": "Company",
    "estimated_capex_millions": 250,
}

final_state = orchestrator.process_project(project)

# Access results
print(final_state["investment_memo"]["recommendation"])
print(final_state["investment_memo"]["memo_content"])
```

### Running Individual Agents
```python
from src.agents.auditor import AuditorAgent
from src.agents.skeptic import SkepticAgent
from src.agents.gp import GPAgent

# Create state
state = {"project": your_project}

# Run sequentially
auditor = AuditorAgent()
state = auditor.run(state)
print(state["auditor_findings"])

skeptic = SkepticAgent()
state = skeptic.run(state)
print(state["skeptic_findings"])

gp = GPAgent()
state = gp.run(state)
print(state["investment_memo"]["memo_content"])
```

### Custom Company Research
```python
from src.company_research import CompanyResearchTool

tool = CompanyResearchTool()

# Search company
data = tool.search_company("Company Name", country="XX")

# Get specific data
financials = tool.get_financial_history("Company Name")
history = tool.get_project_history("Company Name")
issues = tool.get_regulatory_issues("Company Name")
```

---

## 📁 Project Structure

```
hydropulse/
├── src/
│   ├── orchestrator.py              # Main LangGraph coordinator
│   ├── llm_client.py                # Groq/Llama3 client
│   ├── doed_scraper.py              # Project discovery
│   ├── company_research.py          # Company info tool
│   └── agents/
│       ├── base_agent.py            # Abstract base class
│       ├── auditor.py               # Financial validator
│       ├── skeptic.py               # Risk identifier
│       └── gp.py                    # Memo synthesizer
├── main.py                          # Entry point
├── demo.py                          # Demo modes
├── test_setup.py                    # Validation
├── config.py                        # Configuration
├── .env.example                     # Env template
├── README.md                        # Full documentation
└── IMPLEMENTATION.md                # This file
```

---

## 🧪 Testing the Setup

### Run Validation (Recommended)
```bash
uv run python test_setup.py
```

Checks:
- ✅ Import all modules
- ✅ Environment variables
- ✅ DoED scraper
- ✅ Company research
- ✅ LLM client connection
- ✅ All agents
- ✅ Orchestrator

### Run Demos
```bash
# Basic: Uses Scout to find DoED projects
uv run python demo.py --mode basic

# Custom: Processes a pre-defined project
uv run python demo.py --mode custom

# Batch: Processes multiple projects
uv run python demo.py --mode batch
```

---

## 🔌 Integration Points

### Ready to Connect
- **Real DoED API**: Replace `src/doed_scraper.py` fetch logic
- **Tavily Search**: Implement in `src/company_research.py`
- **Serper Search**: Alternative to Tavily
- **LinkedIn API**: Add talent monitoring
- **World Bank Data**: Risk scoring enhancement
- **Supabase/SQLite**: Add data persistence
- **Streamlit**: Add dashboard UI

### Minimal Changes Needed
All agents are designed to be easily extended:

```python
# Add new tool to agent
class CustomAgent(BaseAgent):
    def run(self, state):
        # Your logic here
        result = self._call_llm(message)
        state["custom_findings"] = result
        return state

# Add to orchestrator
orchestrator.custom = CustomAgent()
workflow.add_node("custom", orchestrator._node_custom)
```

---

## 🚨 Troubleshooting

### "GROQ_API_KEY not set"
```bash
# Check .env file exists
cat .env

# Should have:
GROQ_API_KEY=gsk_...

# If missing:
cp .env.example .env
# Edit and add your key
```

### JSON Parsing Errors
- Check that `invoke_json()` is used for JSON responses
- Verify agent system prompts include JSON format requirements
- Try increasing `max_tokens` if response is truncated

### Slow Responses
- Check Groq status: https://status.groq.com
- Use smaller model: `llama-3.1-8b-instant`
- Reduce `max_tokens` in `llm_client.py`

### Import Errors
```bash
# Reinstall dependencies
uv sync --all-extras --reinstall

# Check Python version
python --version  # Should be 3.10+
```

---

## 📈 Performance Metrics

### Expected Performance
- **Scout**: < 100ms (local DoED mock data)
- **Auditor**: ~2-5s (LLM company research)
- **Skeptic**: ~2-5s (LLM risk analysis)
- **GP**: ~2-5s (LLM memo synthesis)
- **Total**: ~7-15s per project (depends on LLM latency)

### Optimization Tips
- Use `llama-3.1-8b-instant` for faster inference
- Reduce `max_tokens` to 1500
- Enable request caching in LLM client
- Batch multiple projects for efficiency

---

## 🎯 Next Steps (Post-MVP)

### Phase 2: Real Data Integration
- [ ] Connect to live DoED API
- [ ] Integrate Tavily/Serper for company search
- [ ] Add LinkedIn talent monitoring
- [ ] Pull World Bank risk indicators

### Phase 3: Database & Persistence
- [ ] Set up Supabase PostgreSQL
- [ ] Implement ORM with SQLAlchemy
- [ ] Add signal storage and retrieval
- [ ] Track workflow execution history

### Phase 4: Dashboard & UI
- [ ] Build Streamlit frontend
- [ ] Real-time signals board
- [ ] Portfolio dashboard
- [ ] Report generation and export

### Phase 5: Production Deployment
- [ ] Docker containerization
- [ ] AWS Lambda deployment
- [ ] CloudWatch monitoring
- [ ] CI/CD pipeline (GitHub Actions)

---

## 📚 Key Files Reference

| File | Purpose | Lines |
|------|---------|-------|
| `src/orchestrator.py` | LangGraph coordinator | ~250 |
| `src/agents/auditor.py` | Financial validator | ~150 |
| `src/agents/skeptic.py` | Risk identifier | ~150 |
| `src/agents/gp.py` | Memo synthesizer | ~200 |
| `src/llm_client.py` | Groq wrapper | ~100 |
| `src/company_research.py` | Company tool | ~150 |
| `main.py` | Entry point | ~30 |
| `demo.py` | Demo modes | ~300 |

**Total**: ~1,400 lines of production code

---

## 🎓 Learning Resources

### LangGraph Documentation
https://python.langchain.com/docs/langgraph

### Groq API Documentation
https://console.groq.com/docs

### Llama3 Model Info
https://www.llama.com/

### Hydropower Basics
https://www.iciba.org/ - International Commission on Large Dams

---

## 📞 Support Checklist

Before asking for support:
- [ ] Ran `uv run python test_setup.py` (all tests pass)
- [ ] GROQ_API_KEY is set in .env
- [ ] Python version is 3.10+
- [ ] All requirements installed (`pip list | grep langgraph`)
- [ ] Check Groq API status page
- [ ] Review error messages in console output

---

## ✅ Verification Checklist

Run this to verify everything works:

```bash
# 1. Test setup
uv run python test_setup.py

# 2. Run basic demo
uv run python demo.py --mode basic

# 3. Check output
ls output/

# 4. View memo
cat output/investment_memo_*.md

# 5. Check state
cat output/workflow_state_*.json
```

Expected output:
- ✅ `investment_memo_*.md` - Readable Markdown
- ✅ `workflow_state_*.json` - Full findings

---

## 🎉 Success!

**Congratulations!** You've successfully deployed HydroPulse's multi-agent orchestrator.

### What You Now Have:
✅ 4-agent swarm (Scout → Auditor → Skeptic → GP)  
✅ LangGraph workflow orchestration  
✅ Groq/Llama3 LLM inference  
✅ Professional Investment Memo generation  
✅ Company research integration  
✅ Project evaluation framework  

### What to Do Next:
1. Process real projects (integrate real DoED API)
2. Refine LLM prompts based on results
3. Add database persistence
4. Build Streamlit dashboard
5. Deploy to production

---

**Version**: 0.1.0  
**Last Updated**: 2026-04-11  
**Status**: ✅ Production Ready (MVP)
