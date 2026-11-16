import logging
import uuid
from functools import lru_cache

from fastembed import SparseTextEmbedding
from langchain_core.documents import Document as LCDocument
from langchain_nvidia_ai_endpoints import NVIDIAEmbeddings
from qdrant_client import QdrantClient, models

from app.config import settings

logger = logging.getLogger(__name__)

DENSE = "dense"    # named vector names inside the collection
SPARSE = "sparse"


# ---------- factories ----------

@lru_cache
def get_embeddings() -> NVIDIAEmbeddings:
    return NVIDIAEmbeddings(model=settings.embedding_model)


@lru_cache
def get_sparse_model() -> SparseTextEmbedding:
    # BM25 runs locally via fastembed (no API call)
    return SparseTextEmbedding(model_name=settings.sparse_model)


@lru_cache
def get_client() -> QdrantClient:
    client = QdrantClient(
        url=settings.qdrant_url,
        api_key=settings.qdrant_api_key or None,
    )
    _ensure_collection(client)
    return client


def _ensure_collection(client: QdrantClient) -> None:
    name = settings.qdrant_collection
    if client.collection_exists(name):
        return
    dim = len(get_embeddings().embed_query("dimension probe"))
    logger.info("Creating Qdrant collection %s (dense dim=%d)", name, dim)
    client.create_collection(
        collection_name=name,
        vectors_config={
            DENSE: models.VectorParams(size=dim, distance=models.Distance.COSINE)
        },
        sparse_vectors_config={
            # IDF modifier is required for BM25 so Qdrant applies IDF at query time
            SPARSE: models.SparseVectorParams(modifier=models.Modifier.IDF)
        },
    )
    # keyword index makes the document_id filter fast
    client.create_payload_index(
        name, field_name="document_id", field_schema=models.PayloadSchemaType.KEYWORD
    )


# ---------- embedding helpers ----------

def _sparse_docs(texts: list[str]) -> list[models.SparseVector]:
    return [
        models.SparseVector(indices=e.indices.tolist(), values=e.values.tolist())
        for e in get_sparse_model().embed(texts)
    ]


def _sparse_query(query: str) -> models.SparseVector:
    e = next(iter(get_sparse_model().query_embed(query)))
    return models.SparseVector(indices=e.indices.tolist(), values=e.values.tolist())


def _point_id(chunk_id: str) -> str:
    # Qdrant ids must be uuid or int, so derive a deterministic uuid from "{doc_id}:{index}"
    return str(uuid.uuid5(uuid.NAMESPACE_URL, chunk_id))


# ---------- write path ----------

def add_chunks(chunks: list[LCDocument], ids: list[str]) -> None:
    logger.info("Adding %d chunks to Qdrant", len(chunks))
    texts = [c.page_content for c in chunks]
    dense = get_embeddings().embed_documents(texts)
    sparse = _sparse_docs(texts)

    points = [
        models.PointStruct(
            id=_point_id(chunk_id),
            vector={DENSE: d, SPARSE: s},
            payload={"text": chunk.page_content, "chunk_id": chunk_id, **chunk.metadata},
        )
        for chunk_id, chunk, d, s in zip(ids, chunks, dense, sparse)
    ]
    get_client().upsert(settings.qdrant_collection, points=points, wait=True)


def delete_document_chunks(document_id: str) -> None:
    logger.info("Deleting Qdrant chunks for document_id=%s", document_id)
    get_client().delete(
        settings.qdrant_collection,
        points_selector=models.FilterSelector(
            filter=models.Filter(
                must=[models.FieldCondition(
                    key="document_id", match=models.MatchValue(value=document_id)
                )]
            )
        ),
        wait=True,
    )


def count() -> int:
    return get_client().count(settings.qdrant_collection, exact=True).count


# ---------- filters ----------

def _build_filter(document_id, document_ids) -> models.Filter | None:
    if document_id:
        cond = models.FieldCondition(
            key="document_id", match=models.MatchValue(value=document_id)
        )
    elif document_ids is not None:
        cond = models.FieldCondition(
            key="document_id", match=models.MatchAny(any=list(document_ids))
        )
    else:
        return None
    return models.Filter(must=[cond])


def _format(points) -> list[dict]:
    return [
        {
            "text": p.payload.get("text"),
            "document_id": p.payload.get("document_id"),
            "title": p.payload.get("title"),
            "page": p.payload.get("page"),
            "score": p.score,  # HIGHER = better here (Chroma was distance, lower = better)
        }
        for p in points
    ]


# ---------- search: three separate strategies ----------

def dense_search(query, k=None, document_id=None, document_ids=None) -> list[dict]:
    k = k or settings.retrieval_k
    if document_ids is not None and not document_id and not document_ids:
        return []
    res = get_client().query_points(
        settings.qdrant_collection,
        query=get_embeddings().embed_query(query),
        using=DENSE,
        query_filter=_build_filter(document_id, document_ids),
        limit=k,
        with_payload=True,
    )
    return _format(res.points)


def sparse_search(query, k=None, document_id=None, document_ids=None) -> list[dict]:
    k = k or settings.retrieval_k
    if document_ids is not None and not document_id and not document_ids:
        return []
    res = get_client().query_points(
        settings.qdrant_collection,
        query=_sparse_query(query),
        using=SPARSE,
        query_filter=_build_filter(document_id, document_ids),
        limit=k,
        with_payload=True,
    )
    return _format(res.points)


def hybrid_search(
    query, k=None, document_id=None, document_ids=None, prefetch_limit: int = 20
) -> list[dict]:
    # Runs dense + sparse in one request, fuses with Reciprocal Rank Fusion.
    k = k or settings.retrieval_k
    if document_ids is not None and not document_id and not document_ids:
        return []
    flt = _build_filter(document_id, document_ids)
    res = get_client().query_points(
        settings.qdrant_collection,
        prefetch=[
            # the filter must be repeated inside each prefetch
            models.Prefetch(
                query=get_embeddings().embed_query(query),
                using=DENSE, filter=flt, limit=prefetch_limit,
            ),
            models.Prefetch(
                query=_sparse_query(query),
                using=SPARSE, filter=flt, limit=prefetch_limit,
            ),
        ],
        query=models.FusionQuery(fusion=models.Fusion.RRF),
        limit=k,
        with_payload=True,
    )
    return _format(res.points)


# ---------- default entry point (agent tools keep calling this) ----------

_MODES = {"dense": dense_search, "sparse": sparse_search, "hybrid": hybrid_search}


def search(query, k=None, document_id=None, document_ids=None, mode: str | None = None):
    fn = _MODES[mode or settings.search_mode]
    return fn(query, k=k, document_id=document_id, document_ids=document_ids)