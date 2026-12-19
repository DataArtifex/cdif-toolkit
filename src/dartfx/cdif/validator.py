"""Two-level validation and profile QA for CDIF 2.0 metadata artifacts."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

from rdflib import Graph

from dartfx.cdif.models import CdifBaseModel
from dartfx.cdif.registry import detect_profiles, load_cdif
from dartfx.utils.validation import (
    DimensionScore,
    ValidationIssue,
    ValidationLevel,
    ValidationReport,
    ValidationSeverity,
    dimension_status_from_score,
)


def _check_jsonld_structure(raw_dict: dict[str, Any]) -> list[ValidationIssue]:
    """Check core JSON-LD structural keys (@context, @type, @id/@graph)."""
    issues: list[ValidationIssue] = []
    if "@context" not in raw_dict:
        issues.append(
            ValidationIssue(
                code="cdif.missing_context",
                level=ValidationLevel.SCHEMA,
                severity=ValidationSeverity.WARNING,
                message="JSON-LD document is missing '@context'.",
                location="@context",
                engine="jsonld",
            )
        )
    if "@type" not in raw_dict and "@graph" not in raw_dict:
        issues.append(
            ValidationIssue(
                code="cdif.missing_type",
                level=ValidationLevel.SCHEMA,
                severity=ValidationSeverity.ERROR,
                message="JSON-LD document is missing '@type' (and has no '@graph').",
                location="@type",
                engine="jsonld",
            )
        )
    return issues


def _evaluate_cdif_profile(
    model: CdifBaseModel,
    *,
    profile_keys: list[str],
) -> tuple[list[ValidationIssue], dict[str, DimensionScore], float]:
    """Run required conformance checks and FAIR/completeness QA rules on a CDIF model."""
    issues: list[ValidationIssue] = []
    dim_passed: dict[str, int] = {"conformance": 0, "discovery": 0, "identifiers": 0, "distribution": 0}
    dim_total: dict[str, int] = {"conformance": 0, "discovery": 0, "identifiers": 0, "distribution": 0}
    dim_labels = {
        "conformance": "Profile Conformance",
        "discovery": "Discovery Metadata",
        "identifiers": "Identifiers & Vocabularies",
        "distribution": "Distribution & Access",
    }

    def check(dim: str, code: str, cond: bool, severity: ValidationSeverity, msg: str, loc: str = "#") -> None:
        dim_total[dim] = dim_total.get(dim, 0) + 1
        if cond:
            dim_passed[dim] = dim_passed.get(dim, 0) + 1
        else:
            issues.append(
                ValidationIssue(
                    code=code,
                    level=ValidationLevel.PROFILE,
                    severity=severity,
                    message=msg,
                    location=loc,
                    dimension=dim,
                    engine="profile-rule",
                )
            )

    # Required / anyOf constraints from CdifBaseModel
    violations = model.validate_conformance(strict=False)
    dim_total["conformance"] += max(1, len(violations))
    if not violations:
        dim_passed["conformance"] += 1
    else:
        for v in violations:
            issues.append(
                ValidationIssue(
                    code="cdif.conformance_required",
                    level=ValidationLevel.PROFILE,
                    severity=ValidationSeverity.ERROR,
                    message=v,
                    location="#",
                    dimension="conformance",
                    engine="cdif-conformance",
                )
            )

    # Quality / FAIR heuristics on serialized JSON-LD dict
    doc = model.to_jsonld_dict(exclude_none=True, include_context=False)
    check(
        "discovery",
        "cdif.missing_name",
        bool(doc.get("schema:name")),
        ValidationSeverity.WARNING,
        "Dataset lacks 'schema:name'.",
        "schema:name",
    )
    check(
        "discovery",
        "cdif.missing_description",
        bool(doc.get("schema:description")),
        ValidationSeverity.WARNING,
        "Dataset lacks 'schema:description'.",
        "schema:description",
    )
    check(
        "discovery",
        "cdif.missing_license",
        bool(doc.get("schema:license")),
        ValidationSeverity.WARNING,
        "Dataset lacks 'schema:license'.",
        "schema:license",
    )
    check(
        "discovery",
        "cdif.missing_keywords",
        bool(doc.get("schema:keywords")),
        ValidationSeverity.INFO,
        "Dataset lacks 'schema:keywords'.",
        "schema:keywords",
    )

    raw_id = doc.get("@id") or doc.get("schema:identifier")
    check(
        "identifiers",
        "cdif.missing_identifier",
        bool(raw_id),
        ValidationSeverity.WARNING,
        "Dataset lacks a persistent '@id' or 'schema:identifier'.",
        "@id",
    )
    check(
        "identifiers",
        "cdif.missing_subject_of",
        bool(doc.get("schema:subjectOf")),
        ValidationSeverity.INFO,
        "Dataset lacks 'schema:subjectOf' CatalogRecord declaring conformsTo.",
        "schema:subjectOf",
    )

    has_dist = bool(doc.get("schema:distribution"))
    if any(k in {"discovery", "complete"} for k in profile_keys):
        check(
            "distribution",
            "cdif.missing_distribution",
            has_dist,
            ValidationSeverity.WARNING,
            "Dataset lacks 'schema:distribution'.",
            "schema:distribution",
        )

    if any(k in {"data_description", "complete"} for k in profile_keys):
        dim_labels["variables"] = "Variables & Data Description"
        dim_passed["variables"] = 0
        dim_total["variables"] = 0
        vars_raw = doc.get("schema:variableMeasured") or []
        if isinstance(vars_raw, dict):
            vars_raw = [vars_raw]
        check(
            "variables",
            "cdif.missing_variables",
            len(vars_raw) > 0,
            ValidationSeverity.WARNING,
            "Dataset lacks 'schema:variableMeasured' entries.",
            "schema:variableMeasured",
        )

    dimensions: dict[str, DimensionScore] = {}
    total_passed = 0
    total_checks = 0
    for dim_key, label in dim_labels.items():
        tot = dim_total.get(dim_key, 0)
        pas = dim_passed.get(dim_key, 0)
        if tot == 0:
            continue
        dim_score = round((pas / tot) * 100.0, 2)
        dimensions[dim_key] = DimensionScore(
            dimension=dim_key,
            label=label,
            score=dim_score,
            status=dimension_status_from_score(dim_score),
            passed_checks=pas,
            total_checks=tot,
        )
        total_passed += pas
        total_checks += tot

    overall = round((total_passed / total_checks) * 100.0, 2) if total_checks else 100.0
    return issues, dimensions, overall


def validate_cdif(
    data: CdifBaseModel | dict[str, Any] | Graph | str | Path,
    *,
    profile: str | None = None,
    rdf_format: str | None = None,
    strict: bool = False,
    include_profile: bool = True,
    max_issues: int = 200,
    min_severity: ValidationSeverity | str = ValidationSeverity.WARNING,
) -> ValidationReport:
    """Validate a CDIF 2.0 metadata artifact and return a unified ``ValidationReport``.

    Accepts an in-memory ``CdifBaseModel``, JSON-LD ``dict``, ``rdflib.Graph``,
    serialized string, or ``Path``.
    """
    t0 = time.perf_counter()
    issues: list[ValidationIssue] = []
    engines_run: list[str] = ["pydantic"]
    model: CdifBaseModel | None = None
    raw_dict: dict[str, Any] | None = None

    try:
        if isinstance(data, CdifBaseModel):
            model = data
        elif isinstance(data, Graph):
            engines_run.append("rdflib")
            model = load_cdif(data.serialize(format="json-ld"), profile=profile, rdf_format="json-ld")
        elif isinstance(data, dict):
            raw_dict = data
            issues.extend(_check_jsonld_structure(raw_dict))
            model = load_cdif(raw_dict, profile=profile)
        elif isinstance(data, Path):
            content = data.read_text(encoding="utf-8")
            stripped = content.lstrip()
            if stripped.startswith("{"):
                raw_dict = json.loads(content)
                if isinstance(raw_dict, dict):
                    issues.extend(_check_jsonld_structure(raw_dict))
            model = load_cdif(data, profile=profile, rdf_format=rdf_format)
        elif isinstance(data, str):
            stripped = data.lstrip()
            if stripped.startswith("{"):
                parsed = json.loads(data)
                if isinstance(parsed, dict):
                    raw_dict = parsed
                    issues.extend(_check_jsonld_structure(raw_dict))
                    model = load_cdif(raw_dict, profile=profile)
                else:
                    model = load_cdif(data, profile=profile, rdf_format=rdf_format)
            else:
                model = load_cdif(data, profile=profile, rdf_format=rdf_format)
        else:
            raise ValueError(f"Unsupported CDIF input type: {type(data).__name__}")
    except Exception as exc:
        issues.append(
            ValidationIssue(
                code="cdif.parse_error",
                level=ValidationLevel.SCHEMA,
                severity=ValidationSeverity.ERROR,
                message=str(exc),
                engine="pydantic",
            )
        )

    dimensions: dict[str, DimensionScore] = {}
    score: float | None = None
    detected_keys: list[str] = []
    effective_profile: str | None = profile

    if model is not None:
        detected = detect_profiles(model)
        detected_keys = [p.key for p in detected]
        if effective_profile is None:
            effective_profile = ",".join(detected_keys) if detected_keys else "core"

        if include_profile:
            engines_run.append("cdif-conformance")
            engines_run.append("profile-rule")
            prof_keys = [profile] if profile else detected_keys
            prof_issues, dimensions, score = _evaluate_cdif_profile(model, profile_keys=prof_keys)
            issues.extend(prof_issues)

    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    return ValidationReport.from_issues(
        spec="cdif@2.0",
        profile=effective_profile if include_profile else None,
        issues=issues,
        dimensions=dimensions,
        strict=strict,
        include_profile=include_profile,
        score=score,
        max_issues=max_issues,
        min_severity=min_severity,
        duration_ms=elapsed_ms,
        metadata={
            "engines_run": engines_run,
            "detected_profiles": detected_keys,
            "strict": strict,
        },
    )
