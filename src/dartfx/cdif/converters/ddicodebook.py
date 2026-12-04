"""Convert canonical DDI-Codebook metadata (or ``codeBookType``) into CDIF 2.0 profiles."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from typing import Any

from dartfx.cdif.models import CdifDataDescriptionDataset, CdifDiscoveryDataset, XsdDataType
from dartfx.cdif.models.common import (
    Action,
    AdditionalProperty,
    CatalogRecord,
    Category,
    CategoryStatistics,
    CdifInstanceVariable,
    ContactPoint,
    DataCatalog,
    DataDownload,
    DefinedTerm,
    EntryPoint,
    GeoShape,
    Identifier,
    LinkRole,
    MonetaryGrant,
    ObjectReference,
    Organization,
    Place,
    Reference,
    Role,
    Statistics,
    StatisticsCollection,
    WebAPI,
)
from dartfx.cdif.serialization import (
    CDIF_CORE_PROFILE_URI,
    CDIF_DATA_DESCRIPTION_PROFILE_URI,
    CDIF_DISCOVERY_PROFILE_URI,
    typed_model,
)

_TYPE_MAP: dict[str, XsdDataType] = {
    "integer": XsdDataType.INTEGER,
    "int": XsdDataType.INTEGER,
    "decimal": XsdDataType.DECIMAL,
    "float": XsdDataType.DECIMAL,
    "numeric": XsdDataType.DECIMAL,
    "double": XsdDataType.DOUBLE,
    "boolean": XsdDataType.BOOLEAN,
    "bool": XsdDataType.BOOLEAN,
    "date": XsdDataType.DATE,
    "datetime": XsdDataType.DATE_TIME,
    "string": XsdDataType.STRING,
    "character": XsdDataType.STRING,
}

_STAT_NAME_MAP: dict[str, str] = {
    "vald": "validCount",
    "invd": "invalidCount",
    "min": "min",
    "max": "max",
    "mean": "mean",
    "stdev": "standardDeviation",
    "medn": "median",
    "mode": "mode",
    "count": "count",
}


def _attr(obj: Any, name: str, default: Any = None) -> Any:
    if isinstance(obj, Mapping):
        return obj.get(name, default)
    return getattr(obj, name, default)


def _coerce_metadata(source: Any) -> Any:
    if hasattr(source, "extract_metadata") and callable(source.extract_metadata):
        return source.extract_metadata()
    return source


def _dedupe_strings(values: Sequence[str | None]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for item in values:
        if not item:
            continue
        cleaned = str(item).strip()
        if cleaned and cleaned not in seen:
            seen.add(cleaned)
            out.append(cleaned)
    return out


def _allocate_variables(
    files: list[Any],
    variables: list[Any],
    selected_files: list[str] | None,
    max_variables: int | None,
) -> tuple[list[Any], list[Any], dict[str, Any]]:
    """Filter files and apply water-filling per-file variable budgeting."""
    if selected_files:
        wanted = {t.strip() for t in selected_files if t and t.strip()}
        matched_files = [f for f in files if _attr(f, "id") in wanted or (_attr(f, "name") in wanted)]
        if not matched_files:
            avail = ", ".join(str(_attr(f, "id")) for f in files) or "(none)"
            raise ValueError(f"Requested file(s) {sorted(wanted)} not found. Available files: {avail}")
        matched_ids = {_attr(f, "id") for f in matched_files}
        filtered_vars = [v for v in variables if any(fid in matched_ids for fid in (_attr(v, "file_ids") or []))]
    else:
        matched_files = list(files)
        filtered_vars = list(variables)

    total_vars = len(filtered_vars)
    file_ids = [str(_attr(f, "id")) for f in matched_files]
    buckets: dict[str, list[Any]] = {fid: [] for fid in file_ids}
    unassigned: list[Any] = []
    for var in filtered_vars:
        assigned = next((fid for fid in (_attr(var, "file_ids") or []) if fid in buckets), None)
        if assigned is not None:
            buckets[assigned].append(var)
        else:
            unassigned.append(var)

    if max_variables is None or total_vars <= max_variables:
        per_file = {fid: (len(vlist), len(vlist)) for fid, vlist in buckets.items()}
        return (
            matched_files,
            filtered_vars,
            {
                "total_variables": total_vars,
                "included_variables": total_vars,
                "truncated": False,
                "max_variables": max_variables,
                "per_file": per_file,
            },
        )

    non_empty = [fid for fid in file_ids if buckets[fid]]
    allocations: dict[str, int] = dict.fromkeys(file_ids, 0)
    if non_empty:
        budget = max(0, max_variables)
        active = list(non_empty)
        while active and budget > 0:
            share = budget // len(active)
            if share == 0:
                for fid in active:
                    if budget == 0:
                        break
                    if allocations[fid] < len(buckets[fid]):
                        allocations[fid] += 1
                        budget -= 1
                break
            next_active: list[str] = []
            spent = 0
            for fid in active:
                cap = len(buckets[fid]) - allocations[fid]
                take = min(share, cap)
                allocations[fid] += take
                spent += take
                if allocations[fid] < len(buckets[fid]):
                    next_active.append(fid)
            budget -= spent
            active = next_active

    selected_vars: list[Any] = []
    for fid in file_ids:
        take = allocations[fid]
        if take > 0:
            selected_vars.extend(buckets[fid][:take])
    if not file_ids and unassigned:
        selected_vars = unassigned[:max_variables]

    per_file = {fid: (allocations[fid], len(buckets[fid])) for fid in file_ids}
    return (
        matched_files,
        selected_vars,
        {
            "total_variables": total_vars,
            "included_variables": len(selected_vars),
            "truncated": len(selected_vars) < total_vars,
            "max_variables": max_variables,
            "per_file": per_file,
        },
    )


class DdiCodebookCdifConverter:
    """Converter mapping canonical DDI-Codebook metadata (``CodebookMetadata``) to CDIF 2.0 models."""

    def __init__(self) -> None:
        self.last_allocation_stats: dict[str, Any] = {}

    def _build_agents(self, agents: list[Any]) -> list[Organization]:
        out: list[Organization] = []
        seen: set[str] = set()
        for ag in agents:
            name = _attr(ag, "name")
            if not name or name in seen:
                continue
            seen.add(name)
            ror = _attr(ag, "ror")
            uri = _attr(ag, "uri")
            identifier = f"https://ror.org/{ror}" if ror else (str(uri) if uri else None)
            out.append(
                typed_model(
                    Organization(
                        id=identifier,
                        name=name,
                        identifier=identifier,
                        same_as=str(uri) if uri else None,
                    )
                )
            )
        return out

    def _build_common_kwargs(self, meta: Any, profile_uris: list[str]) -> tuple[dict[str, Any], str]:
        ds_id = _attr(meta, "id") or "dataset"
        landing_page = (
            _attr(meta, "landing_page") or _attr(meta, "ddi_url") or _attr(meta, "json_url") or f"urn:ddi:{ds_id}"
        )
        title = _attr(meta, "title") or ds_id
        date_modified = (
            _attr(meta, "date_modified")
            or _attr(meta, "date_published")
            or _attr(meta, "date_created")
            or datetime.now(UTC).isoformat()
        )
        date_published = _attr(meta, "date_published")

        # Identifiers
        primary_ident = typed_model(
            Identifier(
                property_id="ddi:idno" if _attr(meta, "ddi_url") else "identifier",
                value=str(ds_id),
                url=landing_page if str(landing_page).startswith(("http://", "https://")) else None,
            )
        )
        same_as_vals: list[str] = []
        if doi := _attr(meta, "doi"):
            same_as_vals.append(f"https://doi.org/{doi}")
        for ident in _attr(meta, "identifiers") or []:
            val = _attr(ident, "value")
            if val and val != ds_id and val not in same_as_vals:
                same_as_vals.append(val)

        # Provider / Publisher / Creator / Contributor / Funding
        provider_org_meta = _attr(meta, "provider_org")
        provider_list = self._build_agents([provider_org_meta]) if provider_org_meta else []
        if not provider_list and (_attr(meta, "catalog_url") or _attr(meta, "catalog_name")):
            cat_url = _attr(meta, "catalog_url")
            cat_name = _attr(meta, "catalog_name") or cat_url
            provider_list = [typed_model(Organization(id=cat_url, name=cat_name, same_as=cat_url))]

        publisher_list = self._build_agents(
            list(_attr(meta, "distributors") or []) + list(_attr(meta, "producers") or [])
        )
        if not publisher_list:
            publisher_list = list(provider_list)

        creator_list = self._build_agents(list(_attr(meta, "authors") or []))

        contributor_roles: list[Role] = []
        for col in _attr(meta, "data_collectors") or []:
            c_name = _attr(col, "name")
            if c_name:
                contributor_roles.append(
                    typed_model(
                        Role(
                            role_name="DataCollector",
                            contributor=typed_model(Organization(name=c_name)),
                        )
                    )
                )

        funding_list: list[MonetaryGrant] = []
        for fnd in _attr(meta, "funders") or []:
            ag_name = _attr(fnd, "agency")
            if ag_name:
                funding_list.append(
                    typed_model(
                        MonetaryGrant(
                            identifier=_attr(fnd, "grant_number"),
                            funder=typed_model(Organization(name=ag_name)),
                        )
                    )
                )

        # Keywords & Topics
        kw_items: list[DefinedTerm | str] = []
        seen_kw: set[str] = set()
        for kw in list(_attr(meta, "topics") or []) + list(_attr(meta, "keywords") or []):
            val = _attr(kw, "value") or (kw if isinstance(kw, str) else None)
            if not val or val in seen_kw:
                continue
            seen_kw.add(val)
            vocab_uri = _attr(kw, "vocab_uri")
            vocab = _attr(kw, "vocab")
            if vocab_uri or vocab:
                kw_items.append(
                    typed_model(
                        DefinedTerm(
                            name=val,
                            in_defined_term_set=vocab_uri or vocab,
                        )
                    )
                )
            else:
                kw_items.append(val)
        for dom in _attr(meta, "portal_domains") or []:
            if dom and dom not in seen_kw:
                seen_kw.add(dom)
                kw_items.append(typed_model(DefinedTerm(name=dom, about="portal-level value")))

        # Spatial coverage
        places: list[Place] = []
        for nat in _attr(meta, "nations") or []:
            n_name = _attr(nat, "name")
            if n_name:
                places.append(typed_model(Place(name=n_name)))
        for gc in _attr(meta, "geog_cover") or []:
            if gc:
                places.append(typed_model(Place(name=gc)))
        for box in _attr(meta, "geo_bounding_boxes") or []:
            w, e, s, n = _attr(box, "west"), _attr(box, "east"), _attr(box, "south"), _attr(box, "north")
            if None not in (w, e, s, n):
                places.append(typed_model(Place(geo=typed_model(GeoShape(box=f"{s} {w} {n} {e}")))))
        portal_gn = [str(g) for g in (_attr(meta, "portal_geonames") or []) if g]
        if portal_gn:
            places.append(
                typed_model(
                    Place(
                        identifier=portal_gn,
                        description="portal-level value",
                    )
                )
            )

        # Temporal coverage
        temporal_vals: list[str] = []
        for tr in _attr(meta, "temporal_coverage") or []:
            iso = tr.to_iso_interval() if hasattr(tr, "to_iso_interval") else _attr(tr, "start")
            if iso:
                temporal_vals.append(iso)

        # License / conditionsOfAccess (CDIF requires at least one)
        license_val: list[Reference | ObjectReference | str] | None = None
        access_val: str | None = None
        if lic_url := _attr(meta, "license_url"):
            lic_label = _attr(meta, "license") or "Dataset License"
            license_val = [typed_model(Reference(name=lic_label, url=lic_url))]
        elif lic := _attr(meta, "license"):
            license_val = [lic]

        access_parts = _dedupe_strings(
            list(_attr(meta, "access_conditions") or []) + list(_attr(meta, "restrictions") or [])
        )
        if _attr(meta, "data_access_type"):
            access_parts.insert(0, f"Access type: {_attr(meta, 'data_access_type')}")
        if access_parts:
            access_val = " | ".join(access_parts)
        elif not license_val:
            cat_url = _attr(meta, "catalog_url") or landing_page
            access_val = f"Access conditions governed by repository terms at {cat_url}."

        # Distributions & related links
        distributions: list[DataDownload | WebAPI] = []
        if ddi_url := _attr(meta, "ddi_url"):
            distributions.append(
                typed_model(
                    DataDownload(
                        name=f"{title} (DDI-Codebook XML)",
                        content_url=ddi_url,
                        encoding_format=["application/xml"],
                    )
                )
            )
        if json_url := _attr(meta, "json_url"):
            distributions.append(
                typed_model(
                    DataDownload(
                        name=f"{title} (JSON Metadata)",
                        content_url=json_url,
                        encoding_format=["application/json"],
                    )
                )
            )
            distributions.append(
                typed_model(
                    WebAPI(
                        service_type="IHSN NADA REST API",
                        terms_of_service=_attr(meta, "data_access_url") or _attr(meta, "catalog_url") or landing_page,
                        potential_action=[
                            typed_model(
                                Action(
                                    name="Query Study Metadata",
                                    target=typed_model(
                                        EntryPoint(
                                            name="NADA Study JSON Endpoint",
                                            url_template=json_url,
                                            http_method="GET",
                                            content_type="application/json",
                                            encoding_format="application/json",
                                        )
                                    ),
                                )
                            )
                        ],
                    )
                )
            )
        for f in _attr(meta, "files") or []:
            if f_url := _attr(f, "download_url"):
                distributions.append(
                    typed_model(
                        DataDownload(
                            name=_attr(f, "name") or _attr(f, "id"),
                            description=_attr(f, "description"),
                            content_url=f_url,
                            encoding_format=[_attr(f, "media_type")] if _attr(f, "media_type") else None,
                        )
                    )
                )

        related_links: list[LinkRole] = []
        for res in _attr(meta, "external_resources") or []:
            r_url = _attr(res, "url")
            if r_url and str(r_url).startswith(("http://", "https://")):
                related_links.append(
                    typed_model(
                        LinkRole(
                            link_relationship="documentation",
                            target=typed_model(
                                EntryPoint(
                                    name=_attr(res, "title") or _attr(res, "filename") or "Resource",
                                    url_template=str(r_url),
                                )
                            ),
                        )
                    )
                )

        # Methodology
        meth_parts = _dedupe_strings(
            list(_attr(meta, "collection_mode") or [])
            + list(_attr(meta, "time_method") or [])
            + list(_attr(meta, "sampling_procedure") or [])
        )
        measurement_tech = "; ".join(meth_parts) if meth_parts else None

        # ContactPoint & AdditionalProperties
        contacts = _attr(meta, "contacts") or []
        contact_point: ContactPoint | None = None
        if contacts:
            c0 = contacts[0]
            cp_kwargs: dict[str, Any] = {}
            if _attr(c0, "email"):
                cp_kwargs["email"] = _attr(c0, "email")
            if _attr(c0, "name"):
                cp_kwargs["schema:name"] = _attr(c0, "name")
            if cp_kwargs:
                contact_point = typed_model(ContactPoint(**cp_kwargs))

        add_props: list[AdditionalProperty] = []
        if col_id := _attr(meta, "collection_id"):
            add_props.append(typed_model(AdditionalProperty(name="nada:collection", value=col_id)))
        if res_type := _attr(meta, "resource_type"):
            add_props.append(typed_model(AdditionalProperty(name="nada:resourceType", value=res_type)))
        if univ := _attr(meta, "universe"):
            add_props.append(typed_model(AdditionalProperty(name="ddi:universe", value=" ".join(univ))))

        # CatalogRecord (subjectOf)
        cat_url = _attr(meta, "catalog_url") or landing_page
        cat_name = _attr(meta, "catalog_name") or cat_url
        data_catalog = typed_model(DataCatalog(id=cat_url, name=cat_name, url=cat_url))
        conforms_uris = _dedupe_strings([CDIF_CORE_PROFILE_URI, *profile_uris])
        subject_of = typed_model(
            CatalogRecord(
                id=f"{landing_page}#metadata",
                additional_type=[ObjectReference(id="dcat:CatalogRecord")],
                about=ObjectReference(id=landing_page),
                conforms_to=[ObjectReference(id=u) for u in conforms_uris],
                included_in_data_catalog=[data_catalog],
                sd_date_published=date_modified,
            )
        )

        kwargs: dict[str, Any] = {
            "id": landing_page,
            "name": title,
            "description": _attr(meta, "abstract"),
            "identifier": primary_ident,
            "same_as": same_as_vals or None,
            "version": _attr(meta, "version"),
            "in_language": _attr(meta, "language"),
            "date_modified": date_modified,
            "date_published": date_published,
            "license": license_val,
            "conditions_of_access": access_val,
            "url": landing_page,
            "distribution": distributions or None,
            "related_link": related_links or None,
            "measurement_technique": measurement_tech,
            "keywords": kw_items or None,
            "creator": creator_list or None,
            "contributor": contributor_roles or None,
            "publisher": publisher_list or None,
            "provider": provider_list or None,
            "funding": funding_list or None,
            "spatial_coverage": places or None,
            "temporal_coverage": temporal_vals or None,
            "subject_of": subject_of,
        }
        if contact_point:
            kwargs["schema:contactPoint"] = contact_point
        if add_props:
            kwargs["schema:additionalProperty"] = add_props
        return kwargs, landing_page

    def _build_variable_statistics(
        self,
        var: Any,
        include_codes: bool,
        max_codes: int,
    ) -> StatisticsCollection | None:
        stats_list: list[Statistics] = []
        raw_stats = _attr(var, "summary_stats") or {}
        for k, val in raw_stats.items():
            stat_name = _STAT_NAME_MAP.get(k, k)
            stats_list.append(
                typed_model(
                    Statistics(
                        type_of_statistic=stat_name,
                        statistic=[{"@type": "cdi:Statistic", "cdi:value": val}],
                    )
                )
            )

        cats = _attr(var, "categories") or []
        if include_codes and cats:
            cat_stats: list[CategoryStatistics] = []
            for cat in cats[:max_codes]:
                c_val = str(_attr(cat, "value") or "")
                c_lbl = _attr(cat, "label") or c_val
                c_freq = _attr(cat, "frequency")
                stat_payload: dict[str, Any] = {"@type": "cdi:Statistic"}
                if c_freq is not None:
                    stat_payload["cdi:value"] = c_freq
                cat_stats.append(
                    typed_model(
                        CategoryStatistics(
                            for_value=typed_model(Category(name=c_val, display_label=c_lbl)),
                            type_of_statistic="frequency" if c_freq is not None else "code",
                            statistic=[stat_payload] if c_freq is not None else None,
                        )
                    )
                )
            if cat_stats:
                stats_list.append(
                    typed_model(
                        Statistics(
                            type_of_statistic="categoryFrequency",
                            statistic=[{"@type": "cdi:Statistic", "cdi:value": len(cat_stats)}],
                            has_category_statistics=cat_stats,
                        )
                    )
                )

        if not stats_list:
            return None
        return typed_model(StatisticsCollection(has_statistics=stats_list))

    def _build_instance_variable(
        self,
        var: Any,
        landing_page: str,
        include_stats: bool = False,
        include_codes: bool = False,
        max_codes: int = 20,
    ) -> CdifInstanceVariable:
        v_id = _attr(var, "id") or _attr(var, "name") or "var"
        v_name = _attr(var, "name") or v_id
        v_label = _attr(var, "label")
        v_desc = _attr(var, "description") or _attr(var, "question_text")
        phys = _TYPE_MAP.get(str(_attr(var, "data_type") or "string").lower(), XsdDataType.STRING)

        raw_stats = _attr(var, "summary_stats") or {}
        min_val = raw_stats.get("min")
        max_val = raw_stats.get("max")

        stats_coll = (
            self._build_variable_statistics(var, include_codes=include_codes, max_codes=max_codes)
            if include_stats
            else None
        )

        return typed_model(
            CdifInstanceVariable(
                id=f"{landing_page}#var-{v_id}",
                name=v_label or v_name,
                alternate_name=v_name if v_label and v_label != v_name else None,
                description=v_desc,
                physical_data_type=[phys],
                function="weight" if _attr(var, "is_weight") else None,
                min_value=min_val,
                max_value=max_val,
                is_described_by_statistics_collection=stats_coll,
            )
        )

    def build_discovery(
        self,
        source: Any,
        include_variables: bool = True,
        files: list[str] | None = None,
        max_variables: int | None = None,
    ) -> CdifDiscoveryDataset:
        """Build a validated ``CdifDiscoveryDataset`` from DDI-Codebook metadata."""
        meta = _coerce_metadata(source)
        kwargs, landing_page = self._build_common_kwargs(meta, [CDIF_DISCOVERY_PROFILE_URI])

        all_files = list(_attr(meta, "files") or [])
        all_vars = list(_attr(meta, "variables") or [])
        if include_variables and all_vars:
            _, selected_vars, alloc_stats = _allocate_variables(all_files, all_vars, files, max_variables)
            self.last_allocation_stats = alloc_stats
            kwargs["variable_measured"] = [
                self._build_instance_variable(v, landing_page, include_stats=False) for v in selected_vars
            ]
        else:
            self.last_allocation_stats = {
                "total_variables": len(all_vars),
                "included_variables": 0,
                "truncated": False,
                "max_variables": max_variables,
                "per_file": {},
            }

        model = CdifDiscoveryDataset(
            **kwargs,
            jsonld_context=CdifDiscoveryDataset.default_jsonld_context(),
        )
        model.validate_conformance(strict=True)
        return model

    def build_data_description(
        self,
        source: Any,
        include_stats: bool = True,
        include_codes: bool = False,
        max_codes: int = 20,
        files: list[str] | None = None,
        max_variables: int | None = None,
    ) -> CdifDataDescriptionDataset:
        """Build a validated ``CdifDataDescriptionDataset`` from DDI-Codebook metadata."""
        meta = _coerce_metadata(source)
        all_files = list(_attr(meta, "files") or [])
        all_vars = list(_attr(meta, "variables") or [])
        if not all_vars:
            raise ValueError(
                "CDIF Data Description profile requires variable-level metadata (tabular/microdata study)."
            )

        selected_files, selected_vars, alloc_stats = _allocate_variables(all_files, all_vars, files, max_variables)
        self.last_allocation_stats = alloc_stats

        kwargs, landing_page = self._build_common_kwargs(meta, [CDIF_DATA_DESCRIPTION_PROFILE_URI])
        kwargs["variable_measured"] = [
            self._build_instance_variable(
                v,
                landing_page,
                include_stats=include_stats,
                include_codes=include_codes,
                max_codes=max_codes,
            )
            for v in selected_vars
        ]

        if include_stats:
            stats_out: list[Statistics] = []
            total_cases = sum(_attr(f, "case_count") for f in selected_files if _attr(f, "case_count") is not None)
            if total_cases > 0:
                stats_out.append(
                    typed_model(
                        Statistics(
                            type_of_statistic="rowCount",
                            statistic=[{"@type": "cdi:Statistic", "cdi:value": total_cases}],
                        )
                    )
                )
            stats_out.append(
                typed_model(
                    Statistics(
                        type_of_statistic="variableCount",
                        statistic=[{"@type": "cdi:Statistic", "cdi:value": len(all_vars)}],
                    )
                )
            )
            if stats_out:
                kwargs["statistics"] = stats_out

        model = CdifDataDescriptionDataset(
            **kwargs,
            jsonld_context=CdifDataDescriptionDataset.default_jsonld_context(),
        )
        model.validate_conformance(strict=True)
        return model

    def build_combined(
        self,
        source: Any,
        include_variables: bool = True,
        include_stats: bool = True,
        include_codes: bool = False,
        max_codes: int = 20,
        files: list[str] | None = None,
        max_variables: int | None = None,
    ) -> CdifDiscoveryDataset | CdifDataDescriptionDataset:
        """Build combined Discovery + Data Description (or Discovery fallback when no variables exist)."""
        meta = _coerce_metadata(source)
        all_vars = list(_attr(meta, "variables") or [])
        if not all_vars:
            return self.build_discovery(
                meta,
                include_variables=include_variables,
                files=files,
                max_variables=max_variables,
            )

        model = self.build_data_description(
            meta,
            include_stats=include_stats,
            include_codes=include_codes,
            max_codes=max_codes,
            files=files,
            max_variables=max_variables,
        )
        if model.subject_of is not None and not isinstance(model.subject_of, list):
            model.subject_of.conforms_to = [
                ObjectReference(id=CDIF_CORE_PROFILE_URI),
                ObjectReference(id=CDIF_DISCOVERY_PROFILE_URI),
                ObjectReference(id=CDIF_DATA_DESCRIPTION_PROFILE_URI),
            ]
        model.validate_conformance(strict=True)
        return model
