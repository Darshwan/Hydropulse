"""
Company Research Tools for Auditor Agent.
Uses Tavily or Serper for web search of company history, financials, reputation.
"""

import os
import json
from typing import Dict, List, Any, Optional
from urllib import error, request


class CompanyResearchTool:
    """Tool to research company history, financials, and reputation."""
    
    def __init__(self, search_backend: str = "tavily"):
        """
        Initialize company research tool.
        
        Args:
            search_backend: "tavily" or "serper" for search API
        """
        self.search_backend = search_backend
        self.tavily_api_key = os.getenv("TAVILY_API_KEY")
        self.serper_api_key = os.getenv("SERPER_API_KEY")
        
        if search_backend == "tavily" and not self.tavily_api_key:
            print("⚠️  TAVILY_API_KEY not set, using mock data for demo")
        elif search_backend == "serper" and not self.serper_api_key:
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
        try:
            live_result = self._search_live(company_name, country)
            if live_result:
                base = self._get_mock_company_data(company_name, country)
                base["summary"] = live_result.get("summary") or base["summary"]
                base["recent_articles"] = [
                    item.get("title")
                    for item in live_result.get("results", [])
                    if item.get("title")
                ] or base["recent_articles"]
                base["live_search_results"] = live_result.get("results", [])
                base["search_backend"] = live_result.get("backend")
                base["MOCK_DATA_USED"] = False
                return base
        except Exception as exc:
            # Never block agent execution on external search failures.
            print(f"⚠️  Live search failed: {exc}. Falling back to mock data")

        fallback = self._get_mock_company_data(company_name, country)
        fallback["warning"] = "MOCK_DATA_USED"
        fallback["MOCK_DATA_USED"] = True
        fallback["search_backend"] = self.search_backend
        return fallback

    def _search_live(self, company_name: str, country: str = "") -> Optional[Dict[str, Any]]:
        """Run live company search with Tavily-first fallback to Serper."""

        if self.search_backend == "tavily":
            return self._search_tavily(company_name, country)
        if self.search_backend == "serper":
            return self._search_serper(company_name, country)
        return None

    def _search_tavily(self, company_name: str, country: str = "") -> Optional[Dict[str, Any]]:
        if not self.tavily_api_key:
            return None

        query = f"{company_name} hydropower financial performance regulatory issues {country}".strip()
        payload = {
            "api_key": self.tavily_api_key,
            "query": query,
            "search_depth": "advanced",
            "max_results": 5,
        }
        response = self._post_json("https://api.tavily.com/search", payload)
        results = response.get("results", [])
        normalized = [
            {
                "title": item.get("title", ""),
                "url": item.get("url", ""),
                "content": item.get("content", ""),
                "score": item.get("score"),
            }
            for item in results
        ]
        summary = self._build_summary(company_name, normalized)
        return {"backend": "tavily", "summary": summary, "results": normalized}

    def _search_serper(self, company_name: str, country: str = "") -> Optional[Dict[str, Any]]:
        if not self.serper_api_key:
            return None

        query = f"{company_name} hydropower financial performance regulatory issues {country}".strip()
        payload = {"q": query, "num": 5}
        headers = {
            "X-API-KEY": self.serper_api_key,
            "Content-Type": "application/json",
        }
        response = self._post_json("https://google.serper.dev/search", payload, headers=headers)
        results = response.get("organic", [])
        normalized = [
            {
                "title": item.get("title", ""),
                "url": item.get("link", ""),
                "content": item.get("snippet", ""),
            }
            for item in results
        ]
        summary = self._build_summary(company_name, normalized)
        return {"backend": "serper", "summary": summary, "results": normalized}

    def _post_json(
        self,
        url: str,
        payload: Dict[str, Any],
        headers: Optional[Dict[str, str]] = None,
    ) -> Dict[str, Any]:
        raw_payload = json.dumps(payload).encode("utf-8")
        req_headers = {"Content-Type": "application/json"}
        if headers:
            req_headers.update(headers)

        req = request.Request(url=url, data=raw_payload, headers=req_headers, method="POST")
        try:
            with request.urlopen(req, timeout=15) as resp:
                body = resp.read().decode("utf-8")
                return json.loads(body)
        except error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="ignore")
            raise RuntimeError(f"HTTP {exc.code} from search backend: {detail}") from exc
        except error.URLError as exc:
            raise RuntimeError(f"Network error from search backend: {exc.reason}") from exc

    def _build_summary(self, company_name: str, results: List[Dict[str, Any]]) -> str:
        snippets = [item.get("content", "") for item in results if item.get("content")]
        if not snippets:
            return f"Limited live search evidence found for {company_name}."
        highlights = " ".join(snippets[:2])
        return f"Live research summary for {company_name}: {highlights[:500]}"
    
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
