# Changelog

All notable changes to this project will be documented in this file.

## [0.2.1] - 2026-12-19

### Added
- Added `min_severity` filtering support to `validate_cdif()` in `dartfx.cdif.validator`.

## [0.2.0] - 2026-12-12

### Added
- Added `validate_cdif()` in `dartfx.cdif.validator` returning a unified `dartfx.utils.validation.ValidationReport` combining Pydantic hydration (`load_cdif`), JSON-LD structure checks, `validate_conformance()`, and profile QA rules.
- Added `dartfx-utils` and `jsonschema` dependencies.

### Changed
- Updated `cdif validate` CLI to emit unified JSON/Markdown `ValidationReport` output (`--report-format`, `--strict`).

## [0.1.0] - 2026-12-06

- Extracted DDI-Codebook → CDIF crosswalk conversion (`DdiCodebookCdifConverter`) out of `dartfx-cdif` into `dartfx-crosswalk` so `dartfx-cdif` remains a pure CDIF specification toolkit with zero cross-spec dependencies.
- Fixed `CdifInstanceVariable.rdf_type` to include both `schema:PropertyValue` and `cdi:InstanceVariable`, updated `resolver._extract_rdf_types_from_schema()` to handle `contains.anyOf` `@type` constraints (so `PropertyValue` / `VariableMeasured` emits `schema:PropertyValue`), added `schema:description` on `Place`, and synced generated models with upstream `git-cdif` schemas.
- Fixed `dartfx.cdif.codegen.resolver` to traverse `then`/`else` branches in conditional subschemas so `InstrumentProduct` and `SoftwareApplication` are generated and `CdifProvActivity.instrument` / `HowToStep.instrument` accept inline instrument, software, and reagent descriptions in addition to `@id` references (#5).
- Fixed `dartfx.cdif.codegen.resolver` to fall back to `data_description` (and other schemas) for `XsdDataType` when `CDIFCompleteSchema.json` omits it, and to dereference `#/$defs/...` inside `allOf` during property merging (preserving `identifier`, `is_defined_by_variable`, and `semantic` on DDI-CDI component models); synced generated models with upstream `git-cdif` schemas.
- Added CDIF `2.0` profile URI support (`https://w3id.org/cdif/*/2.0`) across `PROFILE_SPECS`, `ProfileRegistry`, and generated profile `cdif_profile_uri` attributes while retaining `1.1` and `1.0` as aliases (#4).
- Fixed `ProfileRegistry.detect()` to honor explicit `schema:subjectOf.dcterms:conformsTo` declarations without appending heuristic guesses, and aligned fallback heuristics with `detect_conformance.py` (#4).
- Updated `CdifBaseModel.validate_conformance()` to validate against the requirements of the profiles declared in `dcterms:conformsTo` rather than the Python container class (avoiding false `Missing required field: schema:variableMeasured` on `CdifCompleteDataset` holding `discovery` + `provenance`) (#4).
- Fixed RDF serialization of plain `str` values in `CdifBaseModel._value_to_node` so text containing colons (e.g., `"access: license"`, `"pod:accessLevel: public"`) stays an RDF `Literal` rather than being coerced into an invalid `URIRef`, while preserving `URIRef`, `ObjectReference`, `{"@id": ...}`, and `@context` terms explicitly typed `"@type": "@id"` as IRIs (#3).
- Fixed RDF serialization of undeclared JSON-LD properties (`model_extra`), additional `@type` values, and JSON-LD dict structures (`{"@id": ...}`, `{"@value": ...}`, `{"@list": [...]}`, `{"@set": [...]}`, nested nodes) in `CdifBaseModel` with `@context` propagation and a `UserWarning` for unresolvable extra keys (#2).
- Fixed typed union deserialization in `CdifBaseModel` (`_resolve_typed_union_fields`) so JSON-LD nodes with `@type` (e.g., `schema:Organization` in `Person | Organization`, `schema:WebAPI` in `DataDownload | WebAPI`, `skos:Concept` in `DefinedTerm | Concept`, and `@id`-only `ObjectReference`s) instantiate the matching model class and emit the correct `rdf:type` in RDF (#1).
- Preserved blank nodes during RDF serialization and deserialization (`_CdifUriGenerator` and `CdifBaseModel.from_rdf_graph`) so nodes without `@id` serialize deterministically as `BNode`s instead of random `urn:uuid:` IRIs and round-trip cleanly (#1).

## [0.0.1] - 2026-11-16

- Added `dartfx.cdif.namespaces` with canonical CDIF `rdflib.Namespace` bindings from `CDIF-context-2026.jsonld`.
- Added `CdifBaseModel` extending `dartfx.rdf.pydantic.RdfBaseModel` for dual framed JSON-LD and RDF graph serialization, main-entity subject disambiguation, and `validate_conformance()`.
- Implemented the `dartfx.cdif.codegen` pipeline (`loader`, `resolver`, `emitter`) to generate Pydantic + RDF models from upstream CDIF JSON Schemas, contexts, and SKOS Turtle vocabularies.
- Generated models for `core`, `discovery`, `data_description`, `data_structure`, `provenance`, `manifest`, `codelist`, and `complete` profiles plus `XsdDataType` and `CdifActivityType` enums.
- Added `ProfileRegistry`, `detect_profiles`, `get_profile`, and `load_cdif` for profile lookup, detection, and loading.
- Added the `cdif` Typer CLI (`codegen`, `profiles`, `validate`) and comprehensive test suite covering codegen, models, RDF/JSON-LD round-trips, real-world corpus examples, and CLI commands.
- Generated comprehensive Sphinx documentation (overview, quickstart, models architecture, profiles catalog, code generator, registry/loader, CLI reference, and full autodoc API reference) building cleanly with 0 warnings/errors.
