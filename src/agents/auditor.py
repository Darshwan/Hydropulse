"""
Auditor Agent for HydroPulse.
Validates promoter company history, financials, and construction track record.
"""

import json
import os
from typing import Dict, Any, Optional
from src.agents.base_agent import BaseAgent
from src.company_research import CompanyResearchTool
from src.llm_client import GroqLLMClient


class AuditorAgent(BaseAgent):
    """Agent that validates financial and operational aspects."""
    
    def __init__(self, llm_client: Optional[GroqLLMClient] = None):
        """Initialize Auditor Agent."""
        llm_client = llm_client or GroqLLMClient(model=os.getenv("LLM_MODEL", "llama-3.3-70b-versatile"))
        super().__init__(name="auditor", llm_client=llm_client)
        self.research_tool = CompanyResearchTool()
    
    def system_prompt(self) -> str:
        """Return Auditor system prompt."""
        return """You are an Auditor Agent for HydroPulse, a fintech platform evaluating hydropower projects.

Your role is to:
1. Research the promoter company's financial history and track record
2. Analyze financial viability (IRR, NPV, CAPEX feasibility)
3. Identify any red flags in the company's past performance
4. Provide clear financial risk assessment

You MUST provide output in valid JSON format with these fields:
{
    "promoter": "Company name",
    "financial_score": 0.85,  # 0-1
    "track_record_score": 0.75,  # 0-1
    "capex_feasibility": "high|medium|low",
    "key_findings": ["Finding 1", "Finding 2"],
    "risks_identified": ["Risk 1", "Risk 2"],
    "recommendation": "GO|CONDITIONAL_GO|NO_GO",
    "confidence": 0.88  # 0-1
}

Be factual, concise, and focus on financial/operational viability."""
    
    def run(self, state: Dict[str, Any]) -> Dict[str, Any]:
        """
        Audit project financials and promoter viability.
        
        Args:
            state: State dict with project info
        
        Returns:
            Updated state with auditor findings
        """
        project = state.get("project", {})
        project_name = project.get("project_name", "Unknown")
        promoter = project.get("promoter", "Unknown")
        capacity_mw = project.get("capacity_mw", 0)
        capex_est = project.get("estimated_capex_millions", 0)
        country = project.get("country", "")
        
        print(f"\n🔍 Auditor: Researching {promoter} for project '{project_name}'...")
        
        # Step 1: Research the promoter company
        company_data = self.research_tool.search_company(promoter, country)
        
        # Step 2: Build analysis message for LLM
        analysis_message = f"""
Project: {project_name}
Location: {country}
Capacity: {capacity_mw} MW
Estimated CAPEX: ${capex_est}M

Promoter Company Data:
{json.dumps(company_data, indent=2)}

Based on this company's history, financials, and past projects:
1. Assess their financial health (0-1 score)
2. Evaluate their track record (0-1 score)
3. Determine if this CAPEX is feasible for them
4. Identify any red flags or risks
5. Provide overall recommendation (GO/CONDITIONAL_GO/NO_GO)

Respond ONLY with valid JSON, no other text.
"""
        
        # Step 3: Get LLM analysis
        auditor_analysis = self._call_llm(analysis_message, use_json=True)
        
        # Step 4: Enrich state with findings
        state["auditor_findings"] = auditor_analysis
        state["auditor_company_data"] = company_data
        
        print(f"✅ Auditor: Completed analysis")
        print(f"   Financial Score: {auditor_analysis.get('financial_score', 'N/A')}")
        print(f"   Track Record Score: {auditor_analysis.get('track_record_score', 'N/A')}")
        print(f"   Recommendation: {auditor_analysis.get('recommendation', 'N/A')}")
        
        return state


if __name__ == "__main__":
    from src.doed_scraper import scrape_doed_projects
    
    agent = AuditorAgent()
    
    projects = scrape_doed_projects()
    state = {"project": projects[0]}
    
    result = agent.run(state)
    print("\nAuditor Findings:")
    print(json.dumps(result["auditor_findings"], indent=2))
