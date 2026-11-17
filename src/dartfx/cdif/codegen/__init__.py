"""Code generator transforming CDIF profile schemas and vocabularies into ``dartfx-rdf`` models."""

from __future__ import annotations

from pathlib import Path

from dartfx.cdif.codegen.config import (
    PROFILE_SPECS,
    PROFILE_SPECS_BY_KEY,
    ProfileSpec,
    default_models_output_dir,
    resolve_cdif_root,
)
from dartfx.cdif.codegen.emitter import emit_modules, render_module
from dartfx.cdif.codegen.loader import LoadedArtifacts, load_artifacts
from dartfx.cdif.codegen.resolver import resolve_modules


def generate_all(
    cdif_root: Path | str | None = None,
    output_dir: Path | str | None = None,
) -> list[Path]:
    """Load upstream CDIF profile definitions and generate Python model modules.

    Parameters
    ----------
    cdif_root:
        Path to the local ``git-cdif`` directory. Defaults to ``resolve_cdif_root()``.
    output_dir:
        Destination directory for generated modules. Defaults to ``src/dartfx/cdif/models``.

    Returns
    -------
    list[Path]
        Paths of all generated Python files.
    """
    resolved_root = resolve_cdif_root(cdif_root)
    target_dir = Path(output_dir).expanduser().resolve() if output_dir is not None else default_models_output_dir()
    artifacts = load_artifacts(resolved_root)
    modules = resolve_modules(artifacts)
    return emit_modules(modules, target_dir)


__all__ = [
    "PROFILE_SPECS",
    "PROFILE_SPECS_BY_KEY",
    "LoadedArtifacts",
    "ProfileSpec",
    "default_models_output_dir",
    "emit_modules",
    "generate_all",
    "load_artifacts",
    "render_module",
    "resolve_cdif_root",
    "resolve_modules",
]
