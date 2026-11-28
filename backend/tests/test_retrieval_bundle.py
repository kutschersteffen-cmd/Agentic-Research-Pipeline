"""Spec extraction-retrieval-bundle: field query, reranking small pieces, overlap removal (all default off)."""

from __future__ import annotations

import uuid

import numpy as np
import pytest

import arp.extraction.field_graph as fg
from arp.config import Settings, get_settings
from arp.extraction.field_graph import field_evidence
from arp.retrieval import embeddings, rerank
from arp.retrieval.select_evidence import select_relevant_chunks
from arp.schemas.common import DocType, DocumentChunk, SourceDocument
from arp.schemas.datapoints import FieldDataType, FieldDefinition

QUERY = "Scope 1 emissions\nDirect GHG emissions.\nUse the group total."


@pytest.fixture(autouse=True)
def local_scorer(monkeypatch):
    monkeypatch.delenv("ARP_COMPUTE_MODELS_URL", raising=False)
    monkeypatch.setattr(rerank, "_unavailable", False)
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def _recorder(scores=None, fail=False):
    calls: list[tuple[str, list[str]]] = []

    def stub(query, texts):
        calls.append((query, list(texts)))
        if fail:
            raise RuntimeError("no model")
        return [scores(t) for t in texts] if scores else [float(-i) for i in range(len(texts))]

    return stub, calls


def _chunks(spans: list[tuple[int, int]], doc_ids: list[str] | None = None) -> list[DocumentChunk]:
    """Chunk i at spans[i]; chunk i has len(spans) - i hits of `capex`, so BM25 ranks them in list order."""
    tag = uuid.uuid4().hex[:8]
    n = len(spans)
    out = []
    for i, (start, end) in enumerate(spans):
        words = ["capex"] * (n - i) + [f"w{tag}{i}x{j}" for j in range(i)]
        out.append(DocumentChunk(
            chunk_id=f"{tag}-{'ABCDEFGH'[i]}", doc_id=(doc_ids or ["d"] * n)[i], company_id="c",
            doc_type=DocType.ANNUAL_REPORT_10K, text=" ".join(words), char_start=start, char_end=end,
        ))
    return out


def _ids(chunks):
    return [c.chunk_id[-1] for c in chunks]


def test_settings_default_off_and_read_from_env(monkeypatch):
    s = Settings()
    assert (s.retrieval_field_query_enabled, s.rerank_small_pieces_enabled, s.evidence_overlap_removal_enabled) == (False,) * 3
    for name in ("RETRIEVAL_FIELD_QUERY_ENABLED", "RERANK_SMALL_PIECES_ENABLED", "EVIDENCE_OVERLAP_REMOVAL_ENABLED"):
        monkeypatch.setenv(f"ARP_{name}", "true")
    s = Settings()
    assert (s.retrieval_field_query_enabled, s.rerank_small_pieces_enabled, s.evidence_overlap_removal_enabled) == (True,) * 3


@pytest.mark.parametrize(("a", "b", "doc_ids", "expected"), [
    ((120, 200), (100, 200), None, ["A"]),  # 80 of 100 covered: dropped
    ((121, 200), (100, 200), None, ["A", "B"]),  # 79 of 100: kept
    ((100, 200), (100, 200), ["d1", "d2"], ["A", "B"]),  # other document
    ((0, 100), (0, 400), None, ["A", "B"]),  # share of the lower-ranked passage: 25 %
])
def test_overlap_rule(a, b, doc_ids, expected):
    chunks = _chunks([a, b], doc_ids)
    assert _ids(select_relevant_chunks(chunks, ["capex"], require_hit=False, max_chunks=12)) == ["A", "B"]
    assert _ids(select_relevant_chunks(chunks, ["capex"], require_hit=False, max_chunks=12, drop_overlaps=True)) == expected


def test_overlap_cut_after_drop_and_near_misses_from_kept():
    chunks = _chunks([(0, 100), (5, 100), (200, 300), (400, 500), (600, 700)])
    explain: dict = {}
    got = select_relevant_chunks(chunks, ["capex"], require_hit=False, max_chunks=3, drop_overlaps=True, explain=explain)
    assert _ids(got) == ["A", "C", "D"]
    assert [cid[-1] for cid in explain["near_misses"]] == ["E"]
    chunks = _chunks([(0, 100), (10, 50), (20, 90)])
    assert _ids(select_relevant_chunks(chunks, ["capex"], require_hit=False, max_chunks=3, drop_overlaps=True)) == ["A"]


def test_overlap_runs_on_reranked_pool_and_on_retrieval_order_when_rerank_fails(monkeypatch):
    chunks = _chunks([(0, 100), (0, 90), (200, 300)])  # B covers 90 % of A, C overlaps neither
    order = {chunks[1].text: 3.0, chunks[0].text: 2.0, chunks[2].text: 1.0}
    stub, _ = _recorder(scores=order.__getitem__)
    monkeypatch.setattr(rerank, "_score", stub)
    kw = dict(require_hit=False, max_chunks=2, rerank_candidates=3, drop_overlaps=True)
    assert _ids(select_relevant_chunks(chunks, ["capex"], **kw)) == ["B", "C"]
    chunks = _chunks([(0, 100), (5, 95), (200, 300)])  # B 90 % covered by A
    monkeypatch.setattr(rerank, "_score", _recorder(fail=True)[0])
    assert _ids(select_relevant_chunks(chunks, ["capex"], **kw)) == ["A", "C"]


def test_overlap_does_nothing_without_query_terms():
    chunks = _chunks([(0, 100), (0, 100)])
    assert _ids(select_relevant_chunks(chunks, [], max_chunks=12, drop_overlaps=True)) == ["A", "B"]


def test_dense_query_goes_to_reranker_and_embedder_not_bm25(monkeypatch):
    chunks = _chunks([(0, 100), (200, 300)])
    stub, calls = _recorder()
    monkeypatch.setattr(rerank, "_score", stub)
    embedded: list[list[str]] = []
    monkeypatch.setattr(embeddings, "embed_texts", lambda ts: embedded.append(list(ts)) or np.ones((len(ts), 4), dtype=np.float32))

    class Store:
        def __init__(self):
            self.d: dict = {}

        def lookup_embeddings(self, ids, model):
            return {i: self.d[(model, i)] for i in ids if (model, i) in self.d}

        def store_embeddings(self, vectors, model):
            self.d.update({(model, k): v for k, v in vectors.items()})

    explain: dict = {}
    select_relevant_chunks(chunks, ["capex"], require_hit=False, rerank_candidates=40, hybrid_retrieval_enabled=True,
                           content_store=Store(), dense_query=QUERY, explain=explain)
    assert calls and all(q == QUERY for q, _ in calls)
    assert [QUERY] in embedded
    plain: dict = {}
    select_relevant_chunks(chunks, ["capex"], require_hit=False, explain=plain)
    assert {k: v["bm25"] for k, v in explain["scores"].items()} == {k: v["bm25"] for k, v in plain["scores"].items()}


def test_rerank_pieces_scores_best_piece_cut_to_limit_and_returns_parents(monkeypatch):
    tag = uuid.uuid4().hex[:8]

    def chunk(name, start, end, text, table=None):
        return DocumentChunk(chunk_id=f"{tag}-{name}", doc_id="d", company_id="c", doc_type=DocType.ANNUAL_REPORT_10K,
                             text=text, char_start=start, char_end=end, table_id=table)

    sec = chunk("S", 0, 2000, "section " * 250)
    p1, p2 = chunk("P1", 0, 800, "capex " + "a " * 300), chunk("P2", 800, 1600, "capex capex " + "b " * 300)
    t1, t2 = chunk("T1", 3000, 3500, "capex twin"), chunk("T2", 3000, 3500, "capex twin")
    sec2 = chunk("S2", 3000, 4000, "other " * 200)
    table = chunk("TB", 5000, 6500, "capex table " + "x" * 1488, table="t")
    parents = {p1.chunk_id: sec, p2.chunk_id: sec, t2.chunk_id: sec2, t1.chunk_id: sec2, table.chunk_id: table}
    stub, calls = _recorder(scores=lambda t: float(len(t) % 97))
    monkeypatch.setattr(rerank, "_score", stub)
    got = select_relevant_chunks([p1, p2, t2, t1, table], ["capex"], rerank_candidates=40, max_chunks=12,
                                 parents=parents, rerank_pieces=800)
    (query, texts), = calls
    assert query == "capex" and len(texts) == 3 and all(len(t) <= 800 for t in texts)
    assert p2.text[:800] in texts and t1.text in texts and table.text[:800] in texts
    assert {c.chunk_id for c in got} == {sec.chunk_id, sec2.chunk_id, table.chunk_id}
    calls.clear()
    select_relevant_chunks([p1, p2, t2, t1, table], ["capex"], rerank_candidates=40, max_chunks=12, parents=parents)
    assert sorted(calls[0][1]) == sorted([sec.text, sec2.text, table.text])  # off: whole parents, as before


def _field(**kw) -> FieldDefinition:
    return FieldDefinition(**{"field_id": "f", "name": "Scope 1 emissions", "description": " Direct GHG emissions. ",
                              "data_type": FieldDataType.NUMBER, "extraction_instructions": "Use the group total.",
                              "seed_keywords": ["scope 1"], **kw})


def _report() -> list[SourceDocument]:
    body = "".join(f"# Part {i}\n" + f"Our scope 1 figure {i} is listed here. " * (20 + i) + "\n" for i in range(4))
    return [SourceDocument(doc_id=f"d-{uuid.uuid4().hex[:8]}", company_id="c", doc_type=DocType.ANNUAL_REPORT_10K,
                           title="Report", full_text=body)]


def test_field_evidence_switches(monkeypatch):
    docs = _report()
    base = dict(hybrid_retrieval_enabled=False, rerank_enabled=True, retrieval_backend="bm25")
    stub, calls = _recorder()
    monkeypatch.setattr(rerank, "_score", stub)
    off = field_evidence(_field(), docs, Settings(**base))
    off_calls = list(calls)
    calls.clear()
    field_evidence(_field(), docs, Settings(**base, retrieval_field_query_enabled=True))
    assert off and calls and all(q == QUERY for q, _ in calls) and all(q != QUERY for q, _ in off_calls)
    calls.clear()
    field_evidence(_field(name="", description=" ", extraction_instructions=""), docs,
                   Settings(**base, retrieval_field_query_enabled=True))
    assert [q for q, _ in calls] == [q for q, _ in off_calls]  # empty field query: keyword query as before
    calls.clear()
    field_evidence(_field(), docs, Settings(**base, rerank_small_pieces_enabled=True, small_chunk_chars=800))
    assert calls and all(len(t) <= 800 for _, ts in calls for t in ts)
    calls.clear()
    assert field_evidence(_field(seed_keywords=[]), docs, Settings(**base, retrieval_field_query_enabled=True)) is not None
    assert not calls


def test_field_evidence_drops_overlap_with_switch(monkeypatch):
    text = "capex capex capex plant spend. " * 6
    doc = SourceDocument(doc_id=f"d-{uuid.uuid4().hex[:8]}", company_id="c", doc_type=DocType.ANNUAL_REPORT_10K,
                         title="Report", full_text=text)
    field = _field(seed_keywords=["capex"])
    base = dict(hybrid_retrieval_enabled=False, rerank_enabled=False, small_to_big_enabled=False)
    a = DocumentChunk(chunk_id=f"{doc.doc_id}-a", doc_id=doc.doc_id, company_id="c", doc_type=doc.doc_type,
                      text="capex capex capex", char_start=0, char_end=100)
    b = DocumentChunk(chunk_id=f"{doc.doc_id}-b", doc_id=doc.doc_id, company_id="c", doc_type=doc.doc_type,
                      text="capex plant", char_start=10, char_end=100)
    monkeypatch.setattr(fg, "chunk_document", lambda d, keywords=None: [a, b])
    assert [c.chunk_id for c in field_evidence(field, [doc], Settings(**base))] == [a.chunk_id, b.chunk_id]
    on = field_evidence(field, [doc], Settings(**base, evidence_overlap_removal_enabled=True))
    assert [c.chunk_id for c in on] == [a.chunk_id]
