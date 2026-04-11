# HydroPulse - Developer Quick Reference

## 🚀 One-Liner Startup

```bash
# Clone → Setup → Run
git clone <repo> && cd hydropulse && uv sync --all-extras && uv run playwright install chromium && cp .env.example .env && echo "GROQ_API_KEY=your_key_here" >> .env && uv run python test_setup.py && uv run python main.py
```

## 📋 Essential Commands

```bash
# Validate setup
uv run python test_setup.py

# Run orchestrator
uv run python main.py

# Run demos
uv run python demo.py --mode basic      # Basic demo
uv run python demo.py --mode custom     # Custom project
uv run python demo.py --mode batch      # Multiple projects

# Direct orchestrator
uv run python -m src.orchestrator

# Test individual agent
python -m src.agents.auditor
python -m src.agents.skeptic
python -m src.agents.gp
```

## 🔑 Environment Setup

```bash
# Create .env from template
cp .env.example .env

# Edit and add GROQ_API_KEY
# Get key from: https://console.groq.com
```

## 📊 Output Files

After running orchestrator:
```
output/
├── investment_memo_20260411_143000.md
├── workflow_state_20260411_143000.json
└── ... (multiple runs)
```

## 🔌 Import Statements

```python
# Orchestrator
from src.orchestrator import HydroPulseOrchestrator

# Agents
from src.agents.auditor import AuditorAgent
from src.agents.skeptic import SkepticAgent
from src.agents.gp import GPAgent

# Tools
from src.doed_scraper import scrape_doed_projects
from src.company_research import CompanyResearchTool

# LLM
from src.llm_client import GroqLLMClient

# Config
from config import Config
```

## 🎯 Quick Code Snippets

### Initialize Orchestrator
```python
from src.orchestrator import HydroPulseOrchestrator
orchestrator = HydroPulseOrchestrator()
```

### Process Project
```python
final_state = orchestrator.process_project()
# or with custom project:
final_state = orchestrator.process_project(your_project_dict)
```

### Access Results
```python
memo = final_state["investment_memo"]
print(memo["recommendation"])    # "GO", "CONDITIONAL_GO", "NO_GO"
print(memo["viability_score"])   # 0-100
print(memo["memo_content"])      # Full Markdown
```

### Run Single Agent
```python
from src.agents.auditor import AuditorAgent

auditor = AuditorAgent()
state = {"project": your_project}
state = auditor.run(state)
print(state["auditor_findings"])
```

### Call LLM Directly
```python
from src.llm_client import GroqLLMClient

client = GroqLLMClient()
response = client.invoke(
    system_prompt="You are an expert...",
    user_message="Analyze this project...",
)
```

### Research Company
```python
from src.company_research import CompanyResearchTool

tool = CompanyResearchTool()
data = tool.search_company("Company Name", country="XX")
```

### Get DoED Projects
```python
from src.doed_scraper import scrape_doed_projects

projects = scrape_doed_projects()
for project in projects:
    print(f"{project['project_name']} - {project['country']}")
```

## 📁 File Structure

```
hydropulse/
├── src/orchestrator.py          # Main entry
├── src/agents/
│   ├── auditor.py               # Auditor Agent
│   ├── skeptic.py               # Skeptic Agent
│   ├── gp.py                    # GP Agent
│   └── base_agent.py            # Base class
├── src/llm_client.py            # LLM wrapper
├── src/doed_scraper.py          # Project discovery
├── src/company_research.py      # Company tool
├── main.py                      # Entry point
├── demo.py                      # Demos
├── test_setup.py                # Validation
├── config.py                    # Configuration
├── .env.example                 # Env template
├── README.md                    # Full docs
└── IMPLEMENTATION.md            # This guide
```

## 🧪 Debugging

### Enable Debug Logging
```python
import logging
logging.basicConfig(level=logging.DEBUG)
```

### Print State at Each Agent
```python
from src.orchestrator import HydroPulseOrchestrator

orchestrator = HydroPulseOrchestrator()
state = orchestrator.process_project()

print("Auditor Findings:", state["auditor_findings"])
print("Skeptic Findings:", state["skeptic_findings"])
print("Memo:", state["investment_memo"])
```

### Check LLM Response
```python
from src.llm_client import GroqLLMClient

client = GroqLLMClient()
response = client.invoke(
    system_prompt="...",
    user_message="...",
    max_tokens=500,  # Reduce for testing
)
print(repr(response))  # See raw response
```

## 🎛️ Configuration Options

```python
from config import Config

# LLM Settings
Config.LLM_MODEL              # "llama-3.3-70b-versatile" (default)
Config.LLM_TEMPERATURE        # 0.7 (default)
Config.LLM_MAX_TOKENS         # 2000 (default)

# Paths
Config.OUTPUT_DIR             # "./output" (default)

# Logging
Config.LOG_LEVEL              # "INFO" (default)

# Optional APIs
Config.TAVILY_API_KEY         # For advanced search
Config.SERPER_API_KEY         # Alternative search
```

## 🔍 Common Issues & Fixes

| Issue | Fix |
|-------|-----|
| `GROQ_API_KEY not set` | Add to .env: `GROQ_API_KEY=...` |
| `ModuleNotFoundError` | Run: `uv sync --all-extras` |
| `Connection timeout` | Check Groq status: https://status.groq.com |
| `JSON parsing error` | Reduce `max_tokens` or check LLM response format |
| `Slow responses` | Use `llama-3.1-8b-instant` model |

## 📊 State Dictionary Format

```python
{
    "project": {
        "project_id": "PRJ-2026-00123",
        "project_name": "Project Name",
        "location": "Location",
        "country": "XX",
        "capacity_mw": 100,
        "estimated_capex_millions": 250,
        "promoter": "Company",
        # ... more fields
    },
    "auditor_findings": {
        "financial_score": 0.85,
        "track_record_score": 0.75,
        "capex_feasibility": "high|medium|low",
        "recommendation": "GO|CONDITIONAL_GO|NO_GO",
        # ...
    },
    "skeptic_findings": {
        "overall_risk_score": 0.72,
        "risk_categories": {...},
        "red_flags": [...],
        "recommendation": "HIGH_RISK|MEDIUM_RISK|LOW_RISK",
        # ...
    },
    "investment_memo": {
        "memo_id": "MEMO-20260411-143000",
        "recommendation": "CONDITIONAL_GO",
        "viability_score": 72.5,
        "memo_content": "# Investment Memo\n...",
    },
    "error": None,  # If error occurs
}
```

## 🚀 Extending the System

### Add New Agent
```python
from src.agents.base_agent import BaseAgent

class MyAgent(BaseAgent):
    def __init__(self):
        super().__init__(name="myagent")
    
    def system_prompt(self) -> str:
        return "You are a custom agent..."
    
    def run(self, state):
        result = self._call_llm("Analyze this...")
        state["my_findings"] = result
        return state

# Add to orchestrator
agent = MyAgent()
final_state = agent.run(initial_state)
```

### Add Custom Tool
```python
class MyTool:
    def analyze(self, data):
        # Your logic
        return result

# Use in agent
tool = MyTool()
result = tool.analyze(state["project"])
```

## ⚡ Performance Tips

- Use `llama-3.1-8b-instant` for faster responses (~500ms)
- Set `max_tokens=1500` instead of default 2000
- Process in batches for multiple projects
- Cache company research results
- Use JSON responses only when needed

## 📈 Workflow Metrics

Expected timing per project:
```
Scout:     100ms  (local data)
Auditor:  3-5s    (LLM inference)
Skeptic:  3-5s    (LLM inference)
GP:       3-5s    (LLM inference)
─────────────────
Total:   10-15s   per project
```

## 💾 Saving Results

```python
# Export to files
orchestrator = HydroPulseOrchestrator()
final_state = orchestrator.process_project()
results = orchestrator.export_results(final_state)

# results = {
#     "memo": "output/investment_memo_*.md",
#     "state": "output/workflow_state_*.json"
# }
```

## 🔐 Security

```python
# Never commit .env file
echo ".env" >> .gitignore

# API key practice
# Good: GROQ_API_KEY=gsk_xxxxx  (in .env)
# Bad:  hardcoded in source code
# Best: Use environment variables
```

## 📚 API Quick Ref

### Orchestrator
```python
HydroPulseOrchestrator()
  .process_project(project=None)
  .export_results(state, output_dir="./")
```

### Agents
```python
AuditorAgent().run(state)
SkepticAgent().run(state)
GPAgent().run(state)
GPAgent().export_memo(memo_data, filename)
```

### Tools
```python
CompanyResearchTool().search_company(name, country)
scrape_doed_projects()
```

### LLM
```python
GroqLLMClient()
  .invoke(system, user, temp, max_tokens)
  .invoke_json(system, user, temp, max_tokens)
```

## 🎓 Learn More

- README.md - Full documentation
- IMPLEMENTATION.md - Detailed guide
- src/orchestrator.py - Source code comments
- .start/specs/architecture.md - System design

---

**Quick Reference v0.1** | Last Updated: 2026-04-11
