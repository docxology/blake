"""Inspect Project B visualization payloads from an existing local corpus."""

import asyncio
import sys
from pathlib import Path
from typing import Any

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from blake import BlakeCorpus
from blake.viz.integrations.blake_viz_integration import BlakeVizIntegration
from blake.viz.models import VisualizationType


async def _render(
    system: BlakeVizIntegration, catalog: list[dict[str, Any]]
) -> list[str]:
    """Build in-memory payloads for registered types accepted by the API."""
    accepted = {kind.value for kind in VisualizationType}
    created = []
    for item in catalog:
        kind, category = item["type"], item["category"]
        if kind not in accepted:
            print(f"Skipping {kind} (unsupported by VisualizationConfig)")
            continue
        result = await system.create_visualization(
            kind, category, {"title": kind.replace("_", " ").title()}
        )
        if "error" in result:
            raise RuntimeError(f"{kind} failed: {result['error']}")
        if result["type"] != kind:
            raise ValueError(f"Unexpected renderer result for {kind}")
        created.append(kind)
        print(f"Created {kind} ({category})")
    return created


async def demo_visualization_system(
    data_dir: Path = Path("blake_data"),
) -> dict[str, Any]:
    """Display available features and build examples using only local data."""
    system = BlakeVizIntegration(BlakeCorpus(data_dir))
    catalog = await system.get_available_visualizations()
    print(f"Registered visualizations: {len(catalog)}")
    for item in catalog:
        print(f"  {item['type']} ({item['category']})")

    summary = await system.get_dashboard_summary()
    for dashboard in summary["available_dashboards"]:
        print(f"  {dashboard['name']} ({dashboard['component_count']} components)")
        print(f"    {dashboard['description']}")

    stats = await system.get_visualization_statistics()
    print(f"Local works: {stats['total_works']}")
    print(f"Works with images: {stats['image_works']}")
    print(f"Analyzed works: {stats['analyzed_works']}")
    if not stats["total_works"]:
        print(f"No local works in {data_dir}. No payloads created.")
        return {
            "status": "no_data",
            "visualizations_created": 0,
            "dashboards_created": 0,
            "reports_generated": 0,
        }

    created = await _render(system, catalog)
    dashboards = [
        await system.create_research_dashboard(),
        await system.create_educational_dashboard(),
        await system.create_public_dashboard(),
    ]
    for item in dashboards:
        print(f"Built {item['type']} dashboard ({item['component_count']} components)")

    reports = [
        await system.generate_research_report(),
        await system.generate_educational_report(),
        await system.generate_public_report(),
    ]
    for item in reports:
        if item.get("report") is None:
            raise ValueError(f"Missing {item['type']} report")
        print(f"Built {item['type']} report")

    return {
        "status": "success",
        "visualizations_created": len(created),
        "dashboards_created": len(dashboards),
        "reports_generated": len(reports),
    }


async def demo_specific_visualizations(
    data_dir: Path = Path("blake_data"),
) -> list[str]:
    """Build only the visualization payloads and return their type names."""
    system = BlakeVizIntegration(BlakeCorpus(data_dir))
    if not (await system.get_visualization_statistics())["total_works"]:
        print(f"No local works in {data_dir}. No payloads created.")
        return []
    return await _render(system, await system.get_available_visualizations())


async def main() -> None:
    """Run all demonstrations once and report what was created."""
    result = await demo_visualization_system()
    if result["status"] == "success":
        print(f"Visualizations created: {result['visualizations_created']}")
        print(f"Dashboards created: {result['dashboards_created']}")
        print(f"Reports generated: {result['reports_generated']}")


if __name__ == "__main__":
    asyncio.run(main())
