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

from src.doed_scraper import scrape_doed_projects
from src.agents.auditor import AuditorAgent
from src.agents.skeptic import SkepticAgent
from src.agents.gp import GPAgent
from src.llm_client import GroqLLMClient


# Define the state schema for the workflow
class WorkflowState(TypedDict):
    """State passed through the LangGraph workflow."""
    project: dict  # Current project being evaluated
    project_id: str  # Project ID
    auditor_findings: Optional[dict]
    skeptic_findings: Optional[dict]
    investment_memo: Optional[dict]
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
        
        # Fetch projects from DoED scraper
        projects = scrape_doed_projects()
        
        if not projects:
            state["error"] = "No projects found from DoED"
            return state
        
        # For this demo, process the first project
        # In production, could trigger separate workflows for each
        project = projects[0]
        
        print(f"\n✅ Scout found new license:")
        print(f"   Project: {project['project_name']}")
        print(f"   Location: {project['location']}")
        print(f"   Promoter: {project['promoter']}")
        print(f"   License: {project['license_type']}")
        print(f"   Capacity: {project['capacity_mw']} MW")
        
        state["project"] = project
        state["project_id"] = project.get("project_id")
        
        return state
    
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
        initial_state: WorkflowState = {
            "project": project or {},
            "project_id": project.get("project_id", "") if project else "",
            "auditor_findings": None,
            "skeptic_findings": None,
            "investment_memo": None,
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
        
        # Export Investment Memo
        if state.get("investment_memo"):
            memo_path = self.gp.export_memo(
                state["investment_memo"],
                f"{output_dir}/investment_memo_{datetime.now().strftime('%Y%m%d_%H%M%S')}.md"
            )
            results["memo"] = memo_path
        
        # Export full state as JSON
        json_path = f"{output_dir}/workflow_state_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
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
