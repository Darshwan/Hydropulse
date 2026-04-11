"""Demo script showing HydroPulse orchestrator in action.

Recommended run command: uv run python demo.py
"""

import sys
import json
from pathlib import Path

# Add src to path
sys.path.insert(0, str(Path(__file__).parent))


def demo_basic():
    """Basic orchestrator demo."""
    print("\n" + "="*70)
    print("📊 HYDROPULSE ORCHESTRATOR - DEMO")
    print("="*70)
    
    from src.orchestrator import HydroPulseOrchestrator
    
    # Initialize orchestrator
    orchestrator = HydroPulseOrchestrator()
    
    # Process a project (uses Scout to find DoED projects)
    print("\n🚀 Starting agent swarm workflow...\n")
    final_state = orchestrator.process_project()
    
    # Check for errors
    if final_state.get("error"):
        print(f"\n❌ Error: {final_state['error']}")
        return False
    
    # Print results
    return print_results(final_state, orchestrator)


def demo_custom_project():
    """Demo with a custom project."""
    print("\n" + "="*70)
    print("📊 HYDROPULSE - CUSTOM PROJECT DEMO")
    print("="*70)
    
    from src.orchestrator import HydroPulseOrchestrator
    
    # Define custom project
    custom_project = {
        "project_id": "PRJ-DEMO-001",
        "project_name": "Demo Hydropower Project - Guinea",
        "location": "Conakry Region",
        "country": "GN",
        "capacity_mw": 150,
        "project_stage": "feasibility",
        "estimated_capex_millions": 450,
        "promoter": "Global Infrastructure Partners",
        "license_type": "exploration_permit",
        "issued_date": "2026-03-01",
        "authority": "Guinea Ministry of Energy",
    }
    
    print("\n📍 Custom Project Details:")
    print(f"   Name: {custom_project['project_name']}")
    print(f"   Location: {custom_project['location']} ({custom_project['country']})")
    print(f"   Capacity: {custom_project['capacity_mw']} MW")
    print(f"   CAPEX: ${custom_project['estimated_capex_millions']}M")
    print(f"   Promoter: {custom_project['promoter']}")
    
    # Initialize orchestrator
    orchestrator = HydroPulseOrchestrator()
    
    # Process custom project
    print("\n🚀 Processing through agent swarm...\n")
    final_state = orchestrator.process_project(custom_project)
    
    if final_state.get("error"):
        print(f"\n❌ Error: {final_state['error']}")
        return False
    
    return print_results(final_state, orchestrator)


def demo_multiple_projects():
    """Demo processing multiple projects."""
    print("\n" + "="*70)
    print("📊 HYDROPULSE - BATCH PROCESSING DEMO")
    print("="*70)
    
    from src.doed_scraper import scrape_doed_projects
    from src.orchestrator import HydroPulseOrchestrator
    
    orchestrator = HydroPulseOrchestrator()
    
    # Get projects from DoED
    projects = scrape_doed_projects()
    
    print(f"\n📋 Found {len(projects)} projects from DoED")
    
    results = []
    for i, project in enumerate(projects[:2], 1):  # Process first 2 projects
        print(f"\n{'─'*70}")
        print(f"Processing Project {i}/{len(projects[:2])}: {project['project_name']}")
        print('─'*70)
        
        final_state = orchestrator.process_project(project)
        
        if final_state.get("error"):
            print(f"❌ Error: {final_state['error']}")
            continue
        
        memo = final_state.get("investment_memo", {})
        results.append({
            "project_name": project["project_name"],
            "recommendation": memo.get("recommendation"),
            "viability_score": memo.get("viability_score"),
            "memo_id": memo.get("memo_id"),
        })
        
        print(f"✅ Completed: {memo.get('recommendation')} (Score: {memo.get('viability_score')}/100)")
    
    # Summary
    print(f"\n{'='*70}")
    print("📊 BATCH PROCESSING COMPLETE")
    print('='*70)
    print(f"\nProcessed {len(results)} projects:")
    for r in results:
        print(f"  • {r['project_name']}: {r['recommendation']} ({r['viability_score']}/100)")
    
    return True


def print_results(final_state: dict, orchestrator) -> bool:
    """Print workflow results."""
    project = final_state.get("project", {})
    auditor = final_state.get("auditor_findings", {})
    skeptic = final_state.get("skeptic_findings", {})
    memo = final_state.get("investment_memo", {})
    
    print("\n" + "="*70)
    print("📊 WORKFLOW RESULTS")
    print("="*70)
    
    # Project Info
    print(f"\n📍 Project: {project.get('project_name')}")
    print(f"   Location: {project.get('location')} ({project.get('country')})")
    print(f"   Capacity: {project.get('capacity_mw')} MW")
    print(f"   Promoter: {project.get('promoter')}")
    print(f"   Est. CAPEX: ${project.get('estimated_capex_millions')}M")
    
    # Auditor Findings
    print(f"\n💰 Auditor Assessment:")
    print(f"   Financial Score: {auditor.get('financial_score', 'N/A')}")
    print(f"   Track Record: {auditor.get('track_record_score', 'N/A')}")
    print(f"   Recommendation: {auditor.get('recommendation', 'N/A')}")
    if auditor.get('risks_identified'):
        print(f"   Risks: {', '.join(auditor['risks_identified'][:2])}")
    
    # Skeptic Findings
    print(f"\n⚠️  Skeptic Assessment:")
    print(f"   Overall Risk Score: {skeptic.get('overall_risk_score', 'N/A')}")
    print(f"   Risk Level: {skeptic.get('recommendation', 'N/A')}")
    if skeptic.get('red_flags'):
        print(f"   Key Red Flags:")
        for flag in skeptic.get('red_flags', [])[:3]:
            print(f"     • {flag}")
    
    # GP Recommendation
    print(f"\n✅ Final Recommendation:")
    print(f"   Memo ID: {memo.get('memo_id')}")
    print(f"   Viability Score: {memo.get('viability_score')}/100")
    print(f"   Recommendation: {memo.get('recommendation')}")
    
    # Memo Preview
    print(f"\n📋 Investment Memo Preview:")
    print("   " + "─"*66)
    memo_lines = memo.get("memo_content", "").split("\n")[:15]
    for line in memo_lines:
        print(f"   {line}")
    print("   " + "─"*66)
    print("   ... [memo continues] ...")
    
    # Export
    print(f"\n💾 Exporting results...")
    results = orchestrator.export_results(final_state, output_dir="./output")
    print(f"   Memo saved to: {results.get('memo')}")
    print(f"   State saved to: {results.get('state')}")
    
    return True


def main():
    """Run demo."""
    import argparse
    
    parser = argparse.ArgumentParser(description="HydroPulse Orchestrator Demo")
    parser.add_argument(
        "--mode",
        choices=["basic", "custom", "batch"],
        default="basic",
        help="Demo mode to run"
    )
    
    args = parser.parse_args()
    
    try:
        if args.mode == "basic":
            return 0 if demo_basic() else 1
        elif args.mode == "custom":
            return 0 if demo_custom_project() else 1
        elif args.mode == "batch":
            return 0 if demo_multiple_projects() else 1
    except Exception as e:
        print(f"\n❌ Error: {e}")
        import traceback
        traceback.print_exc()
        return 1


if __name__ == "__main__":
    sys.exit(main())
