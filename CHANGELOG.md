# Changelog

All notable changes to this project will be documented in this file.

## [0.0.1] - 2026-11-16

- Added `dartfx.cdif.namespaces` with canonical CDIF `rdflib.Namespace` bindings from `CDIF-context-2026.jsonld`.
- Added `CdifBaseModel` extending `dartfx.rdf.pydantic.RdfBaseModel` for dual framed JSON-LD and RDF graph serialization, main-entity subject disambiguation, and `validate_conformance()`.
- Implemented the `dartfx.cdif.codegen` pipeline (`loader`, `resolver`, `emitter`) to generate Pydantic + RDF models from upstream CDIF JSON Schemas, contexts, and SKOS Turtle vocabularies.
- Generated models for `core`, `discovery`, `data_description`, `data_structure`, `provenance`, `manifest`, `codelist`, and `complete` profiles plus `XsdDataType` and `CdifActivityType` enums.
- Added `ProfileRegistry`, `detect_profiles`, `get_profile`, and `load_cdif` for profile lookup, detection, and loading.
- Added the `cdif` Typer CLI (`codegen`, `profiles`, `validate`) and comprehensive test suite covering codegen, models, RDF/JSON-LD round-trips, real-world corpus examples, and CLI commands.
- Generated comprehensive Sphinx documentation (overview, quickstart, models architecture, profiles catalog, code generator, registry/loader, CLI reference, and full autodoc API reference) building cleanly with 0 warnings/errors.
