"""
Skeptic Agent for HydroPulse.
Red-teams project risks: geological, political, supply chain, etc.
"""

import json
from typing import Dict, Any, Optional
from src.agents.base_agent import BaseAgent
from src.llm_client import GroqLLMClient


class SkepticAgent(BaseAgent):
    """Agent that identifies and assesses project risks."""
    
    def __init__(self, llm_client: Optional[GroqLLMClient] = None):
        """Initialize Skeptic Agent."""
        super().__init__(name="skeptic", llm_client=llm_client)
    
    def system_prompt(self) -> str:
        """Return Skeptic system prompt."""
        return """You are a Skeptic Agent for HydroPulse, a fintech platform evaluating hydropower projects.

Your role is to CHALLENGE and RED-TEAM the project by identifying:
1. Geological risks (earthquakes, water scarcity, drought patterns)
2. Political/regulatory risks (government instability, permit revocation)
3. Supply chain risks (turbine sourcing delays, material costs)
4. Historical delays (similar projects in the region)
5. Force majeure risks (climate change, conflict zones)

You are intentionally skeptical. Find problems others might miss.

You MUST provide output in valid JSON format:
{
    "project_name": "Project name",
    "overall_risk_score": 0.72,  # 0-1, higher = more risky
    "risk_categories": {
        "geological": {
            "score": 0.65,
            "issues": ["Seismic zone 3", "Water stress region"],
            "severity": "high|medium|low"
        },
        "political": {
            "score": 0.8,
            "issues": ["Elections Q4 2026", "Unstable predecessor"],
            "severity": "high"
        },
        "supply_chain": {
            "score": 0.5,
            "issues": ["Turbine lead time 18 months"],
            "severity": "medium"
        }
    },
    "red_flags": ["Critical finding 1", "Critical finding 2"],
    "recommendation": "HIGH_RISK|MEDIUM_RISK|LOW_RISK",
    "confidence": 0.85
}

Be thorough, skeptical, and evidence-based."""
    
    def run(self, state: Dict[str, Any]) -> Dict[str, Any]:
        """
        Assess project risks and red-team assumptions.
        
        Args:
            state: State dict with project info and prior findings
        
        Returns:
            Updated state with risk assessment
        """
        project = state.get("project", {})
        project_name = project.get("project_name", "Unknown")
        location = project.get("location", "Unknown")
        country = project.get("country", "Unknown")
        capacity_mw = project.get("capacity_mw", 0)
        auditor_findings = state.get("auditor_findings", {})
        
        print(f"\n🚨 Skeptic: Red-teaming project '{project_name}' in {location}...")
        
        # Build risk assessment message for LLM
        risk_message = f"""
Project: {project_name}
Location: {location} ({country})
Capacity: {capacity_mw} MW

Auditor's Assessment:
- Financial Score: {auditor_findings.get('financial_score', 'N/A')}
- Track Record Score: {auditor_findings.get('track_record_score', 'N/A')}
- Recommendation: {auditor_findings.get('recommendation', 'N/A')}

Now identify the RISKS this project faces:

1. GEOLOGICAL: Is the region in a seismic zone? Water scarcity? Drought risk?
2. POLITICAL: Is the country stable? Are there pending elections? History of policy reversals?
3. SUPPLY CHAIN: How long to procure turbines? Any material cost sensitivity?
4. HISTORICAL: Have similar projects in this region faced delays? Cost overruns?
5. FORCE MAJEURE: Climate change impacts? Regional conflicts? Other existential risks?

Think like an investment risk manager. What could go wrong?

Respond ONLY with valid JSON, no other text.
"""
        
        # Get LLM risk assessment
        risk_assessment = self._call_llm(risk_message, use_json=True)
        
        # Enrich state with risk findings
        state["skeptic_findings"] = risk_assessment
        
        print(f"✅ Skeptic: Risk assessment complete")
        print(f"   Overall Risk Score: {risk_assessment.get('overall_risk_score', 'N/A')}")
        print(f"   Risk Level: {risk_assessment.get('recommendation', 'N/A')}")
        if risk_assessment.get("red_flags"):
            print(f"   Red Flags: {len(risk_assessment['red_flags'])} identified")
            for flag in risk_assessment["red_flags"][:3]:
                print(f"     - {flag}")
        
        return state


if __name__ == "__main__":
    from src.doed_scraper import scrape_doed_projects
    from src.agents.auditor import AuditorAgent
    
    auditor = AuditorAgent()
    skeptic = SkepticAgent()
    
    projects = scrape_doed_projects()
    state = {"project": projects[0]}
    
    state = auditor.run(state)
    state = skeptic.run(state)
    
    print("\nSkeptic Findings:")
    print(json.dumps(state["skeptic_findings"], indent=2))
