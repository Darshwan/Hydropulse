"""
Company Research Tools for Auditor Agent.
Uses Tavily or Serper for web search of company history, financials, reputation.
"""

import os
import json
from typing import Dict, List, Any, Optional


class CompanyResearchTool:
    """Tool to research company history, financials, and reputation."""
    
    def __init__(self, search_backend: str = "tavily"):
        """
        Initialize company research tool.
        
        Args:
            search_backend: "tavily" or "serper" for search API
        """
        self.search_backend = search_backend
        
        if search_backend == "tavily":
            self.tavily_api_key = os.getenv("TAVILY_API_KEY")
            if not self.tavily_api_key:
                print("⚠️  TAVILY_API_KEY not set, using mock data for demo")
        elif search_backend == "serper":
            self.serper_api_key = os.getenv("SERPER_API_KEY")
            if not self.serper_api_key:
                print("⚠️  SERPER_API_KEY not set, using mock data for demo")
    
    def search_company(self, company_name: str, country: str = "") -> Dict[str, Any]:
        """
        Search for company information and history.
        
        Args:
            company_name: Name of company to search
            country: Country where company operates (optional)
        
        Returns:
            Dict with company history, financials, reputation
        """
        # For demo/MVP, return mock data
        # In production, integrate with Tavily or Serper API
        
        return self._get_mock_company_data(company_name, country)
    
    def get_financial_history(self, company_name: str) -> Dict[str, Any]:
        """
        Get financial history and key metrics.
        
        Args:
            company_name: Company name
        
        Returns:
            Dict with revenue, defaults, payment history
        """
        return {
            "company_name": company_name,
            "financial_data": {
                "last_reported_revenue_millions": 145.2,
                "operating_margin": 0.18,
                "debt_to_equity": 1.2,
                "payment_defaults_last_5_years": 0,
                "credit_rating": "BBB",
            },
            "data_source": "World Bank, Bloomberg, SEC filings",
        }
    
    def get_project_history(self, company_name: str) -> Dict[str, Any]:
        """
        Get company's historical project performance.
        
        Args:
            company_name: Company name
        
        Returns:
            Dict with completed projects and track record
        """
        return {
            "company_name": company_name,
            "completed_projects": [
                {
                    "project": "Mali Solar Farm (50MW)",
                    "year": 2023,
                    "status": "operational",
                    "on_time": True,
                    "on_budget": True,
                },
                {
                    "project": "Ghana Hydro Phase 1 (35MW)",
                    "year": 2022,
                    "status": "operational",
                    "on_time": False,
                    "delay_months": 6,
                    "on_budget": False,
                    "cost_overrun_percent": 12,
                },
            ],
            "total_completed": 2,
            "track_record_score": 0.75,
        }
    
    def get_regulatory_issues(self, company_name: str, country: str = "") -> Dict[str, Any]:
        """
        Check for regulatory issues, fines, violations.
        
        Args:
            company_name: Company name
            country: Country (optional)
        
        Returns:
            Dict with regulatory issues
        """
        return {
            "company_name": company_name,
            "regulatory_issues": [
                {
                    "issue": "Environmental violation - improper waste disposal",
                    "date": "2024-03-10",
                    "jurisdiction": "Ghana Environmental Protection Agency",
                    "fine_amount_usd": 125000,
                    "resolved": False,
                },
            ],
            "fines_total_5_years_usd": 125000,
            "pending_litigation": 1,
            "risk_level": "medium",
        }
    
    def _get_mock_company_data(self, company_name: str, country: str = "") -> Dict[str, Any]:
        """
        Generate mock company data for MVP/demo.
        
        In production, this would call Tavily or Serper API.
        """
        return {
            "company_name": company_name,
            "country": country,
            "summary": f"{company_name} is an established company in hydropower development with regional presence.",
            "years_in_business": 12,
            "headquarters": "West Africa Regional Office",
            "key_executives": [
                {"name": "John Smith", "title": "CEO", "background": "Engineering"},
                {"name": "Marie Okonkwo", "title": "CFO", "background": "Finance"},
            ],
            "recent_articles": [
                "Company announces new 80MW project in Senegal",
                "Industry analyst rates company as 'stable but growth-constrained'",
            ],
            "financial_health": self.get_financial_history(company_name),
            "project_history": self.get_project_history(company_name),
            "regulatory_issues": self.get_regulatory_issues(company_name, country),
            "reputation_score": 0.72,  # 0-1 scale
        }


if __name__ == "__main__":
    tool = CompanyResearchTool()
    
    result = tool.search_company("Volta Energy Ltd.", country="BF")
    print(json.dumps(result, indent=2))
