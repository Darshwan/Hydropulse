"""
LangGraph Orchestrator for HydroPulse.

Coordinates the 4-agent swarm:
1. Scout (DoED scraper) -> finds new projects with licenses
2. Auditor -> validates promoter financials
3. Skeptic -> identifies project risks
4. GP -> synthesizes Investment Memo

Workflow: Scout (license found) --> Auditor --> Skeptic --> GP
"""

from typing import TypedDict, List, Optional, Any
from datetime import datetime
from langgraph.graph import StateGraph, END
import json
import os
import re
import unicodedata
from pathlib import Path

from src.doed_scraper import IncrementalScraper, SignalStore
from src.agents.auditor import AuditorAgent
from src.agents.skeptic import SkepticAgent
from src.agents.gp import GPAgent
from src.financial.nepse_market import enrich_project_with_nepse
from src.llm_client import GroqLLMClient


# Define the state schema for the workflow
class WorkflowState(TypedDict):
    """State passed through the LangGraph workflow."""
    project: dict  # Current project being evaluated
    project_id: str  # Project ID
    auditor_findings: Optional[dict]
    skeptic_findings: Optional[dict]
    investment_memo: Optional[dict]
    source_signal_id: Optional[str]
    error: Optional[str]


class HydroPulseOrchestrator:
    """Main orchestrator using LangGraph for multi-agent coordination."""
    
    def __init__(self, llm_client: Optional[GroqLLMClient] = None):
        """
        Initialize orchestrator.
        
        Args:
            llm_client: Shared LLM client for all agents
        """
        self.llm_client = llm_client or GroqLLMClient()
        self.doed_portal_url = os.getenv(
            "DOED_PORTAL_URL",
            "https://doed.gov.np/pages/slc",
        )
        self.signal_db_path = os.getenv("HYDROPULSE_SIGNAL_DB", "data/hydropulse.sqlite")
        self.doed_timeout_ms = int(os.getenv("DOED_TIMEOUT_MS", "45000"))
        self.doed_max_retries = int(os.getenv("DOED_MAX_RETRIES", "4"))
        self.doed_headless = os.getenv("DOED_HEADLESS", "true").lower() != "false"

        self.signal_store = SignalStore(self.signal_db_path)
        self.incremental_scraper = IncrementalScraper(
            portal_url=self.doed_portal_url,
            sqlite_path=self.signal_db_path,
            timeout_ms=self.doed_timeout_ms,
            max_retries=self.doed_max_retries,
            headless=self.doed_headless,
        )
        
        # Initialize agents
        self.auditor = AuditorAgent(llm_client=self.llm_client)
        self.skeptic = SkepticAgent(llm_client=self.llm_client)
        self.gp = GPAgent(llm_client=self.llm_client)
        
        # Build the workflow graph
        self.graph = self._build_graph()
    
    def _build_graph(self):
        """Build LangGraph workflow."""
        workflow = StateGraph(WorkflowState)
        
        # Define nodes
        workflow.add_node("scout", self._node_scout)
        workflow.add_node("auditor", self._node_auditor)
        workflow.add_node("skeptic", self._node_skeptic)
        workflow.add_node("gp", self._node_gp)
        
        # Define edges
        workflow.add_edge("scout", "auditor")
        workflow.add_edge("auditor", "skeptic")
        workflow.add_edge("skeptic", "gp")
        workflow.add_edge("gp", END)
        
        # Set entry point
        workflow.set_entry_point("scout")
        
        # Compile the graph
        return workflow.compile()
    
    def _node_scout(self, state: WorkflowState) -> WorkflowState:
        """
        Scout Node: Fetch DoED projects with licenses.
        
        Looks for new licenses. If found, proceeds to auditor.
        """
        print("\n" + "="*70)
        print("🔍 SCOUT PHASE: Checking DoED for new hydropower licenses...")
        print("="*70)
        
        # Single source of truth:
        # 1) run incremental sync to emit only new signals into SQLite
        # 2) read pending signals from SQLite for downstream agent processing
        try:
            import asyncio

            asyncio.run(self.incremental_scraper.scrape_and_emit_signals())
            signals = self.incremental_scraper.store.get_pending_signals(limit=1)
        except Exception as exc:
            state["error"] = f"Scout sync failed: {str(exc)}"
            return state

        if not signals:
            state["error"] = "No pending DoED signals in SQLite store"
            return state

        signal = signals[0]
        project = self._project_from_signal(signal)
        
        print(f"\n✅ Scout found new license:")
        print(f"   Project: {project['project_name']}")
        print(f"   Location: {project['location']}")
        print(f"   Promoter: {project['promoter']}")
        print(f"   License: {project['license_type']}")
        print(f"   Capacity: {project['capacity_mw']} MW")
        
        state["project"] = project
        state["project_id"] = project.get("project_id")
        state["source_signal_id"] = signal.get("signal_id")
        
        return state

    def _project_from_signal(self, signal: dict) -> dict:
        """Normalize signal payload into project schema expected by agents."""

        payload = signal.get("payload", {})
        raw = payload.get("raw", {}) if isinstance(payload, dict) else {}

        promoter = raw.get("promoter") or raw.get("developer") or "Unknown"
        country = raw.get("country") or payload.get("location") or "Unknown"
        capacity_raw = self._pick_first(raw, ["capacity_mw", "capacity", "installed_capacity"])
        capex_raw = self._pick_first(
            raw,
            ["estimated_capex_millions", "capex_millions", "capex", "estimated_capex"],
        )
        project_type = self._infer_project_type(raw, payload)

        project = {
            "project_id": signal.get("project_id", ""),
            "project_name": payload.get("project_name", "Unknown"),
            "location": payload.get("location", "Unknown"),
            "country": country,
            "capacity_mw": self._to_float(capacity_raw, default=0.0),
            "project_stage": raw.get("project_stage", "unknown"),
            "license_type": payload.get("license_type", "unknown"),
            "issued_date": payload.get("issued_date", "unknown"),
            "authority": payload.get("authority", "DoED"),
            "status": raw.get("status", "active"),
            "promoter": promoter,
            "estimated_capex_millions": self._to_float(capex_raw, default=0.0),
            "project_type": project_type,
            "source": signal.get("source", "DoED_Database"),
            "discovered_date": signal.get("timestamp"),
            "license_number": payload.get("license_number"),
            "source_url": payload.get("source_url"),
        }

        return enrich_project_with_nepse(project)

    def _infer_project_type(self, raw: dict[str, Any], payload: dict[str, Any]) -> str:
        """Infer project type for phase-1 financial modeling."""

        combined = " ".join(
            [
                str(self._pick_first(raw, ["project_type", "plant_type", "type", "scheme_type"]) or ""),
                str(payload.get("license_type", "") or ""),
                str(payload.get("project_name", "") or ""),
            ]
        ).lower()

        if "peaking" in combined:
            return "peaking_ror"
        if "pror" in combined:
            return "ror"
        if "ror" in combined or "run of river" in combined or "run-off-river" in combined or "run off river" in combined:
            return "ror"
        if "construction" in str(payload.get("license_type", "") or "").lower():
            return "ror"
        return "unknown"

    def _pick_first(self, values: dict[str, Any], keys: list[str]) -> Any:
        """Return first available non-empty value for key candidates."""

        for key in keys:
            value = values.get(key)
            if value not in (None, ""):
                return value
        return None

    def _to_float(self, value: Any, *, default: float = 0.0) -> float:
        """Coerce numbers from strings like '120MW', '1,250.5', or localized digits."""

        if value is None:
            return default
        if isinstance(value, (int, float)):
            return float(value)

        text = str(value).strip()
        if not text:
            return default

        normalized_chars: list[str] = []
        for ch in text:
            if ch.isdigit():
                try:
                    normalized_chars.append(str(unicodedata.digit(ch)))
                except (TypeError, ValueError):
                    normalized_chars.append(ch)
            else:
                normalized_chars.append(ch)

        normalized = "".join(normalized_chars).replace(",", "")
        match = re.search(r"[-+]?\d*\.?\d+", normalized)
        if not match:
            return default

        try:
            return float(match.group(0))
        except ValueError:
            return default
    
    def _node_auditor(self, state: WorkflowState) -> WorkflowState:
        """Auditor Node: Validate promoter financials and track record."""
        if state.get("error"):
            return state
        
        try:
            state = self.auditor.run(state)
        except Exception as e:
            state["error"] = f"Auditor error: {str(e)}"
            print(f"❌ Auditor failed: {e}")
        
        return state
    
    def _node_skeptic(self, state: WorkflowState) -> WorkflowState:
        """Skeptic Node: Red-team project risks."""
        if state.get("error"):
            return state
        
        try:
            state = self.skeptic.run(state)
        except Exception as e:
            state["error"] = f"Skeptic error: {str(e)}"
            print(f"❌ Skeptic failed: {e}")
        
        return state
    
    def _node_gp(self, state: WorkflowState) -> WorkflowState:
        """GP Node: Synthesize Investment Memo."""
        if state.get("error"):
            return state
        
        try:
            state = self.gp.run(state)
            signal_id = state.get("source_signal_id")
            if signal_id:
                self.signal_store.mark_signal_processed(signal_id)
        except Exception as e:
            state["error"] = f"GP error: {str(e)}"
            print(f"❌ GP failed: {e}")
        
        return state
    
    def process_project(self, project: Optional[dict] = None) -> dict:
        """
        Process a project through the full swarm.
        
        Args:
            project: Project dict (optional, uses Scout if None)
        
        Returns:
            Final state dict with all findings
        """
        # Initialize state
        initial_project = enrich_project_with_nepse(project or {}) if project else {}

        initial_state: WorkflowState = {
            "project": initial_project,
            "project_id": initial_project.get("project_id", "") if initial_project else "",
            "auditor_findings": None,
            "skeptic_findings": None,
            "investment_memo": None,
            "source_signal_id": None,
            "error": None,
        }
        
        # Execute workflow
        final_state = self.graph.invoke(initial_state)
        
        return final_state
    
    def export_results(self, state: dict, output_dir: str = "./") -> dict:
        """
        Export workflow results to files.
        
        Args:
            state: Final workflow state
            output_dir: Directory to save files
        
        Returns:
            Dict with file paths
        """
        results = {}
        output_path = Path(output_dir)
        output_path.mkdir(parents=True, exist_ok=True)
        
        # Export Investment Memo
        if state.get("investment_memo"):
            memo_path = self.gp.export_memo(
                state["investment_memo"],
                str(output_path / f"investment_memo_{datetime.now().strftime('%Y%m%d_%H%M%S')}.md")
            )
            results["memo"] = memo_path
        
        # Export full state as JSON
        json_path = str(output_path / f"workflow_state_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json")
        with open(json_path, "w") as f:
            # Convert to serializable format
            output_state = {
                "project_id": state.get("project_id"),
                "project_name": state.get("project", {}).get("project_name"),
                "auditor_findings": state.get("auditor_findings"),
                "skeptic_findings": state.get("skeptic_findings"),
                "investment_memo": {
                    "memo_id": state.get("investment_memo", {}).get("memo_id"),
                    "recommendation": state.get("investment_memo", {}).get("recommendation"),
                    "viability_score": state.get("investment_memo", {}).get("viability_score"),
                },
                "error": state.get("error"),
            }
            json.dump(output_state, f, indent=2)
        
        results["state"] = json_path
        return results


def main():
    """Main entry point for orchestrator demo."""
    print("\n" + "="*70)
    print("🚀 HYDROPULSE MULTI-AGENT ORCHESTRATOR")
    print("="*70)
    
    # Initialize orchestrator
    orchestrator = HydroPulseOrchestrator()
    
    # Process a project through the swarm
    print("\nStarting agent swarm workflow...\n")
    final_state = orchestrator.process_project()
    
    # Print summary
    print("\n" + "="*70)
    print("📊 WORKFLOW COMPLETE - SUMMARY")
    print("="*70)
    
    if final_state.get("error"):
        print(f"❌ Error: {final_state['error']}")
        return
    
    project = final_state.get("project", {})
    memo = final_state.get("investment_memo", {})
    
    print(f"\n📍 Project: {project.get('project_name')}")
    print(f"   Location: {project.get('location')} ({project.get('country')})")
    print(f"   Capacity: {project.get('capacity_mw')} MW")
    print(f"   Promoter: {project.get('promoter')}")
    
    print(f"\n📈 Analysis Scores:")
    print(f"   Financial: {final_state.get('auditor_findings', {}).get('financial_score', 'N/A')}")
    print(f"   Track Record: {final_state.get('auditor_findings', {}).get('track_record_score', 'N/A')}")
    print(f"   Risk Level: {final_state.get('skeptic_findings', {}).get('recommendation', 'N/A')}")
    print(f"   Overall Viability: {memo.get('viability_score', 'N/A')}/100")
    
    print(f"\n✅ Recommendation: {memo.get('recommendation')}")
    print(f"   Memo ID: {memo.get('memo_id')}")
    
    # Export results
    print("\n💾 Exporting results...")
    results = orchestrator.export_results(final_state)
    print(f"   Investment Memo: {results.get('memo')}")
    print(f"   Full State: {results.get('state')}")
    
    # Display memo snippet
    print("\n" + "="*70)
    print("📋 INVESTMENT MEMO (Preview)")
    print("="*70)
    memo_content = memo.get("memo_content", "")
    lines = memo_content.split("\n")[:20]  # First 20 lines
    print("\n".join(lines))
    if len(memo_content.split("\n")) > 20:
        print("\n... [memo truncated] ...")
    
    print("\n" + "="*70)


if __name__ == "__main__":
    main()
