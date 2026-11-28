from arp.config import Settings
from arp.extraction.extractor_agent import format_evidence
from arp.extraction.field_graph import field_evidence
from arp.research.match_graph import match_company_activity
from arp.research.matcher_agents import AdjudicatorOutput
from arp.schemas.common import Citation, CompanyRef, DocType, SourceDocument
from arp.schemas.datapoints import FieldDefinition
from arp.schemas.thematic import ActivityDefinition, AgentOpinion, ExposureEstimate, MatchVerdict

_ACTIVITY = ActivityDefinition(
    name="EV manufacturing",
    in_scope_description="Designs and manufactures battery electric vehicles.",
    out_of_scope_description="ICE-only vehicles.",
    seed_keywords=["battery electric"],
)
_COMPANY = CompanyRef(company_id="c1", name="Acme AG")
_FILLER = "The board met four times during the year to review governance matters. " * 70


def _settings() -> Settings:
    return Settings(anthropic_api_key="unused", hybrid_retrieval_enabled=False, retrieval_backend="bm25", rerank_enabled=False)


def _doc(text: str) -> SourceDocument:
    return SourceDocument(company_id="c1", doc_type=DocType.ANNUAL_REPORT_10K, title="10-K", full_text=text)


def _opinion(citations=()) -> AgentOpinion:
    return AgentOpinion(stance="s", rationale="r", citations=list(citations), exposure_estimate=ExposureEstimate.PURE_PLAY)


def _adjudication(citations=()) -> AdjudicatorOutput:
    return AdjudicatorOutput(
        verdict=MatchVerdict.INCLUDE, exposure_estimate=ExposureEstimate.PURE_PLAY, confidence=0.9,
        adjudicator_rationale="ok", citations=list(citations),
    )


async def _match(docs, llm):
    return (await match_company_activity(
        _COMPANY, _ACTIVITY, documents=docs, documents_by_id={d.doc_id: d for d in docs}, llm=llm, settings=_settings(),
    ))[0]


async def test_evidence_is_recorded_and_the_judge_reads_it(fake_llm):
    doc = _doc("We build battery electric vans for city fleets. " + _FILLER + " Battery electric trucks follow next year.")
    doc.page_breaks = [2000]
    llm = fake_llm({"AgentOpinion": [_opinion(), _opinion()], "AdjudicatorOutput": [_adjudication()]})
    expected = field_evidence(
        FieldDefinition(name=_ACTIVITY.name, description=_ACTIVITY.in_scope_description, data_type="string",
                        extraction_instructions="", seed_keywords=_ACTIVITY.seed_keywords),
        [doc], _settings(),
    )

    match = await _match([doc], llm)

    assert expected
    assert match.evidence_status == "selected"
    assert [e.chunk_id for e in match.evidence] == [c.chunk_id for c in expected]
    assert [e.rank for e in match.evidence] == list(range(1, len(expected) + 1))
    assert match.evidence[0].page == 1
    block = "Evidence:\n" + format_evidence(expected, ("doc_id", "doc_type", "section", "speaker")) + "\n\nAdvocate opinion:\n"
    assert block in llm.prompts[2]


async def test_opinion_citations_ground_only_inside_shown_passages(fake_llm):
    doc = _doc("We build battery electric vans for city fleets. " + _FILLER)
    inside = Citation(doc_id=doc.doc_id, doc_type=doc.doc_type, quote="We build battery electric vans for city fleets.")
    invented = Citation(doc_id=doc.doc_id, doc_type=doc.doc_type, quote="this sentence is not in the document", grounded=True, page=99)
    llm = fake_llm({"AgentOpinion": [_opinion([inside]), _opinion([invented])], "AdjudicatorOutput": [_adjudication([inside])]})

    match = await _match([doc], llm)

    assert match.advocate.citations[0].grounded is True
    assert match.advocate.citations[0].passage_id == match.evidence[0].chunk_id
    assert match.opposing.citations[0].grounded is False
    assert match.opposing.citations[0].page is None
    assert match.citations[0].grounded is True
    assert match.flagged_for_review is False


async def test_evidence_status_tells_no_documents_from_no_passage(fake_llm):
    no_docs = await _match([], fake_llm({}))
    no_hit = await _match([_doc("We sell shoes.")], fake_llm({}))

    assert (no_docs.evidence_status, no_docs.evidence) == ("no_documents", [])
    assert (no_hit.evidence_status, no_hit.evidence) == ("no_matching_chunks", [])


async def test_german_terms_reach_the_matcher(fake_llm):
    activity = _ACTIVITY.model_copy(update={"seed_keywords": ["renewable"]})
    doc = _doc("Wir verkaufen Ökostrom an Haushalte und Gewerbe.")
    llm = fake_llm({"AgentOpinion": [_opinion(), _opinion()], "AdjudicatorOutput": [_adjudication()]})

    match, _ = await match_company_activity(
        _COMPANY, activity, documents=[doc], documents_by_id={doc.doc_id: doc}, llm=llm, settings=_settings(),
    )

    assert match.verdict == MatchVerdict.INCLUDE
