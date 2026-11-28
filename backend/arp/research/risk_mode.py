"""Risk mode for theme runs (theme-risk-mode slice 2): a risk theme from a topic and search terms, and one
RiskAssessment per company. `POST /api/themes/risk-runs` (Theme Radar 21c) starts it."""

from __future__ import annotations

import re

from arp import grounding
from arp.config import Settings
from arp.llm.base import LLMClient, LLMUsage
from arp.risk_view.mitigations import MITIGATION_SYSTEM, MitigationQuotes, mitigation_prompt
from arp.risk_view.section import find_risk_section
from arp.schemas.common import CompanyRef, SourceDocument
from arp.schemas.thematic import (
    ActivityDefinition,
    ActivityTier,
    CompanyMatch,
    MatchVerdict,
    RiskAssessment,
    RiskDisclosure,
    ThemeDefinition,
)
from arp.storage.run_store import RunStore

_CHANNELS = [
    ("risk_operations", "Operations",
     "The company's own sites or processes depend on resources or conditions that {t} affects, so {t} could disrupt "
     "them, raise their cost or restrict them.",
     "Generic lists of climate or natural hazards that do not tie {t} to the company's own sites; risks only to "
     "customers or the wider economy."),
    ("risk_supply_chain", "Supply chain",
     "Key suppliers, inputs or raw materials the company relies on are exposed to {t}.",
     "Suppliers named without any link to {t}; the company's own sites (see Operations)."),
    ("risk_regulation", "Regulation",
     "Rules, permits, licences, quotas or prices tied to {t} restrict the company's activities or raise their cost.",
     "General compliance statements that do not name rules tied to {t}."),
]


def _clean(terms: list[str]) -> list[str]:
    out: list[str] = []
    for term in (t.strip() for t in terms):
        if term and term.lower() not in {o.lower() for o in out}:
            out.append(term)
    return out


def build_risk_theme(topic: str, search_terms: list[str], exposure_terms: list[str] | None = None) -> ThemeDefinition:
    topic = topic.strip()
    if not topic:
        raise ValueError("Provide a topic.")
    terms = _clean(search_terms)
    if not terms:
        raise ValueError("Provide at least one search term.")
    seeds = terms + [t for t in _clean(exposure_terms or []) if t.lower() not in {s.lower() for s in terms}]
    return ThemeDefinition(
        kind="risk", name=topic, description=f"Companies exposed to {topic}.", risk_terms=terms,
        activities=[
            ActivityDefinition(activity_id=aid, name=name, in_scope_description=ins.format(t=topic),
                               out_of_scope_description=outs.format(t=topic), seed_keywords=list(seeds),
                               tier=ActivityTier.CORE)
            for aid, name, ins, outs in _CHANNELS
        ],
    )


def create_risk_theme_run(topic: str, search_terms: list[str], companies: list[CompanyRef],
                          settings: Settings, run_store: RunStore) -> str:
    from arp.research.pipeline import create_theme_run  # pipeline imports this module

    theme = build_risk_theme(topic, search_terms)
    run_id = create_theme_run(theme, companies, settings, run_store)
    manifest = run_store.load_manifest(run_id)
    manifest.params.update(mode="risk", topic=theme.name, search_terms=theme.risk_terms)
    run_store.save_manifest(manifest)
    return run_id


async def assess_risk(theme: ThemeDefinition, documents: list[SourceDocument], matches: list[CompanyMatch],
                      llm: LLMClient) -> tuple[RiskAssessment, list[LLMUsage]]:
    base = {"company_id": matches[0].company_id, "name": matches[0].name}
    if not documents:
        return RiskAssessment(**base, label="not_assessed", channels=[], disclosure=None, mitigation=None), []
    included = {m.activity_id for m in matches if m.verdict == MatchVerdict.INCLUDE}
    channels = [a.name for a in theme.activities if a.activity_id in included]

    disclosure, body = None, ""
    for doc in documents:
        text = doc.full_text
        section = find_risk_section(text)
        start, end = section or (0, len(text))
        hits = [(m.start(), term) for term in theme.risk_terms
                if (m := re.compile(rf"\b{re.escape(term)}s?\b", re.I).search(text, start, end))]
        if hits:
            at, term = min(hits, key=lambda h: h[0])
            line_start = text.rfind("\n", 0, at) + 1
            line_end = text.find("\n", at)
            line = text[line_start:line_end if line_end != -1 else len(text)]
            disclosure = RiskDisclosure(
                term=term, quote=line.strip()[:400], doc_id=doc.doc_id,
                page=grounding._page_for_offset(doc.page_breaks, at),
                where="risk_section" if section else "document",
            )
            body = text[line_start:min(line_start + 3000, end)]
            break

    label = "not_exposed" if not channels else "exposed_disclosed" if disclosure else "exposed_undisclosed"
    if label != "exposed_disclosed":
        return RiskAssessment(**base, label=label, channels=channels, disclosure=disclosure, mitigation=None), []
    result, usage = await llm.complete_structured(
        system=MITIGATION_SYSTEM, prompt=mitigation_prompt(disclosure.quote, body), output_model=MitigationQuotes)
    quotes = [q for q in result.quotes if grounding.is_grounded(q, body)]
    return RiskAssessment(**base, label=label, channels=channels, disclosure=disclosure,
                          mitigation="stated" if quotes else "none_stated", mitigation_quotes=quotes), [usage]
