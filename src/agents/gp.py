"""
GP Agent for HydroPulse.
Synthesizes Scout, Auditor, and Skeptic findings into an Investment Memo.
"""

import json
from datetime import datetime
from typing import Dict, Any, Optional
from src.agents.base_agent import BaseAgent
from src.llm_client import GroqLLMClient


class GPAgent(BaseAgent):
    """General Partner Agent - synthesizes all findings into Investment Memo."""
    
    def __init__(self, llm_client: Optional[GroqLLMClient] = None):
        """Initialize GP Agent."""
        super().__init__(name="gp", llm_client=llm_client)
    
    def system_prompt(self) -> str:
        """Return GP system prompt."""
        return """You are the General Partner (GP) Agent for HydroPulse, synthesizing investment recommendations.

Your role is to:
1. Integrate findings from Auditor (financial viability) and Skeptic (risk assessment)
2. Synthesize into a clear, executive-ready Investment Memo
3. Provide a FINAL recommendation (GO/CONDITIONAL_GO/NO_GO) with confidence
4. Format as professional Markdown for LP presentation

Create a well-structured Markdown memo that:
- Opens with Executive Summary
- Highlights Project Overview (capacity, location, promoter)
- Details Financial Assessment
- Details Risk Assessment
- Provides clear Recommendation with conditions
- Lists Next Steps

IMPORTANT: Return ONLY the Markdown memo content. No JSON, no metadata, just Markdown."""
    
    def run(self, state: Dict[str, Any]) -> Dict[str, Any]:
        """
        Synthesize all findings into Investment Memo.
        
        Args:
            state: State dict with all prior agent findings
        
        Returns:
            Updated state with Investment Memo
        """
        project = state.get("project", {})
        auditor_findings = state.get("auditor_findings", {})
        skeptic_findings = state.get("skeptic_findings", {})
        
        project_name = project.get("project_name", "Unknown")
        print(f"\n📋 GP: Synthesizing Investment Memo for '{project_name}'...")
        
        # Build memo generation prompt
        memo_prompt = f"""
Synthesize this into a professional Investment Memo (Markdown format):

PROJECT OVERVIEW:
- Name: {project.get('project_name')}
- Location: {project.get('location')} ({project.get('country')})
- Capacity: {project.get('capacity_mw')} MW
- Promoter: {project.get('promoter')}
- Estimated CAPEX: ${project.get('estimated_capex_millions')}M
- Stage: {project.get('project_stage')}

AUDITOR FINDINGS:
{json.dumps(auditor_findings, indent=2)}

SKEPTIC FINDINGS:
{json.dumps(skeptic_findings, indent=2)}

Create a 5-section Markdown memo:
1. Executive Summary (2-3 sentences)
2. Project Overview (key details)
3. Financial Assessment (auditor analysis)
4. Risk Assessment (skeptic findings)
5. Recommendation & Next Steps (final decision with conditions)

Be clear, professional, and suitable for LP distribution.

Output ONLY Markdown content. No other text.
"""
        
        # Get LLM to generate memo
        memo_markdown = self._call_llm(memo_prompt, use_json=False)
        
        # Extract recommendation from findings for metadata
        recommendation = "GO"
        if auditor_findings.get("recommendation") == "NO_GO":
            recommendation = "NO_GO"
        elif skeptic_findings.get("recommendation") == "HIGH_RISK":
            recommendation = "CONDITIONAL_GO"
        
        # Calculate final score
        financial_score = auditor_findings.get("financial_score", 0.5)
        track_record = auditor_findings.get("track_record_score", 0.5)
        risk_score = 1 - skeptic_findings.get("overall_risk_score", 0.5)
        final_score = (financial_score * 0.4 + track_record * 0.3 + risk_score * 0.3) * 100
        
        # Prepare Investment Memo metadata
        memo_data = {
            "memo_id": f"MEMO-{datetime.now().strftime('%Y%m%d-%H%M%S')}",
            "project_id": project.get("project_id", "Unknown"),
            "project_name": project_name,
            "created_date": datetime.now().isoformat(),
            "recommendation": recommendation,
            "viability_score": round(final_score, 1),  # 0-100
            "auditor_score": auditor_findings.get("financial_score", 0),
            "risk_level": skeptic_findings.get("recommendation", "UNKNOWN"),
            "memo_content": memo_markdown,
        }
        
        state["investment_memo"] = memo_data
        
        print(f"✅ GP: Investment Memo generated")
        print(f"   Memo ID: {memo_data['memo_id']}")
        print(f"   Viability Score: {memo_data['viability_score']}/100")
        print(f"   Recommendation: {recommendation}")
        
        return state
    
    def export_memo(self, memo_data: Dict[str, Any], filename: str = "investment_memo.md") -> str:
        """
        Export Investment Memo to Markdown file.
        
        Args:
            memo_data: Memo data from state
            filename: Output filename
        
        Returns:
            Path to saved file
        """
        filepath = f"./{filename}"
        
        with open(filepath, "w") as f:
            # Write header with metadata
            f.write(f"# Investment Memo\n\n")
            f.write(f"**Memo ID:** {memo_data.get('memo_id')}\n")
            f.write(f"**Project:** {memo_data.get('project_name')}\n")
            f.write(f"**Date:** {memo_data.get('created_date')}\n")
            f.write(f"**Viability Score:** {memo_data.get('viability_score')}/100\n")
            f.write(f"**Recommendation:** {memo_data.get('recommendation')}\n\n")
            f.write("---\n\n")
            
            # Write memo content
            f.write(memo_data.get("memo_content", ""))
        
        print(f"📄 Memo exported to {filepath}")
        return filepath


if __name__ == "__main__":
    from src.doed_scraper import scrape_doed_projects
    from src.agents.auditor import AuditorAgent
    from src.agents.skeptic import SkepticAgent
    
    auditor = AuditorAgent()
    skeptic = SkepticAgent()
    gp = GPAgent()
    
    projects = scrape_doed_projects()
    state = {"project": projects[0]}
    
    state = auditor.run(state)
    state = skeptic.run(state)
    state = gp.run(state)
    
    print("\n" + "="*60)
    print("INVESTMENT MEMO")
    print("="*60)
    print(state["investment_memo"]["memo_content"])
    
    # Export to file
    gp.export_memo(state["investment_memo"], "investment_memo.md")
