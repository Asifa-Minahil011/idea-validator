"""M3 pipeline: M8 generation -> M9 scoring -> M11 verdict."""

from __future__ import annotations

import json
import os
from typing import Any

import httpx

from services.idea_generator.src.models import GenerationRequest
from services.validation.src.evidence import validate_evidence
from services.validation.src.models import EvidenceItem as M9Evidence
from services.validation.src.projection import to_m11_scores
from services.validation.src.scorers import run_scorers


M8_URL = os.getenv("M8_URL", "http://idea-generator:8000").rstrip("/")
M11_URL = os.getenv("VERDICT_URL", "http://verdict:8000").rstrip("/")
TIMEOUT = float(os.getenv("ORCHESTRATOR_TIMEOUT", "30"))


def _m9_evidence(survivor: dict[str, Any], request: GenerationRequest) -> list[M9Evidence]:
    """Convert actual M8 research and profile data into M9 evidence records."""
    converted: list[M9Evidence] = []
    seen: set[str] = set()

    for item in survivor.get("evidence", []):
        evidence_id = item.get("evidence_id")
        content = item.get("quote") or item.get("name")
        if not isinstance(evidence_id, str) or not evidence_id.strip():
            continue
        if not isinstance(content, str) or not content.strip():
            continue
        if evidence_id in seen:
            continue
        seen.add(evidence_id)
        converted.append(
            M9Evidence(
                evidence_id=evidence_id,
                content=content,
                source_type="research",
                source=item.get("source"),
                url=item.get("url"),
            )
        )

    # The profile is explicitly marked as profile evidence, never market research.
    run_id = request.run_id or "run"
    idea_id = survivor.get("idea", {}).get("id", "idea")
    profile_id = f"student-profile:{run_id}:{idea_id}"
    profile_content = json.dumps(request.profile.model_dump(), sort_keys=True)
    if profile_id not in seen:
        converted.append(
            M9Evidence(
                evidence_id=profile_id,
                content=profile_content,
                source_type="student_profile",
                source="student_profile",
            )
        )

    return converted


def _m11_evidence(survivor: dict[str, Any]) -> dict[str, Any]:
    """Summarize only actual research sources/platforms for M11's evidence gate."""
    records = survivor.get("evidence", [])
    valid = [
        item for item in records
        if isinstance(item.get("evidence_id"), str)
        and item["evidence_id"].strip()
        and (item.get("quote") or item.get("name"))
    ]
    ids = list(dict.fromkeys(item["evidence_id"] for item in valid))
    platforms = {
        item["source"].strip()
        for item in valid
        if isinstance(item.get("source"), str) and item["source"].strip()
    }
    return {
        "n_sources": len(ids),
        "n_platforms": len(platforms),
        "evidence_ids": ids,
    }


def _m11_duplicates(survivor: dict[str, Any]) -> list[dict[str, Any]] | None:
    """Map only M8 duplicate outcomes that carry enough information."""
    check = survivor.get("duplicate_check") or {}
    verdict = check.get("verdict")
    closest = check.get("closest_product")

    if verdict == "clear":
        return []
    if verdict == "no_reference_products":
        return None
    if verdict in {"duplicate", "rescued_by_differentiation"} and closest:
        return [{"product": closest, "evidence_ids": []}]
    return None


def _verdict_payload(
    survivor: dict[str, Any],
    request: GenerationRequest,
    scores: dict[str, dict | None],
) -> dict[str, Any]:
    idea = survivor["idea"]
    hours = survivor["hours"]
    evidence_ids = list(idea.get("evidence_ids", []))

    return {
        "idea_id": idea["id"],
        "version": idea["version"],
        "run_id": request.run_id,
        "goal": request.profile.goal,
        "scores": scores,
        "evidence": _m11_evidence(survivor),
        "feasibility": {
            "estimated_hours": hours["effective"],
            "available_hours": hours["usable"],
            "evidence_ids": evidence_ids,
        },
        # M8 caveats are not verified legal/safety blockers.
        "risk_blockers": None,
        "duplicates": _m11_duplicates(survivor),
        "include_suggestions": True,
    }


async def run_pipeline(
    request: GenerationRequest,
    client: httpx.AsyncClient | None = None,
) -> dict[str, Any]:
    """Run the complete pipeline and return honest, traceable module outputs."""
    owns_client = client is None
    if client is None:
        client = httpx.AsyncClient(timeout=TIMEOUT)

    progress: list[dict[str, str]] = []
    warnings: list[str] = []

    try:
        progress.append({"step": "generation", "status": "started"})
        try:
            response = await client.post(
                f"{M8_URL}/generate",
                json=request.model_dump(mode="json"),
            )
            response.raise_for_status()
        except httpx.TimeoutException as exc:
            raise RuntimeError("M8 generation service timed out") from exc
        except httpx.HTTPStatusError as exc:
            raise RuntimeError(
                f"M8 generation service returned HTTP {exc.response.status_code}"
            ) from exc
        except httpx.RequestError as exc:
            raise RuntimeError("M8 generation service is unavailable") from exc

        generation = response.json()
        effective_request = request.model_copy(update={
            "run_id": generation.get("run_id") or request.run_id
        })
        progress.append({"step": "generation", "status": "completed"})

        if generation.get("mock_agents"):
            warnings.append("M8 is running mock agents; generated ideas are not LLM-generated.")
        warnings.extend(generation.get("warnings", []))

        survivors = generation.get("survivors", [])
        if not survivors:
            progress.append({"step": "validation", "status": "skipped_no_survivors"})
            progress.append({"step": "verdict", "status": "skipped_no_survivors"})
            return {
                "run_id": generation.get("run_id"),
                "status": generation.get("status", "empty"),
                "generation": generation,
                "ideas": [],
                "warnings": list(dict.fromkeys(warnings)),
                "progress": progress,
            }

        results: list[dict[str, Any]] = []
        progress.append({"step": "validation", "status": "started"})

        for survivor in survivors:
            evidence = _m9_evidence(survivor, effective_request)
            scores_result = run_scorers(evidence)
            for score in scores_result:
                validate_evidence(score, evidence)

            projected = to_m11_scores(scores_result)
            results.append({
                "idea": survivor["idea"],
                "scores": [score.model_dump(mode="json") for score in scores_result],
                "m11_scores": projected,
                "evidence_count": len(evidence),
            })

        progress.append({"step": "validation", "status": "completed"})
        if all(
            entry["scores"][i]["abstained"]
            for entry in results
            for i in range(6)
        ):
            warnings.append(
                "M9 has no connected evaluator; all six dimensions abstained. "
                "M11 verdicts must not be interpreted as fully scored evaluations."
            )

        progress.append({"step": "verdict", "status": "started"})
        for entry, survivor in zip(results, survivors):
            payload = _verdict_payload(
                survivor, effective_request, entry["m11_scores"]
            )
            try:
                response = await client.post(f"{M11_URL}/verdict", json=payload)
                response.raise_for_status()
            except httpx.TimeoutException as exc:
                raise RuntimeError("M11 verdict service timed out") from exc
            except httpx.HTTPStatusError as exc:
                raise RuntimeError(
                    f"M11 verdict service returned HTTP {exc.response.status_code}: "
                    f"{exc.response.text[:500]}"
                ) from exc
            except httpx.RequestError as exc:
                raise RuntimeError("M11 verdict service is unavailable") from exc

            entry["verdict"] = response.json()

        progress.append({"step": "verdict", "status": "completed"})
        return {
            "run_id": generation.get("run_id"),
            "status": "ok",
            "generation": generation,
            "ideas": results,
            "warnings": list(dict.fromkeys(warnings)),
            "progress": progress,
        }
    finally:
        if owns_client:
            await client.aclose()
