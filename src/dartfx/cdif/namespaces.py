"""RDF namespace definitions and CURIE helpers for CDIF profiles.

Namespaces follow the canonical bindings declared in ``CDIF-context-2026.jsonld``.
"""

from __future__ import annotations

import keyword

from rdflib import DCAT, DCTERMS, FOAF, OWL, PROV, RDF, RDFS, SKOS, XSD, Namespace, URIRef

# Core CDIF namespaces from CDIF-context-2026.jsonld
SCHEMA = Namespace("http://schema.org/")
DQV = Namespace("http://www.w3.org/ns/dqv#")
GEOSPARQL = Namespace("http://www.opengis.net/ont/geosparql#")
SPDX = Namespace("http://spdx.org/rdf/terms#")
TIME = Namespace("http://www.w3.org/2006/time#")
SF = Namespace("http://www.opengis.net/ont/sf#")
CDI = Namespace("http://ddialliance.org/Specification/DDI-CDI/1.0/RDF/")
CDIF = Namespace("https://w3id.org/cdif/")
CSVW = Namespace("http://www.w3.org/ns/csvw#")
BIOS = Namespace("https://bioschemas.org/")

# CDIF controlled vocabulary namespaces
CDIFACT = Namespace("https://w3id.org/cdif/concepts/provenance/activity/")
GSBPM = Namespace("https://w3id.org/cdif/concepts/GSBPM-5.2/activity/")

CDIF_PREFIXES: dict[str, Namespace] = {
    "schema": SCHEMA,
    "dcterms": Namespace(str(DCTERMS)),
    "prov": Namespace(str(PROV)),
    "dqv": DQV,
    "geosparql": GEOSPARQL,
    "spdx": SPDX,
    "time": TIME,
    "sf": SF,
    "cdi": CDI,
    "cdif": CDIF,
    "csvw": CSVW,
    "dcat": Namespace(str(DCAT)),
    "skos": Namespace(str(SKOS)),
    "bios": BIOS,
    "xsd": Namespace(str(XSD)),
    "rdf": Namespace(str(RDF)),
    "rdfs": Namespace(str(RDFS)),
    "owl": Namespace(str(OWL)),
    "foaf": Namespace(str(FOAF)),
}

PREFIX_VAR_NAMES: dict[str, str] = {
    "schema": "SCHEMA",
    "dcterms": "DCTERMS",
    "prov": "PROV",
    "dqv": "DQV",
    "geosparql": "GEOSPARQL",
    "spdx": "SPDX",
    "time": "TIME",
    "sf": "SF",
    "cdi": "CDI",
    "cdif": "CDIF",
    "csvw": "CSVW",
    "dcat": "DCAT",
    "skos": "SKOS",
    "bios": "BIOS",
    "xsd": "XSD",
    "rdf": "RDF",
    "rdfs": "RDFS",
    "owl": "OWL",
    "foaf": "FOAF",
}


def expand_curie(curie: str) -> URIRef:
    """Expand a prefixed CURIE (e.g. ``schema:Dataset``) to a full ``URIRef``."""
    if curie.startswith(("http://", "https://", "urn:")):
        return URIRef(curie)
    if ":" in curie:
        prefix, local = curie.split(":", 1)
        ns = CDIF_PREFIXES.get(prefix)
        if ns is not None:
            return ns[local]
    return URIRef(curie)


def prefix_expr_for_curie(curie: str) -> tuple[str, str] | None:
    """Return ``(prefix_var, Python expr)`` for a CURIE such as ``schema:name``.

    For example, ``schema:name`` yields ``("SCHEMA", "SCHEMA.name")``, while
    ``schema:query-input`` yields ``("SCHEMA", 'SCHEMA["query-input"]')``.
    """
    if ":" not in curie:
        return None
    prefix, local = curie.split(":", 1)
    var_name = PREFIX_VAR_NAMES.get(prefix)
    if var_name is None:
        return None
    if local.isidentifier() and not keyword.iskeyword(local):
        return var_name, f"{var_name}.{local}"
    return var_name, f'{var_name}["{local}"]'


__all__ = [
    "BIOS",
    "CDI",
    "CDIF",
    "CDIFACT",
    "CDIF_PREFIXES",
    "CSVW",
    "DCAT",
    "DCTERMS",
    "DQV",
    "FOAF",
    "GEOSPARQL",
    "GSBPM",
    "OWL",
    "PREFIX_VAR_NAMES",
    "PROV",
    "RDF",
    "RDFS",
    "SCHEMA",
    "SF",
    "SKOS",
    "SPDX",
    "TIME",
    "XSD",
    "expand_curie",
    "prefix_expr_for_curie",
]
