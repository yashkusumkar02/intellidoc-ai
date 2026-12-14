import json
import re
from typing import Any, Dict, List, Literal, Optional, TypedDict

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage
from langgraph.graph import END, START, StateGraph

from app.core.config import get_settings
from app.core.logging import get_logger
from app.rag.citations import build_citations_from_chunks, format_context_for_prompt
from app.rag.vector_store import vector_store_service
from app.services.llm_service import llm_service

logger = get_logger(__name__)

MAX_RETRIEVAL_RETRIES = 2
MAX_HALLUCINATION_REGENS = 1
_PRONOUN_OR_FOLLOWUP_RE = re.compile(
    r"\b(it|its|they|them|their|theirs|this|that|these|those|he|him|his|she|her|hers|former|latter|above|previous)\b",
    re.IGNORECASE,
)


def _fast_helper_model(state: "AgentRAGState") -> Optional[str]:
    """Use the configured fast lightweight model for classification/grading nodes."""
    return get_settings().OPENROUTER_FAST_MODEL or state.get("model")


class AgentRAGState(TypedDict):
    user_id: int
    query: str
    rewritten_query: str
    chat_history: List[Dict[str, str]]
    knowledge_base_id: Optional[int]
    document_ids: Optional[List[int]]
    top_k: int
    model: Optional[str]
    temperature: float
    max_tokens: int

    # Node 1 outputs
    requires_retrieval: bool
    intent: str
    needs_clarification: bool
    clarification_question: str

    # Node 3 & 4 outputs
    retrieved_chunks: List[Dict[str, Any]]
    retrieval_grade: str

    # Node 5 retry counter
    retry_count: int

    # Node 6 & 7 outputs
    draft_answer: str
    hallucination_status: str
    regeneration_count: int

    # Node 8 final outputs
    final_answer: str
    citations: List[Dict[str, Any]]
    retrieved_snippets: List[str]
    node_trace: List[str]


def _extract_json_object(raw: str) -> Dict[str, Any]:
    """Parse JSON safely from LLM text output, stripping markdown code fences if present."""
    cleaned = raw.strip()
    fence_match = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", cleaned, re.DOTALL)
    if fence_match:
        cleaned = fence_match.group(1)
    else:
        brace_match = re.search(r"\{.*\}", cleaned, re.DOTALL)
        if brace_match:
            cleaned = brace_match.group(0)
    try:
        parsed = json.loads(cleaned)
        return parsed if isinstance(parsed, dict) else {}
    except Exception:
        return {}


def _format_history_snippet(chat_history: List[Dict[str, str]], limit: int = 6) -> str:
    if not chat_history:
        return "None"
    lines = []
    for msg in chat_history[-limit:]:
        role = msg.get("role", "user").capitalize()
        content = msg.get("content", "")[:400]
        lines.append(f"{role}: {content}")
    return "\n".join(lines)


_SUMMARY_QUERY_RE = re.compile(
    r"\b(summary|summarize|summarise|overview|tl;?dr|key\s+findings|main\s+points|takeaways)\b",
    re.IGNORECASE,
)
_COMPARE_QUERY_RE = re.compile(
    r"\b(compare|comparison|difference|differences|versus|vs\.?)\b",
    re.IGNORECASE,
)
_GREETING_QUERY_RE = re.compile(
    r"^\s*(hi|hello|hey|good\s+(morning|afternoon|evening)|thanks|thank\s+you)\s*[!.]*\s*$",
    re.IGNORECASE,
)


async def node_query_analyzer(state: AgentRAGState) -> Dict[str, Any]:
    """NODE 1: Analyze user query intent, retrieval requirement, and ambiguity."""
    trace = list(state.get("node_trace", [])) + ["query_analyzer"]
    raw_query = state["query"].strip()

    # Fast deterministic classification for clear greetings, summaries, and comparisons
    if _GREETING_QUERY_RE.match(raw_query):
        return {
            "requires_retrieval": False,
            "intent": "general",
            "needs_clarification": False,
            "clarification_question": "",
            "node_trace": trace,
        }

    if _SUMMARY_QUERY_RE.search(raw_query):
        return {
            "requires_retrieval": True,
            "intent": "summarization",
            "needs_clarification": False,
            "clarification_question": "",
            "node_trace": trace,
        }

    if _COMPARE_QUERY_RE.search(raw_query):
        return {
            "requires_retrieval": True,
            "intent": "comparison",
            "needs_clarification": False,
            "clarification_question": "",
            "node_trace": trace,
        }

    history_text = _format_history_snippet(state.get("chat_history", []))
    scope_desc = (
        f"Specific document IDs selected: {state.get('document_ids')}"
        if state.get("document_ids")
        else (
            f"Knowledge Base ID selected: {state.get('knowledge_base_id')}"
            if state.get("knowledge_base_id") is not None
            else "All user uploaded documents in workspace"
        )
    )

    prompt = (
        "Analyze the user's request for a document intelligence assistant.\n"
        "IMPORTANT: The user ALREADY has uploaded/selected documents in their active workspace scope below. "
        "NEVER set needs_clarification=true just because the user did not repeat a filename in their question.\n"
        "Respond with ONLY a valid JSON object containing:\n"
        '  "requires_retrieval": boolean (true for any document question, summary, or fact lookup; false only for greetings/small-talk),\n'
        '  "intent": one of "qa", "summarization", "comparison", "clarification", "general",\n'
        '  "needs_clarification": boolean (true ONLY if the query is completely meaningless even against uploaded documents),\n'
        '  "clarification_question": string (short clarifying question if needs_clarification is true, else "")\n\n'
        f"Active Document Scope: {scope_desc}\n"
        f"Recent Conversation History:\n{history_text}\n\n"
        f"Current User Query: {raw_query}"
    )

    raw = await llm_service.ainvoke_messages(
        messages=[
            SystemMessage(content="You are a precise query intent classifier. Output JSON only."),
            HumanMessage(content=prompt),
        ],
        model=_fast_helper_model(state),
        temperature=0.0,
        max_tokens=300,
    )
    parsed = _extract_json_object(raw)

    intent = str(parsed.get("intent", "qa")).lower()
    if intent not in {"qa", "summarization", "comparison", "clarification", "general"}:
        intent = "qa"

    needs_clarification = bool(parsed.get("needs_clarification", False))
    requires_retrieval = bool(parsed.get("requires_retrieval", True))
    if intent == "general":
        requires_retrieval = False
    if needs_clarification and intent == "clarification":
        requires_retrieval = False

    return {
        "requires_retrieval": requires_retrieval,
        "intent": intent,
        "needs_clarification": needs_clarification,
        "clarification_question": str(parsed.get("clarification_question", "")),
        "node_trace": trace,
    }


async def node_query_rewriter(state: AgentRAGState) -> Dict[str, Any]:
    """NODE 2: Rewrite conversational or unclear queries into self-contained search queries."""
    trace = list(state.get("node_trace", [])) + ["query_rewriter"]
    chat_history = state.get("chat_history", [])
    retry_count = state.get("retry_count", 0)
    raw_query = state["query"].strip()

    # Fast path: skip redundant LLM rewrite on clear standalone first-turn queries
    if retry_count == 0 and not chat_history and not _PRONOUN_OR_FOLLOWUP_RE.search(raw_query):
        return {
            "rewritten_query": raw_query,
            "node_trace": trace,
        }

    history_text = _format_history_snippet(chat_history)
    prev_query = state.get("rewritten_query") or raw_query

    retry_hint = ""
    if retry_count > 0:
        retry_hint = (
            f"\nPrevious search query '{prev_query}' did not yield sufficient evidence. "
            "Broaden keywords, expand acronyms, or rephrase with alternative terminology."
        )

    prompt = (
        "Rewrite the user's question into an optimal, standalone semantic search query "
        "for retrieving relevant document chunks. Resolve pronouns using conversation history if needed. "
        "Return ONLY the rewritten search query text, nothing else."
        f"{retry_hint}\n\n"
        f"Conversation History:\n{history_text}\n\n"
        f"Original User Query: {raw_query}\n"
        f"Intent: {state.get('intent', 'qa')}"
    )

    rewritten = await llm_service.ainvoke_messages(
        messages=[
            SystemMessage(content="You optimize search queries for vector retrieval."),
            HumanMessage(content=prompt),
        ],
        model=_fast_helper_model(state),
        temperature=0.1,
        max_tokens=150,
    )
    cleaned = rewritten.strip().strip('"').strip("'") or raw_query
    return {
        "rewritten_query": cleaned,
        "node_trace": trace,
    }


def node_retriever(state: AgentRAGState) -> Dict[str, Any]:
    """NODE 3: Retrieve relevant chunks from ChromaDB with user, KB, and document isolation."""
    trace = list(state.get("node_trace", [])) + ["retriever"]
    search_query = state.get("rewritten_query") or state["query"]
    base_top_k = state.get("top_k", 5)
    intent = state.get("intent", "qa")

    # Broaden retrieval slightly for multi-doc summarization or comparison
    effective_k = base_top_k
    if intent in {"summarization", "comparison"}:
        effective_k = min(12, max(base_top_k, 8))

    chunks = vector_store_service.query(
        query_text=search_query,
        user_id=state["user_id"],
        top_k=effective_k,
        knowledge_base_id=state.get("knowledge_base_id"),
        document_ids=state.get("document_ids"),
    )
    return {
        "retrieved_chunks": chunks,
        "node_trace": trace,
    }


async def node_relevance_grader(state: AgentRAGState) -> Dict[str, Any]:
    """NODE 4: Grade whether the retrieved chunks actually answer or support the question."""
    trace = list(state.get("node_trace", [])) + ["relevance_grader"]
    chunks = state.get("retrieved_chunks", [])
    if not chunks:
        return {
            "retrieval_grade": "insufficient",
            "node_trace": trace,
        }

    context_preview = format_context_for_prompt(chunks[:8])
    prompt = (
        "Evaluate whether the retrieved document chunks contain useful, relevant evidence "
        "to answer the user's question.\n"
        'Respond with ONLY a valid JSON object: {"grade": "relevant" | "insufficient", "reason": "short note"}\n\n'
        f"User Question: {state['query']}\n"
        f"Intent: {state.get('intent', 'qa')}\n\n"
        f"Retrieved Chunks:\n{context_preview[:12000]}"
    )

    raw = await llm_service.ainvoke_messages(
        messages=[
            SystemMessage(content="You are a strict retrieval relevance grader. Output JSON only."),
            HumanMessage(content=prompt),
        ],
        model=_fast_helper_model(state),
        temperature=0.0,
        max_tokens=150,
    )
    parsed = _extract_json_object(raw)
    grade = str(parsed.get("grade", "relevant")).lower()
    if grade not in {"relevant", "insufficient"}:
        grade = "relevant"

    return {
        "retrieval_grade": grade,
        "node_trace": trace,
    }


async def node_retry_rewriter(state: AgentRAGState) -> Dict[str, Any]:
    """NODE 5: Increment retry count and rewrite query for a follow-up retrieval attempt."""
    trace = list(state.get("node_trace", [])) + ["retry_decision"]
    next_retry = state.get("retry_count", 0) + 1
    updated_state = dict(state)
    updated_state["retry_count"] = next_retry
    updated_state["node_trace"] = trace

    rewrite_result = await node_query_rewriter(updated_state)  # type: ignore[arg-type]
    return {
        "retry_count": next_retry,
        "rewritten_query": rewrite_result["rewritten_query"],
        "node_trace": rewrite_result["node_trace"],
    }


async def node_answer_generator(state: AgentRAGState) -> Dict[str, Any]:
    """NODE 6: Generate a detailed, citation-grounded answer (or direct/clarification response)."""
    trace = list(state.get("node_trace", [])) + ["answer_generator"]
    requires_retrieval = state.get("requires_retrieval", True)
    needs_clarification = state.get("needs_clarification", False)
    chunks = state.get("retrieved_chunks", [])

    if needs_clarification and not requires_retrieval:
        clarification = state.get("clarification_question") or (
            "Could you clarify which topic or document you would like me to search?"
        )
        return {
            "draft_answer": clarification,
            "hallucination_status": "grounded",
            "node_trace": trace,
        }

    if not requires_retrieval:
        messages: List[BaseMessage] = [
            SystemMessage(
                content=(
                    "You are IntelliDoc AI, a helpful intelligent document assistant. "
                    "Respond naturally and concisely to the user."
                )
            )
        ]
        for msg in state.get("chat_history", [])[-6:]:
            if msg.get("role") == "user":
                messages.append(HumanMessage(content=msg.get("content", "")))
            elif msg.get("role") == "assistant":
                messages.append(AIMessage(content=msg.get("content", "")))
        messages.append(HumanMessage(content=state["query"]))
        answer = await llm_service.ainvoke_messages(
            messages=messages,
            model=state.get("model"),
            temperature=state.get("temperature", 0.2),
            max_tokens=state.get("max_tokens", 2048),
        )
        return {
            "draft_answer": answer,
            "hallucination_status": "grounded",
            "node_trace": trace,
        }

    if not chunks:
        return {
            "draft_answer": (
                "I searched your selected documents, but no indexed content matched your query. "
                "Please ensure your documents are uploaded and indexed, or try rephrasing your question."
            ),
            "hallucination_status": "grounded",
            "node_trace": trace,
        }

    intent = state.get("intent", "qa")
    regeneration_count = state.get("regeneration_count", 0)
    extra_instruction = ""
    if intent == "comparison":
        extra_instruction = "Structure the response to clearly compare similarities, differences, and metrics across the cited documents."
    elif intent == "summarization":
        extra_instruction = "Provide a well-structured summary capturing key themes, findings, and takeaways from the sources."

    strict_note = ""
    if regeneration_count > 0:
        strict_note = (
            "\nIMPORTANT: A previous draft contained claims not directly backed by the excerpts. "
            "State ONLY facts explicitly verified in the numbered excerpts below, and cite every claim with [n]."
        )

    context_text = format_context_for_prompt(chunks)
    system_prompt = (
        "You are IntelliDoc AI, an enterprise Agentic RAG assistant.\n"
        "Answer the user's question accurately using ONLY the numbered retrieved sources below.\n"
        "Rules:\n"
        "1. Cite sources inline as [1], [2], etc. matching the excerpt numbers.\n"
        "2. Never invent facts, numbers, document names, or page numbers.\n"
        "3. If the sources only partially answer the question, explicitly state what is covered and what is not found.\n"
        f"{extra_instruction}{strict_note}\n\n"
        f"RETRIEVED SOURCES:\n{context_text}"
    )

    messages = [SystemMessage(content=system_prompt)]
    for msg in state.get("chat_history", [])[-6:]:
        if msg.get("role") == "user":
            messages.append(HumanMessage(content=msg.get("content", "")))
        elif msg.get("role") == "assistant":
            messages.append(AIMessage(content=msg.get("content", "")))
    messages.append(HumanMessage(content=state["query"]))

    answer = await llm_service.ainvoke_messages(
        messages=messages,
        model=state.get("model"),
        temperature=state.get("temperature", 0.2),
        max_tokens=state.get("max_tokens", 2048),
    )
    return {
        "draft_answer": answer,
        "node_trace": trace,
    }


async def node_hallucination_checker(state: AgentRAGState) -> Dict[str, Any]:
    """NODE 7: Verify whether the generated answer is faithfully grounded in retrieved chunks."""
    trace = list(state.get("node_trace", [])) + ["hallucination_checker"]
    chunks = state.get("retrieved_chunks", [])

    if not state.get("requires_retrieval", True) or not chunks:
        return {
            "hallucination_status": "grounded",
            "node_trace": trace,
        }

    context_text = format_context_for_prompt(chunks)
    prompt = (
        "You are a factual grounding verifier. Check whether the Draft Answer is supported by the Retrieved Sources.\n"
        'Respond with ONLY a valid JSON object: {"status": "grounded" | "unsupported", "reason": "brief explanation"}\n'
        "Mark 'grounded' if the claims and summaries in the answer are reasonably supported by or paraphrased from the sources (or honestly state gaps). "
        "Mark 'unsupported' ONLY if the answer clearly invents facts, figures, or entities contradicted by or absent from ALL sources.\n\n"
        f"Retrieved Sources:\n{context_text[:16000]}\n\n"
        f"Draft Answer:\n{state.get('draft_answer', '')}"
    )

    raw = await llm_service.ainvoke_messages(
        messages=[
            SystemMessage(content="You verify factual grounding of RAG answers. Output JSON only."),
            HumanMessage(content=prompt),
        ],
        model=_fast_helper_model(state),
        temperature=0.0,
        max_tokens=150,
    )
    parsed = _extract_json_object(raw)
    status = str(parsed.get("status", "grounded")).lower()
    if status not in {"grounded", "unsupported"}:
        status = "grounded"

    return {
        "hallucination_status": status,
        "node_trace": trace,
    }


async def node_regenerate_answer(state: AgentRAGState) -> Dict[str, Any]:
    """Regenerate answer once with stricter grounding constraints."""
    trace = list(state.get("node_trace", [])) + ["regenerate_answer"]
    next_regen = state.get("regeneration_count", 0) + 1
    updated_state = dict(state)
    updated_state["regeneration_count"] = next_regen
    updated_state["node_trace"] = trace
    result = await node_answer_generator(updated_state)  # type: ignore[arg-type]
    return {
        "regeneration_count": next_regen,
        "draft_answer": result["draft_answer"],
        "node_trace": result["node_trace"],
    }


def node_uncertainty_response(state: AgentRAGState) -> Dict[str, Any]:
    """Return a clear uncertainty response when grounding cannot be verified after retry."""
    trace = list(state.get("node_trace", [])) + ["uncertainty_response"]
    chunks = state.get("retrieved_chunks", [])
    doc_names = sorted(
        {str((c.get("metadata") or {}).get("document_name", "document")) for c in chunks}
    )
    sources_note = ", ".join(doc_names) if doc_names else "your uploaded documents"
    msg = (
        f"I found excerpts in {sources_note}, but I could not verify a fully grounded answer "
        "without risking unsupported claims. Please inspect the cited snippets below or ask a more specific question."
    )
    return {
        "draft_answer": msg,
        "node_trace": trace,
    }


def node_final_response(state: AgentRAGState) -> Dict[str, Any]:
    """NODE 8: Package final answer, verified citations, snippets, and processing metadata."""
    trace = list(state.get("node_trace", [])) + ["final_response"]
    chunks = state.get("retrieved_chunks", []) if state.get("requires_retrieval", True) else []
    citations = [c.model_dump() for c in build_citations_from_chunks(chunks)]
    snippets = [c["snippet"] for c in citations]

    return {
        "final_answer": state.get("draft_answer", ""),
        "citations": citations,
        "retrieved_snippets": snippets,
        "node_trace": trace,
    }


# Conditional edge routing functions
def route_after_analyzer(state: AgentRAGState) -> Literal["query_rewriter", "answer_generator"]:
    if not state.get("requires_retrieval", True) or state.get("needs_clarification", False):
        return "answer_generator"
    return "query_rewriter"


def route_after_grader(state: AgentRAGState) -> Literal["answer_generator", "retry_rewriter"]:
    if state.get("retrieval_grade") == "relevant":
        return "answer_generator"
    if state.get("retry_count", 0) < MAX_RETRIEVAL_RETRIES:
        return "retry_rewriter"
    return "answer_generator"


def route_after_hallucination(
    state: AgentRAGState,
) -> Literal["final_response", "regenerate_answer", "uncertainty_response"]:
    if state.get("hallucination_status", "grounded") == "grounded":
        return "final_response"
    if state.get("regeneration_count", 0) < MAX_HALLUCINATION_REGENS:
        return "regenerate_answer"
    return "uncertainty_response"


def build_agentic_rag_graph():
    """Compile the LangGraph StateGraph for Agentic RAG."""
    workflow = StateGraph(AgentRAGState)

    workflow.add_node("query_analyzer", node_query_analyzer)
    workflow.add_node("query_rewriter", node_query_rewriter)
    workflow.add_node("retriever", node_retriever)
    workflow.add_node("relevance_grader", node_relevance_grader)
    workflow.add_node("retry_rewriter", node_retry_rewriter)
    workflow.add_node("answer_generator", node_answer_generator)
    workflow.add_node("hallucination_checker", node_hallucination_checker)
    workflow.add_node("regenerate_answer", node_regenerate_answer)
    workflow.add_node("uncertainty_response", node_uncertainty_response)
    workflow.add_node("final_response", node_final_response)

    workflow.add_edge(START, "query_analyzer")
    workflow.add_conditional_edges(
        "query_analyzer",
        route_after_analyzer,
        {
            "query_rewriter": "query_rewriter",
            "answer_generator": "answer_generator",
        },
    )
    workflow.add_edge("query_rewriter", "retriever")
    workflow.add_edge("retriever", "relevance_grader")
    workflow.add_conditional_edges(
        "relevance_grader",
        route_after_grader,
        {
            "answer_generator": "answer_generator",
            "retry_rewriter": "retry_rewriter",
        },
    )
    workflow.add_edge("retry_rewriter", "retriever")
    workflow.add_edge("answer_generator", "hallucination_checker")
    workflow.add_conditional_edges(
        "hallucination_checker",
        route_after_hallucination,
        {
            "final_response": "final_response",
            "regenerate_answer": "regenerate_answer",
            "uncertainty_response": "uncertainty_response",
        },
    )
    workflow.add_edge("regenerate_answer", "hallucination_checker")
    workflow.add_edge("uncertainty_response", "final_response")
    workflow.add_edge("final_response", END)

    return workflow.compile()


agentic_rag_graph = build_agentic_rag_graph()


async def run_agentic_rag(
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
    """Execute the complete LangGraph Agentic RAG workflow."""
    initial_state: AgentRAGState = {
        "user_id": user_id,
        "query": query,
        "rewritten_query": query,
        "chat_history": chat_history,
        "knowledge_base_id": knowledge_base_id,
        "document_ids": document_ids,
        "top_k": top_k,
        "model": model,
        "temperature": temperature,
        "max_tokens": max_tokens,
        "requires_retrieval": True,
        "intent": "qa",
        "needs_clarification": False,
        "clarification_question": "",
        "retrieved_chunks": [],
        "retrieval_grade": "relevant",
        "retry_count": 0,
        "draft_answer": "",
        "hallucination_status": "grounded",
        "regeneration_count": 0,
        "final_answer": "",
        "citations": [],
        "retrieved_snippets": [],
        "node_trace": [],
    }

    final_state = await agentic_rag_graph.ainvoke(initial_state)

    return {
        "answer": final_state["final_answer"],
        "citations": final_state["citations"],
        "retrieved_snippets": final_state.get("retrieved_snippets", []),
        "metadata": {
            "mode": "agentic",
            "model": model,
            "intent": final_state.get("intent"),
            "requires_retrieval": final_state.get("requires_retrieval"),
            "rewritten_query": final_state.get("rewritten_query"),
            "retrieval_grade": final_state.get("retrieval_grade"),
            "retry_count": final_state.get("retry_count", 0),
            "hallucination_status": final_state.get("hallucination_status"),
            "regeneration_count": final_state.get("regeneration_count", 0),
            "retrieved_chunks": len(final_state.get("retrieved_chunks", [])),
            "node_trace": final_state.get("node_trace", []),
        },
    }


NODE_STATUS_LABELS = {
    "query_analyzer": "Analyzing query intent and retrieval scope...",
    "query_rewriter": "Optimizing search query with conversation context...",
    "retriever": "Searching vector knowledge base...",
    "relevance_grader": "Grading retrieved chunk relevance...",
    "retry_rewriter": "Refining query for follow-up retrieval...",
    "answer_generator": "Drafting citation-grounded response...",
    "hallucination_checker": "Verifying answer grounding against sources...",
    "regenerate_answer": "Regenerating stricter source-grounded response...",
    "uncertainty_response": "Preparing uncertainty notice for unverified claims...",
    "final_response": "Finalizing verified citations and response...",
}


async def stream_agentic_rag(
    query: str,
    user_id: int,
    chat_history: List[Dict[str, str]],
    knowledge_base_id: Optional[int] = None,
    document_ids: Optional[List[int]] = None,
    top_k: int = 5,
    model: Optional[str] = None,
    temperature: float = 0.2,
    max_tokens: int = 2048,
):
    """Stream LangGraph node progress events, verified citations, and final response tokens."""
    import asyncio

    initial_state: AgentRAGState = {
        "user_id": user_id,
        "query": query,
        "rewritten_query": query,
        "chat_history": chat_history,
        "knowledge_base_id": knowledge_base_id,
        "document_ids": document_ids,
        "top_k": top_k,
        "model": model,
        "temperature": temperature,
        "max_tokens": max_tokens,
        "requires_retrieval": True,
        "intent": "qa",
        "needs_clarification": False,
        "clarification_question": "",
        "retrieved_chunks": [],
        "retrieval_grade": "relevant",
        "retry_count": 0,
        "draft_answer": "",
        "hallucination_status": "grounded",
        "regeneration_count": 0,
        "final_answer": "",
        "citations": [],
        "retrieved_snippets": [],
        "node_trace": [],
    }

    merged_state: Dict[str, Any] = dict(initial_state)
    async for update in agentic_rag_graph.astream(initial_state, stream_mode="updates"):
        for node_name, node_output in update.items():
            if isinstance(node_output, dict):
                merged_state.update(node_output)
            yield {
                "type": "status",
                "node": node_name,
                "message": NODE_STATUS_LABELS.get(node_name, f"Running {node_name}..."),
            }

    citations = merged_state.get("citations", [])
    yield {"type": "citations", "citations": citations}

    final_answer = merged_state.get("final_answer", "")
    # Stream verified answer in crisp word-group chunks for responsive UI rendering
    words = final_answer.split(" ")
    batch = []
    for idx, word in enumerate(words):
        batch.append(word)
        if len(batch) >= 4 or idx == len(words) - 1:
            chunk_text = " ".join(batch)
            if idx < len(words) - 1:
                chunk_text += " "
            yield {"type": "token", "token": chunk_text}
            batch = []
            await asyncio.sleep(0.01)

    yield {
        "type": "done",
        "answer": final_answer,
        "citations": citations,
        "metadata": {
            "mode": "agentic",
            "model": model,
            "intent": merged_state.get("intent"),
            "requires_retrieval": merged_state.get("requires_retrieval"),
            "rewritten_query": merged_state.get("rewritten_query"),
            "retrieval_grade": merged_state.get("retrieval_grade"),
            "retry_count": merged_state.get("retry_count", 0),
            "hallucination_status": merged_state.get("hallucination_status"),
            "regeneration_count": merged_state.get("regeneration_count", 0),
            "retrieved_chunks": len(merged_state.get("retrieved_chunks", [])),
            "node_trace": merged_state.get("node_trace", []),
        },
    }
