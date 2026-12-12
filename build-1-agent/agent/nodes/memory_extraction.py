"""
agent/nodes/memory_extraction.py — Extract and persist user preferences to Cosmos DB.

Runs as the final node in the graph (after LLM response is generated, before returning).
Stores preferences directly to Cosmos with semantic deduplication.
No background tasks, no InMemoryStore, no dual-write.

Single LLM call extracts + normalizes facts using Pydantic structured output.
"""

from __future__ import annotations

import logging
import uuid
from datetime import datetime, timezone

from pydantic import BaseModel, Field
from langchain_openai import ChatOpenAI, AzureOpenAIEmbeddings
from langchain_core.messages import HumanMessage, SystemMessage
from azure.cosmos import CosmosClient
import numpy as np

import config
from agent.state import AgentState

logger = logging.getLogger(__name__)


class ExtractedMemory(BaseModel):
    """LLM-validated memory extraction with normalization."""
    should_extract: bool = Field(
        description="Whether this message contains a reusable preference/fact for future sessions"
    )
    raw_text: str | None = Field(
        default=None,
        description="The user's exact words (if should_extract=True)"
    )
    normalized_fact: str | None = Field(
        default=None,
        description="Curated, agent-friendly version for system prompt injection (if should_extract=True)"
    )
    category: str | None = Field(
        default=None,
        description="personal_fact | biz_preference | workflow_style"
    )


_EXTRACTION_PROMPT = """\
Extract ONE reusable user preference or operational fact from this message if it exists.
Also normalize it for use in future conversations.

RULES:
- Extract ONLY if user explicitly stated it in their own words
- ONLY if it helps personalize FUTURE, unrelated conversations
- NOT if it's agent feedback, questions, or metadata about the current conversation
- Include personal facts (name, contact, role, language) and business preferences

NORMALIZATION GUIDANCE:
- Raw: "I always work with the current fiscal year"
  Normalized: "Works with current FY (April-March)"
- Raw: "Show me net prices, not gross"
  Normalized: "Prefers net prices over gross"
- Raw: "I usually prefer month-to-date summaries"
  Normalized: "Prefers MTD (month-to-date) summaries"
- Raw: "I like bulk unit quantities over retail"
  Normalized: "Prefers bulk unit quantities (not retail)"
- Raw: "Filter out cancelled orders from my reports"
  Normalized: "Excludes cancelled orders from reports"
- Raw: "I work primarily with the Delhi region"
  Normalized: "Primary region: Delhi"

Examples to extract + normalize:
✅ Raw: "I prefer to see data by invoice, not aggregated"
   Normalized: "Prefers invoice-level detail (not aggregated)" | category: biz_preference

✅ Raw: "I usually work with the current fiscal year (April-March)"
   Normalized: "Works with current FY (April-March)" | category: workflow_style

✅ Raw: "My name is Kendrick"
   Normalized: "User name: Kendrick" | category: personal_fact

✅ Raw: "I like bulk unit quantities over retail"
   Normalized: "Prefers bulk quantities (not retail)" | category: biz_preference

Examples NOT to extract:
❌ "What are March 2026 sales?" (too specific, one-time query)
❌ "That's wrong" (agent feedback, not preference)
❌ "Can you explain?" (question, not preference)
❌ "Show me scatter plots for this product" (specific to one query)

Always respond with valid JSON: {"should_extract": true/false, "raw_text": "...", "normalized_fact": "...", "category": "..."}
"""


def _get_cosmos_container():
    """Get the user-memories container from Cosmos."""
    try:
        conn_str = config.COSMOS_DB_CONNECTION_STRING
        if not conn_str:
            logger.warning("memory_extraction: COSMOS_DB_CONNECTION_STRING not set")
            return None
        
        client = CosmosClient.from_connection_string(conn_str)
        db = client.get_database_client(config.COSMOS_DB_DATABASE)
        container = db.get_container_client(config.COSMOS_MEMORIES_CONTAINER)
        return container
    except Exception as e:
        logger.exception("memory_extraction: failed to initialize Cosmos container: %s", e)
        return None


def _get_embedding(text: str) -> list[float] | None:
    """Get embedding vector for text using Azure OpenAI text-embedding-3-small.
    
    Uses deployed model: text-embedding-3-small-1
    Computes on-the-fly. Returns None on failure.
    """
    try:
        embeddings = AzureOpenAIEmbeddings(
            model=config.AZURE_OPENAI_EMBEDDINGS_DEPLOYMENT,
            api_version=config.AZURE_OPENAI_API_VERSION,
            azure_endpoint=config.AZURE_OPENAI_ENDPOINT,
            api_key=config.AZURE_OPENAI_API_KEY,
        )
        result = embeddings.embed_query(text)
        return result
    except Exception as e:
        logger.warning("memory_extraction: embedding generation failed: %s", e)
        return None


def _cosine_similarity(vec1: list[float], vec2: list[float]) -> float:
    """Compute cosine similarity between two embedding vectors (0-1)."""
    if not vec1 or not vec2:
        return 0.0
    
    arr1 = np.array(vec1)
    arr2 = np.array(vec2)
    
    dot_product = np.dot(arr1, arr2)
    norm1 = np.linalg.norm(arr1)
    norm2 = np.linalg.norm(arr2)
    
    if norm1 == 0 or norm2 == 0:
        return 0.0
    
    return float(dot_product / (norm1 * norm2))


def memory_extraction_node(state: AgentState) -> dict:
    """Extract and store user preferences to Cosmos.
    
    Final graph node: runs after LLM response generation.
    Single LLM call (with_structured_output) extracts + normalizes 0-1 preference per message.
    Performs semantic deduplication using Azure OpenAI embeddings (text-embedding-3-small).
    
    Side-effect only: modifies Cosmos, returns state unchanged.
    """
    container = _get_cosmos_container()
    if container is None:
        logger.debug("memory_extraction: Cosmos not configured, skipping extraction")
        return state
    
    user_id = (state.get("user_id") or "default_user").strip() or "default_user"
    if user_id == "default_user":
        logger.debug("memory_extraction: default_user session, skipping user-specific memory writes")
        return state
    
    # Get the last user message
    last_user_msg = None
    for msg in reversed(state.get("messages", [])):
        if isinstance(msg, HumanMessage):
            last_user_msg = msg.content
            break
    
    if not last_user_msg:
        logger.debug("memory_extraction: no user message found, skipping")
        return state
    
    # Single LLM call: extract + normalize
    try:
        llm = ChatOpenAI(
            model=config.LLM_MODEL,
            temperature=0,
            base_url=config.OPENAI_BASE_URL,
            api_key=config.OPENAI_API_KEY,
            stream_usage=True,
        )
        
        structured_llm = llm.with_structured_output(ExtractedMemory, method="function_calling")
        
        result: ExtractedMemory = structured_llm.invoke([
            SystemMessage(content=_EXTRACTION_PROMPT),
            HumanMessage(content=last_user_msg),
        ])
        
        if not result.should_extract or not result.normalized_fact:
            logger.debug("memory_extraction: [%s] no preference extracted", user_id)
            return state
        
        # Compute embedding for new fact
        new_embedding = _get_embedding(result.normalized_fact)
        if new_embedding is None:
            logger.warning("memory_extraction: [%s] failed to compute embedding, skipping dedup", user_id)
            new_embedding = []
        
        # Query existing facts for this user
        try:
            existing_docs = list(container.query_items(
                query=(
                    "SELECT * FROM c "
                    "WHERE c.userId = @uid "
                    "AND c.status = 'active' "
                    "AND (NOT IS_DEFINED(c.type) OR c.type != 'lang_pref')"
                ),
                parameters=[{"name": "@uid", "value": user_id}]
            ))
        except Exception as e:
            logger.warning("memory_extraction: [%s] query failed: %s", user_id, e)
            existing_docs = []
        
        # Check for semantic duplicates using embedding-based similarity
        duplicate_found = False
        for doc in existing_docs:
            old_fact = doc.get("fact", "")
            
            # Try embedding-based comparison first
            if new_embedding:
                old_embedding = doc.get("embedding", [])
                if old_embedding:
                    similarity = _cosine_similarity(new_embedding, old_embedding)
                else:
                    # Compute embedding for old fact if not stored
                    old_embedding = _get_embedding(old_fact)
                    if old_embedding:
                        similarity = _cosine_similarity(new_embedding, old_embedding)
                    else:
                        similarity = 0.0
            else:
                similarity = 0.0
            
            logger.info(
                "memory_extraction: [%s] comparing new fact to existing: '%s' vs '%s' (similarity=%.3f)",
                user_id, result.normalized_fact, old_fact, similarity
            )
            
            if similarity > 0.5:
                # Replace old fact with new one
                try:
                    container.delete_item(doc["id"], partition_key=user_id)
                    logger.info(
                        "memory_extraction: [%s] replaced fact (similarity=%.3f): %s → %s",
                        user_id, similarity, old_fact, result.normalized_fact
                    )
                except Exception as e:
                    logger.warning("memory_extraction: [%s] delete failed: %s", user_id, e)
                
                duplicate_found = True
                break
        
        # Store normalized fact with embedding
        memory_doc = {
            "id": f"pref_{uuid.uuid4()}",
            "userId": user_id,
            "fact": result.normalized_fact,
            "category": result.category,
            "raw_text": result.raw_text,
            "embedding": new_embedding,
            "extracted_at": datetime.now(timezone.utc).isoformat(),
            "source_message": last_user_msg[:300],
            "status": "active",
        }
        
        try:
            container.upsert_item(memory_doc)
            action = "replaced" if duplicate_found else "stored"
            logger.info(
                "memory_extraction: [%s] %s preference [%s]: raw='%s' → normalized='%s'",
                user_id, action, result.category, result.raw_text, result.normalized_fact
            )
        except Exception as e:
            logger.warning("memory_extraction: [%s] upsert failed: %s", user_id, e)
    
    except Exception:
        logger.exception("memory_extraction: unexpected error during extraction")
    
    # Always return state unchanged (extraction is side-effect only)
    return state
