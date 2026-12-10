from typing import Any, AsyncGenerator, Dict, List, Optional

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage

from app.rag.citations import build_citations_from_chunks, format_context_for_prompt
from app.rag.vector_store import vector_store_service
from app.services.llm_service import llm_service

RAG_SYSTEM_PROMPT = """You are IntelliDoc AI, an intelligent, accurate document research assistant.
Answer the user's question using ONLY the retrieved document excerpts provided below and the conversation history.
Rules:
1. Cite supporting sources inline using bracketed numbers like [1], [2] that correspond to the numbered context sources.
2. Never fabricate document names, page numbers, numbers, or facts not present in the context.
3. If the retrieved context does not contain enough information to answer the question, state clearly what is missing or unsupported by the uploaded documents.
4. Use clean Markdown formatting (headings, bullet points, tables, or code blocks where helpful)."""


def _build_rag_messages(
    query: str,
    context_text: str,
    chat_history: List[Dict[str, str]],
) -> List[BaseMessage]:
    messages: List[BaseMessage] = [
        SystemMessage(content=f"{RAG_SYSTEM_PROMPT}\n\nRETRIEVED CONTEXT:\n{context_text}")
    ]
    # Keep last 8 turns to stay comfortably within context windows
    for msg in chat_history[-8:]:
        role = msg.get("role")
        content = msg.get("content", "")
        if role == "user":
            messages.append(HumanMessage(content=content))
        elif role == "assistant":
            messages.append(AIMessage(content=content))
    messages.append(HumanMessage(content=query))
    return messages


async def run_traditional_rag(
    query: str,
    user_id: int,
    chat_history: List[Dict[str, str]],
    knowledge_base_id: Optional[int] = None,
    document_ids: Optional[List[int]] = None,
    top_k: int = 5,
    model: Optional[str] = None,
    temperature: float = 0.2,
    max_tokens: int = 2048,
) -> Dict[str, Any]:
    """Execute Traditional RAG: Similarity Retrieval -> Context -> OpenRouter LLM -> Grounded Answer."""
    chunks = vector_store_service.query(
        query_text=query,
        user_id=user_id,
        top_k=top_k,
        knowledge_base_id=knowledge_base_id,
        document_ids=document_ids,
    )

    if not chunks:
        return {
            "answer": (
                "I could not find any indexed document chunks matching your current selection. "
                "Please upload and index documents (or widen your knowledge base / document filter) and try again."
            ),
            "citations": [],
            "metadata": {
                "mode": "traditional",
                "model": model,
                "top_k": top_k,
                "retrieved_chunks": 0,
                "node_trace": ["retriever", "no_context_fallback"],
            },
        }

    context_text = format_context_for_prompt(chunks)
    messages = _build_rag_messages(query, context_text, chat_history)
    answer = await llm_service.ainvoke_messages(
        messages=messages,
        model=model,
        temperature=temperature,
        max_tokens=max_tokens,
    )
    citations = build_citations_from_chunks(chunks)

    return {
        "answer": answer,
        "citations": [c.model_dump() for c in citations],
        "metadata": {
            "mode": "traditional",
            "model": model,
            "top_k": top_k,
            "retrieved_chunks": len(chunks),
            "node_trace": ["retriever", "context_builder", "openrouter_llm"],
        },
    }


async def stream_traditional_rag(
    query: str,
    user_id: int,
    chat_history: List[Dict[str, str]],
    knowledge_base_id: Optional[int] = None,
    document_ids: Optional[List[int]] = None,
    top_k: int = 5,
    model: Optional[str] = None,
    temperature: float = 0.2,
    max_tokens: int = 2048,
) -> AsyncGenerator[Dict[str, Any], None]:
    """Stream Traditional RAG events (metadata/citations + tokens + done)."""
    chunks = vector_store_service.query(
        query_text=query,
        user_id=user_id,
        top_k=top_k,
        knowledge_base_id=knowledge_base_id,
        document_ids=document_ids,
    )

    if not chunks:
        fallback = (
            "I could not find any indexed document chunks matching your current selection. "
            "Please upload and index documents (or widen your knowledge base / document filter) and try again."
        )
        yield {"type": "status", "node": "retriever", "message": "No matching indexed chunks found."}
        yield {"type": "citations", "citations": []}
        yield {"type": "token", "token": fallback}
        yield {
            "type": "done",
            "answer": fallback,
            "citations": [],
            "metadata": {
                "mode": "traditional",
                "model": model,
                "top_k": top_k,
                "retrieved_chunks": 0,
                "node_trace": ["retriever", "no_context_fallback"],
            },
        }
        return

    citations = [c.model_dump() for c in build_citations_from_chunks(chunks)]
    yield {"type": "status", "node": "retriever", "message": f"Retrieved {len(chunks)} relevant chunks."}
    yield {"type": "citations", "citations": citations}

    context_text = format_context_for_prompt(chunks)
    messages = _build_rag_messages(query, context_text, chat_history)

    collected: List[str] = []
    async for token in llm_service.astream_messages(
        messages=messages,
        model=model,
        temperature=temperature,
        max_tokens=max_tokens,
    ):
        collected.append(token)
        yield {"type": "token", "token": token}

    yield {
        "type": "done",
        "answer": "".join(collected),
        "citations": citations,
        "metadata": {
            "mode": "traditional",
            "model": model,
            "top_k": top_k,
            "retrieved_chunks": len(chunks),
            "node_trace": ["retriever", "context_builder", "openrouter_llm"],
        },
    }
