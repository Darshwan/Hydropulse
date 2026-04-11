"""Validation script to verify HydroPulse setup.

Recommended run command: uv run python test_setup.py
"""

import sys
import os
from pathlib import Path

# Add src to path
sys.path.insert(0, str(Path(__file__).parent))

def test_imports():
    """Test that all imports work."""
    print("🧪 Testing imports...")
    
    try:
        from groq import Groq
        print("  ✅ groq")
    except ImportError as e:
        print(f"  ❌ groq: {e}")
        return False
    
    try:
        from langgraph.graph import StateGraph
        print("  ✅ langgraph")
    except ImportError as e:
        print(f"  ❌ langgraph: {e}")
        return False
    
    try:
        from src.llm_client import GroqLLMClient
        print("  ✅ src.llm_client")
    except ImportError as e:
        print(f"  ❌ src.llm_client: {e}")
        return False
    
    try:
        from src.doed_scraper import scrape_doed_projects
        print("  ✅ src.doed_scraper")
    except ImportError as e:
        print(f"  ❌ src.doed_scraper: {e}")
        return False
    
    try:
        from src.agents.auditor import AuditorAgent
        print("  ✅ src.agents.auditor")
    except ImportError as e:
        print(f"  ❌ src.agents.auditor: {e}")
        return False
    
    try:
        from src.agents.skeptic import SkepticAgent
        print("  ✅ src.agents.skeptic")
    except ImportError as e:
        print(f"  ❌ src.agents.skeptic: {e}")
        return False
    
    try:
        from src.agents.gp import GPAgent
        print("  ✅ src.agents.gp")
    except ImportError as e:
        print(f"  ❌ src.agents.gp: {e}")
        return False
    
    try:
        from src.orchestrator import HydroPulseOrchestrator
        print("  ✅ src.orchestrator")
    except ImportError as e:
        print(f"  ❌ src.orchestrator: {e}")
        return False
    
    return True


def test_environment():
    """Test environment variables."""
    print("\n🔐 Testing environment variables...")
    
    from config import Config
    
    if not Config.GROQ_API_KEY:
        print("  ❌ GROQ_API_KEY not set")
        print("     → Create a .env file with your Groq API key")
        print("     → Get key from: https://console.groq.com")
        return False
    
    print(f"  ✅ GROQ_API_KEY: {Config.GROQ_API_KEY[:10]}...")
    print(f"  ✅ LLM_MODEL: {Config.LLM_MODEL}")
    print(f"  ✅ OUTPUT_DIR: {Config.OUTPUT_DIR}")
    
    return True


def test_doed_scraper():
    """Test DoED scraper."""
    print("\n🔍 Testing DoED scraper...")
    
    try:
        from src.doed_scraper import scrape_doed_projects
        
        projects = scrape_doed_projects()
        if not projects:
            print("  ❌ No projects returned")
            return False
        
        print(f"  ✅ Scraper returned {len(projects)} projects")
        print(f"  ✅ Sample project: {projects[0]['project_name']}")
        
        return True
    except Exception as e:
        print(f"  ❌ Error: {e}")
        return False


def test_company_research():
    """Test company research tool."""
    print("\n🏢 Testing company research tool...")
    
    try:
        from src.company_research import CompanyResearchTool
        
        tool = CompanyResearchTool()
        data = tool.search_company("Test Company", "XX")
        
        if not data:
            print("  ❌ No data returned")
            return False
        
        print(f"  ✅ Company research tool works")
        print(f"  ✅ Returned fields: {', '.join(data.keys())}")
        
        return True
    except Exception as e:
        print(f"  ❌ Error: {e}")
        return False


def test_llm_client():
    """Test LLM client."""
    print("\n🤖 Testing Groq/Llama3 LLM client...")
    
    try:
        from src.llm_client import GroqLLMClient
        from config import Config
        
        client = GroqLLMClient()
        
        # Test with simple prompt
        response = client.invoke(
            system_prompt="You are a helpful assistant.",
            user_message="What is hydropower? (Answer in 1 sentence)",
            max_tokens=256,
        )
        
        if not response:
            print("  ❌ No response from LLM")
            return False
        
        print(f"  ✅ LLM responded ({len(response)} chars)")
        print(f"     Response: {response[:100]}...")
        
        return True
    except Exception as e:
        print(f"  ❌ Error: {e}")
        print("     → Check your GROQ_API_KEY")
        print("     → Check Groq API status: https://status.groq.com")
        return False


def test_agents():
    """Test individual agents."""
    print("\n👥 Testing individual agents...")
    
    try:
        from src.agents.auditor import AuditorAgent
        from src.agents.skeptic import SkepticAgent
        from src.agents.gp import GPAgent
        
        print("  ✅ AuditorAgent imported")
        print("  ✅ SkepticAgent imported")
        print("  ✅ GPAgent imported")
        
        # Try instantiating
        auditor = AuditorAgent()
        skeptic = SkepticAgent()
        gp = GPAgent()
        
        print("  ✅ All agents instantiated")
        
        return True
    except Exception as e:
        print(f"  ❌ Error: {e}")
        return False


def test_orchestrator():
    """Test orchestrator setup."""
    print("\n🎭 Testing orchestrator...")
    
    try:
        from src.orchestrator import HydroPulseOrchestrator
        
        orchestrator = HydroPulseOrchestrator()
        
        print("  ✅ Orchestrator created")
        print("  ✅ LangGraph workflow compiled")
        
        return True
    except Exception as e:
        print(f"  ❌ Error: {e}")
        return False


def main():
    """Run all tests."""
    print("\n" + "="*60)
    print("🚀 HydroPulse Setup Validation")
    print("="*60)
    
    tests = [
        ("Imports", test_imports),
        ("Environment", test_environment),
        ("DoED Scraper", test_doed_scraper),
        ("Company Research", test_company_research),
        ("LLM Client", test_llm_client),
        ("Agents", test_agents),
        ("Orchestrator", test_orchestrator),
    ]
    
    results = []
    for name, test_fn in tests:
        try:
            result = test_fn()
            results.append((name, result))
        except Exception as e:
            print(f"\n❌ Test '{name}' crashed: {e}")
            import traceback
            traceback.print_exc()
            results.append((name, False))
    
    # Summary
    print("\n" + "="*60)
    print("📊 Validation Summary")
    print("="*60)
    
    passed = sum(1 for _, result in results if result)
    total = len(results)
    
    for name, result in results:
        status = "✅" if result else "❌"
        print(f"{status} {name}")
    
    print(f"\nResult: {passed}/{total} tests passed")
    
    if passed == total:
        print("\n✅ All checks passed! You're ready to run HydroPulse")
        print("   Run: uv run python main.py")
        return 0
    else:
        print("\n❌ Some checks failed. See details above.")
        return 1


if __name__ == "__main__":
    sys.exit(main())
