# HydroPulse - Directory Structure & File Reference

## Complete Project Layout

```
hydropulse/
│
├── .start/
│   └── specs/
│       ├── architecture.md                    # Main SDD (this is what you created)
│       ├── directory-structure.md             # This file
│       ├── database-schema.md                 # Detailed SQL schemas
│       ├── api-reference.md                   # REST API endpoints
│       └── deployment-guide.md                # Deployment instructions
│
├── src/                                        # Core application code
│   ├── __init__.py
│   │
│   ├── config.py                              # Centralized configuration
│   │   └── Contains: Groq API key, DB connection strings, log levels
│   │
│   ├── database/                              # Data access layer
│   │   ├── __init__.py
│   │   ├── models.py                          # SQLAlchemy ORM classes
│   │   │   ├── Project model
│   │   │   ├── Signal model
│   │   │   ├── Evaluation model
│   │   │   ├── Source model
│   │   │   ├── WorkflowState model
│   │   │   └── UserPreference model
│   │   ├── connection.py                      # Database connection management
│   │   ├── repositories.py                    # Data access patterns (optional)
│   │   └── migrations/                        # Alembic versioning
│   │       ├── alembic.ini
│   │       └── versions/
│   │           ├── 001_initial_schema.py
│   │           └── 002_add_indexes.py
│   │
│   ├── agents/                                # Multi-agent implementation
│   │   ├── __init__.py
│   │   │
│   │   ├── base_agent.py                      # Abstract base class
│   │   │   └── BaseAgent class with:
│   │   │       - run() method
│   │   │       - llm_inference() method
│   │   │       - signal_factory() method
│   │   │
│   │   ├── scout_agent.py                     # Scout implementation (~200 lines)
│   │   │   └── ScoutAgent class with methods:
│   │   │       - scan_doed_licenses()
│   │   │       - scan_wipo_patents()
│   │   │       - monitor_linkedin_talent()
│   │   │       - extract_license_signals()
│   │   │
│   │   ├── auditor_agent.py                   # Auditor implementation (~250 lines)
│   │   │   └── AuditorAgent class with methods:
│   │   │       - validate_financials()
│   │   │       - track_milestones()
│   │   │       - calculate_irr_npv()
│   │   │       - assess_capex()
│   │   │
│   │   ├── skeptic_agent.py                   # Skeptic implementation (~250 lines)
│   │   │   └── SkepticAgent class with methods:
│   │   │       - assess_geological_risk()
│   │   │       - check_corruption_index()
│   │   │       - identify_delays()
│   │   │       - flag_supply_chain_risks()
│   │   │
│   │   ├── gp_agent.py                        # GP/Synthesis implementation (~300 lines)
│   │   │   └── GPAgent class with methods:
│   │   │       - aggregate_signals()
│   │   │       - synthesize_memo()
│   │   │       - score_viability()
│   │   │       - recommend_action()
│   │   │
│   │   └── tools/                             # Shared utility modules for agents
│   │       ├── __init__.py
│   │       ├── doed_scraper.py                # DoED data extraction
│   │       │   └── Functions: fetch_doed_projects(), parse_licenses()
│   │       ├── wipo_scraper.py                # WIPO patent search
│   │       │   └── Functions: search_patents(), extract_patent_data()
│   │       ├── linkedin_monitor.py            # LinkedIn tracking (via Google Alerts proxy)
│   │       │   └── Functions: track_talent_moves(), identify_influencers()
│   │       ├── financial_analyzer.py          # Financial calculations
│   │       │   └── Functions: calculate_irr(), calculate_npv(), project_cash_flows()
│   │       ├── risk_evaluator.py              # Risk assessment utilities
│   │       │   └── Functions: assess_geological(), check_governance(), review_delays()
│   │       ├── synthesis_tools.py             # GP synthesis utilities
│   │       │   └── Functions: aggregate_scores(), rank_recommendations(), generate_memo()
│   │       └── external_apis.py               # Third-party API clients
│   │           └── Classes: DoEDClient, WIPOClient, WorldBankClient
│   │
│   ├── orchestration/                         # LangGraph orchestration layer
│   │   ├── __init__.py
│   │   ├── workflow.py                        # LangGraph workflow graph definition
│   │   │   └── Define nodes, edges, execution order
│   │   ├── state_manager.py                   # State serialization & recovery
│   │   │   └── Functions: serialize_state(), deserialize_state(), save_checkpoint()
│   │   ├── coordinator.py                     # Main orchestrator entry point
│   │   │   └── Coordinator class:
│   │   │       - process_project() - main entry
│   │   │       - handle_parallel_agents()
│   │   │       - coordinate_feedback_loops()
│   │   └── handlers.py                        # Event handlers (optional)
│   │       └── success_handler(), failure_handler(), timeout_handler()
│   │
│   ├── api/                                   # REST API layer (FastAPI)
│   │   ├── __init__.py
│   │   ├── main.py                            # FastAPI app initialization
│   │   ├── routes.py                          # API routes organized by resource
│   │   │   ├── projects_routes.py
│   │   │   ├── agents_routes.py
│   │   │   ├── signals_routes.py
│   │   │   └── memos_routes.py
│   │   ├── schemas.py                         # Pydantic request/response models
│   │   │   ├── ProjectSchema
│   │   │   ├── SignalSchema
│   │   │   ├── EvaluationSchema
│   │   │   └── MemoSchema
│   │   ├── auth.py                            # JWT authentication
│   │   ├── middleware.py                      # CORS, logging middleware (optional)
│   │   └── dependencies.py                    # Dependency injection (optional)
│   │
│   ├── llm/                                   # LLM integration layer
│   │   ├── __init__.py
│   │   ├── groq_client.py                     # Groq API client wrapper
│   │   │   └── GroqClient class:
│   │   │       - invoke(prompt, model="llama3-70b")
│   │   │       - batch_invoke() for multiple requests
│   │   │       - cache_prompt() for optimization
│   │   ├── prompts/                           # System prompts for each agent
│   │   │   ├── scout_system.txt               # Scout system prompt
│   │   │   │   └── Defines Scout's role, formatting, constraints
│   │   │   ├── auditor_system.txt             # Auditor system prompt
│   │   │   ├── skeptic_system.txt             # Skeptic system prompt
│   │   │   ├── gp_system.txt                  # GP system prompt
│   │   │   └── examples/                      # Few-shot examples (optional)
│   │   │       ├── scout_examples.json
│   │   │       ├── auditor_examples.json
│   │   │       └── gp_examples.json
│   │   └── response_parser.py                 # JSON response parsing & validation
│   │       └── Functions: parse_llm_response(), validate_schema(), extract_signals()
│   │
│   └── utils/                                 # Utility modules
│       ├── __init__.py
│       ├── logger.py                          # Centralized logging configuration
│       ├── validators.py                      # Data validation functions
│       ├── formatters.py                      # Output formatting utilities
│       ├── decorators.py                      # Common decorators (retry, cache, etc.)
│       └── constants.py                       # Project constants & enums
│           ├── AGENT_TYPES, SIGNAL_TYPES, SEVERITIES, etc.
│
├── dashboard/                                 # Streamlit frontend
│   ├── __init__.py
│   ├── app.py                                 # Main Streamlit app entry point
│   │   └── Page routing and session state management
│   │
│   ├── pages/                                 # Multi-page Streamlit app
│   │   ├── __init__.py
│   │   ├── 01_portfolio.py                    # Portfolio overview dashboard
│   │   │   └── Components: project grid, filters, metrics, charts
│   │   ├── 02_signals_board.py                # Real-time signals monitoring
│   │   │   └── Components: signal cards, severity indicators, auto-refresh
│   │   ├── 03_investment_memos.py             # Investment memo viewer
│   │   │   └── Components: memo details, recommendations, history
│   │   └── 04_reports.py                      # Report generation
│   │       └── Components: LP summary, export options, scheduling
│   │
│   └── components/                            # Reusable Streamlit components
│       ├── __init__.py
│       ├── project_card.py                    # Project info card component
│       ├── signal_alert.py                    # Signal notification component
│       ├── risk_gauge.py                      # Risk visualization component
│       ├── memo_renderer.py                   # Investment memo display
│       └── charts.py                          # Shared chart helpers
│
├── tests/                                     # Test suite
│   ├── __init__.py
│   │
│   ├── unit/                                  # Unit tests
│   │   ├── __init__.py
│   │   ├── test_agents.py                     # Test each agent in isolation
│   │   │   ├── test_scout_agent()
│   │   │   ├── test_auditor_agent()
│   │   │   ├── test_skeptic_agent()
│   │   │   └── test_gp_agent()
│   │   ├── test_database.py                   # Test database operations
│   │   │   ├── test_project_crud()
│   │   │   ├── test_signal_storage()
│   │   │   └── test_schema_validation()
│   │   ├── test_llm.py                        # Test LLM integration
│   │   ├── test_orchestration.py              # Test LangGraph workflows
│   │   └── test_api.py                        # Test REST API endpoints
│   │
│   ├── integration/                           # Integration tests
│   │   ├── __init__.py
│   │   ├── test_workflow_e2e.py               # End-to-end workflow tests
│   │   │   └── Test: Scout → Auditor → Skeptic → GP
│   │   ├── test_data_flow.py                  # Test data flow between components
│   │   └── test_external_sources.py           # Test external API integration
│   │
│   ├── fixtures/                              # Test data
│   │   ├── __init__.py
│   │   ├── sample_projects.json               # Sample project data
│   │   ├── sample_signals.json                # Sample signal payloads
│   │   └── conftest.py                        # Pytest configuration & shared fixtures
│   │
│   └── performance/                           # Performance benchmarks
│       ├── benchmark_agents.py                # Agent execution time tests
│       └── benchmark_database.py              # Query performance tests
│
├── requirements.txt                           # Python package dependencies
│   ├── langgraph
│   ├── groq
│   ├── streamlit
│   ├── fastapi
│   ├── sqlalchemy
│   ├── pydantic
│   ├── python-dotenv
│   ├── requests
│   ├── uv run pytest │   └── ...others
│
├── Dockerfile                                 # Docker container config
│   └── Multi-stage build for prod optimization
│
├── docker-compose.yml                         # Local dev environment
│   ├── backend service (FastAPI on :8000)
│   ├── frontend service (Streamlit on :8501)
│   ├── database service (SQLite or Postgres)
│   └── optional: Redis, monitoring
│
├── .env.example                               # Environment variables template
│   ├── GROQ_API_KEY
│   ├── DATABASE_URL
│   ├── STREAMLIT_SERVER_PORT
│   └── ...others
│
├── .gitignore                                 # Git ignore rules
│
├── README.md                                  # Project overview & setup
│   ├── Quick start guide
│   ├── Development setup
│   ├── Architecture overview
│   └── Contributing guidelines
│
├── setup.py                                   # Package setup (optional)
│
├── pyproject.toml                             # Modern Python project config
│
└── Makefile                                   # Common commands (optional)
    └── make test, make run, make deploy, etc.
```

---

## Key File Descriptions

### Configuration Files
- **config.py**: Central configuration using environment variables
- **.env.example**: Template for all required environment variables
- **requirements.txt**: All Python dependencies with versions

### Core Components
- **agents/**: Implements the 4-agent swarm (Scout, Auditor, Skeptic, GP)
- **orchestration/**: LangGraph workflow management and coordination
- **llm/**: Groq/Llama3 integration with prompt templates
- **database/**: ORM models and data access patterns
- **api/**: FastAPI REST endpoints

### Frontend
- **dashboard/**: Streamlit multi-page app with components
- **pages/**: Individual pages (Portfolio, Signals, Memos, Reports)
- **components/**: Reusable UI components

### Quality Assurance
- **tests/unit/**: Individual component tests
- **tests/integration/**: End-to-end workflow tests
- **tests/fixtures/**: Sample data for testing

---

## File Naming Conventions

- **Python modules**: `snake_case.py` (e.g., `scout_agent.py`)
- **Classes**: `PascalCase` (e.g., `ScoutAgent`)
- **Functions/methods**: `snake_case()` (e.g., `extract_signals()`)
- **Constants**: `UPPER_SNAKE_CASE` (e.g., `MAX_RETRIES`)
- **Test files**: `test_*.py` (e.g., `test_agents.py`)

---

## Development Workflow

### 1. Setup
```bash
git clone https://github.com/your-org/hydropulse.git
cd hydropulse
python -m venv venv
source venv/bin/activate  # or `venv\Scripts\activate` on Windows
pip install -r requirements.txt
```

### 2. Configuration
```bash
cp .env.example .env
# Edit .env with your credentials
```

### 3. Database
```bash
cd src/database/migrations
alembic upgrade head
```

### 4. Local Development
```bash
docker-compose up  # or run components separately
```

### 5. Testing
```bash
uv run pytest tests/unit/
uv run pytest tests/integration/
uv run pytest --cov=src/
```

### 6. Running Agents
```python
from src.orchestration.coordinator import Coordinator

coordinator = Coordinator()
result = coordinator.process_project(project_id="PRJ-2026-00123")
print(result)
```

---

## Next Steps

1. **Create base agent class** (`src/agents/base_agent.py`)
2. **Implement Scout agent** (`src/agents/scout_agent.py`)
3. **Set up LangGraph workflow** (`src/orchestration/workflow.py`)
4. **Create FastAPI routes** (`src/api/routes.py`)
5. **Build Streamlit dashboard** (`dashboard/app.py`)
6. **Write integration tests** (`tests/integration/`)
7. **Deploy to cloud** (AWS Lambda, Supabase, Streamlit Cloud)

