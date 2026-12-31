"""Validation tests ensuring data/tools_catalog.json and docs/TOOLS_EVALUATION.md agree."""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

REQUIRED_FIELDS = {
    "id",
    "name",
    "source_image",
    "section",
    "repo_url",
    "owner_repo",
    "verified",
    "stars_verified",
    "license",
    "last_pushed",
    "stack",
    "os_support",
    "headless_linux",
    "gpu_required",
    "pipeline_stage",
    "decision",
    "score_fit",
    "score_effort",
    "justification_es",
    "integration_strategy",
}

VALID_DECISIONS = {"ADOPT_CORE", "ADOPT_ADAPTER", "DEFER", "REJECT"}


def _load_catalog(repo_root: Path) -> list[dict[str, object]]:
    path = repo_root / "data" / "tools_catalog.json"
    assert path.exists(), "data/tools_catalog.json is missing"
    data = json.loads(path.read_text(encoding="utf-8"))
    assert isinstance(data, list)
    return data


def test_catalog_schema_and_counts(repo_root: Path) -> None:
    catalog = _load_catalog(repo_root)
    assert len(catalog) == 18, f"Expected 18 verified unique tools, got {len(catalog)}"

    ids = [str(entry["id"]) for entry in catalog]
    assert len(ids) == len(set(ids)), "Duplicate tool IDs found"

    decisions: Counter[str] = Counter()
    for entry in catalog:
        missing = REQUIRED_FIELDS - set(entry.keys())
        assert not missing, f"Tool {entry.get('id')} missing fields: {missing}"
        assert entry["verified"] is True, f"Tool {entry['id']} is not verified"

        repo_url = str(entry["repo_url"])
        owner_repo = str(entry["owner_repo"])
        assert repo_url == f"https://github.com/{owner_repo}", (
            f"URL mismatch for {entry['id']}: {repo_url} vs {owner_repo}"
        )

        decision = str(entry["decision"])
        assert decision in VALID_DECISIONS, f"Invalid decision {decision} for {entry['id']}"
        decisions[decision] += 1

        stars = entry["stars_verified"]
        assert isinstance(stars, int) and stars > 0
        fit = entry["score_fit"]
        effort = entry["score_effort"]
        assert isinstance(fit, int) and 1 <= fit <= 10
        assert isinstance(effort, int) and 1 <= effort <= 10
        assert isinstance(entry["headless_linux"], bool)
        assert isinstance(entry["gpu_required"], bool)
        assert len(str(entry["justification_es"]).strip()) >= 30

    assert decisions == Counter(
        {"ADOPT_CORE": 1, "ADOPT_ADAPTER": 10, "DEFER": 6, "REJECT": 1}
    ), f"Unexpected verdict distribution: {decisions}"


def test_catalog_matches_markdown_evaluation(repo_root: Path) -> None:
    catalog = _load_catalog(repo_root)
    md_path = repo_root / "docs" / "TOOLS_EVALUATION.md"
    assert md_path.exists(), "docs/TOOLS_EVALUATION.md is missing"
    md_text = md_path.read_text(encoding="utf-8")

    # Confirm explicit disclosure about missing Post 3/6.
    assert "3/6" in md_text
    assert "18" in md_text

    for entry in catalog:
        owner_repo = str(entry["owner_repo"])
        name = str(entry["name"])
        decision = str(entry["decision"])
        assert owner_repo in md_text, f"{owner_repo} missing in TOOLS_EVALUATION.md"
        assert name in md_text, f"{name} missing in TOOLS_EVALUATION.md"
        assert decision in md_text, f"{decision} missing in TOOLS_EVALUATION.md"


def test_key_tool_verdicts_and_license_notes(repo_root: Path) -> None:
    by_id = {str(e["id"]): e for e in _load_catalog(repo_root)}
    assert by_id["ffmpeg"]["decision"] == "ADOPT_CORE"
    assert by_id["scarlet"]["decision"] == "REJECT"
    assert by_id["scarlet"]["headless_linux"] is False
    assert by_id["neonclipping"]["decision"] == "ADOPT_ADAPTER"
    assert "AGPL-3.0" in str(by_id["neonclipping"]["license"])
    assert "Company License" in str(by_id["remotion"]["license"])
    assert "GPL-3.0" in str(by_id["blender-mcp"]["license"])
