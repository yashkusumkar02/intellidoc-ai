import json
from unittest.mock import AsyncMock, patch

import pytest

from app.agents.agentic_rag import (
    route_after_analyzer,
    route_after_grader,
    route_after_hallucination,
    run_agentic_rag,
)
from app.services.llm_service import LLMService, OpenRouterConfigError, OpenRouterTransientError
from tests.test_auth_and_isolation import register_and_login


def test_missing_api_key_returns_clear_error(isolated_env):
    client = isolated_env["client"]
    settings = isolated_env["settings"]
    settings.OPENROUTER_API_KEY = ""

    token, _ = register_and_login(client, "NoKey User", "nokey@example.com")
    headers = {"Authorization": f"Bearer {token}"}

    # Upload a document so retrieval has content
    client.post(
        "/api/documents/upload",
        files={"files": ("notes.txt", b"IntelliDoc uses LangGraph and ChromaDB.", "text/plain")},
        headers=headers,
    )

    chat_resp = client.post(
        "/api/chat",
        json={"query": "What does IntelliDoc use?", "rag_mode": "traditional"},
        headers=headers,
    )
    assert chat_resp.status_code == 400
    assert "OPENROUTER_API_KEY" in chat_resp.json()["detail"]


def test_llm_service_error_classification():
    err_401 = LLMService._classify_exception(Exception("Error code: 401 - Unauthorized"))
    assert isinstance(err_401, OpenRouterConfigError)

    err_429 = LLMService._classify_exception(Exception("429 Too Many Requests rate limit"))
    assert isinstance(err_429, OpenRouterTransientError)


def test_langgraph_conditional_routing_functions():
    assert route_after_analyzer({"requires_retrieval": False, "needs_clarification": False}) == "answer_generator"
    assert route_after_analyzer({"requires_retrieval": True, "needs_clarification": False}) == "query_rewriter"

    assert route_after_grader({"retrieval_grade": "relevant", "retry_count": 0}) == "answer_generator"
    assert route_after_grader({"retrieval_grade": "insufficient", "retry_count": 0}) == "retry_rewriter"
    assert route_after_grader({"retrieval_grade": "insufficient", "retry_count": 2}) == "answer_generator"

    assert route_after_hallucination({"hallucination_status": "grounded", "regeneration_count": 0}) == "final_response"
    assert route_after_hallucination({"hallucination_status": "unsupported", "regeneration_count": 0}) == "regenerate_answer"
    assert route_after_hallucination({"hallucination_status": "unsupported", "regeneration_count": 1}) == "uncertainty_response"


def test_traditional_rag_chat_and_citations_persistence(isolated_env):
    client = isolated_env["client"]
    token, _ = register_and_login(client, "RAG User", "raguser@example.com")
    headers = {"Authorization": f"Bearer {token}"}

    client.post(
        "/api/documents/upload",
        files={
            "files": (
                "q4_metrics.txt",
                b"In Q4 2026, IntelliDoc AI achieved 99.4% retrieval precision across enterprise PDFs.",
                "text/plain",
            )
        },
        headers=headers,
    )

    with patch(
        "app.rag.traditional_rag.llm_service.ainvoke_messages",
        new=AsyncMock(return_value="IntelliDoc AI achieved 99.4% retrieval precision in Q4 2026 [1]."),
    ):
        resp = client.post(
            "/api/chat",
            json={"query": "What was the retrieval precision in Q4 2026?", "rag_mode": "traditional"},
            headers=headers,
        )

    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert "99.4%" in data["assistant_message"]["content"]
    citations = data["assistant_message"]["citations"]
    assert len(citations) >= 1
    assert citations[0]["document_name"] == "q4_metrics.txt"
    assert "99.4%" in citations[0]["snippet"]

    # Verify conversation & analytics persistence
    conv_id = data["conversation_id"]
    conv_detail = client.get(f"/api/chat/conversations/{conv_id}", headers=headers).json()
    assert len(conv_detail["messages"]) == 2

    analytics = client.get("/api/analytics/overview", headers=headers).json()
    assert analytics["total_documents"] == 1
    assert analytics["total_questions_asked"] == 1
    assert analytics["total_conversations"] == 1


@pytest.mark.asyncio
async def test_agentic_rag_retry_and_hallucination_regeneration(isolated_env):
    client = isolated_env["client"]
    token, user = register_and_login(client, "Agent User", "agent@example.com")
    headers = {"Authorization": f"Bearer {token}"}

    client.post(
        "/api/documents/upload",
        files={
            "files": (
                "security_policy.txt",
                b"Zero-trust security policy requires JWT rotation every 60 minutes and bcrypt password hashing.",
                "text/plain",
            )
        },
        headers=headers,
    )

    # Sequence of mocked OpenRouter LLM responses for the LangGraph nodes:
    # 1. query_analyzer -> requires_retrieval: true
    # (query_rewriter fast-paths standalone first-turn query without extra LLM call)
    # 2. relevance_grader (first pass) -> insufficient (triggers retry #1!)
    # 3. retry_rewriter -> broader query
    # 4. relevance_grader (second pass) -> relevant
    # 5. answer_generator -> draft 1
    # 6. hallucination_checker (first pass) -> unsupported (triggers regeneration #1!)
    # 7. regenerate_answer -> grounded draft 2
    # 8. hallucination_checker (second pass) -> grounded
    mock_responses = [
        json.dumps({"requires_retrieval": True, "intent": "qa", "needs_clarification": False, "clarification_question": ""}),
        json.dumps({"grade": "insufficient", "reason": "Need broader match"}),
        "security policy JWT bcrypt",
        json.dumps({"grade": "relevant", "reason": "Directly addresses JWT and bcrypt"}),
        "Unsupported draft claim about 999 minutes.",
        json.dumps({"status": "unsupported", "reason": "Minutes count mismatch"}),
        "The security policy mandates JWT rotation every 60 minutes and bcrypt password hashing [1].",
        json.dumps({"status": "grounded", "reason": "Supported by excerpt [1]"}),
    ]

    with patch(
        "app.agents.agentic_rag.llm_service.ainvoke_messages",
        new=AsyncMock(side_effect=mock_responses),
    ):
        result = await run_agentic_rag(
            query="What does the security policy require for tokens and passwords?",
            user_id=user["id"],
            chat_history=[],
            top_k=5,
        )

    assert "60 minutes" in result["answer"]
    assert len(result["citations"]) >= 1
    assert result["citations"][0]["document_name"] == "security_policy.txt"
    meta = result["metadata"]
    assert meta["mode"] == "agentic"
    assert meta["retry_count"] == 1
    assert meta["regeneration_count"] == 1
    assert meta["hallucination_status"] == "grounded"
    assert "query_analyzer" in meta["node_trace"]
    assert "hallucination_checker" in meta["node_trace"]
    assert "final_response" in meta["node_trace"]


@pytest.mark.asyncio
async def test_agentic_rag_summary_request_retrieves_instead_of_clarifying(isolated_env):
    client = isolated_env["client"]
    token, user = register_and_login(client, "Summary User", "summary@example.com")
    headers = {"Authorization": f"Bearer {token}"}

    up = client.post(
        "/api/documents/upload",
        files={"files": ("profile.txt", b"Suyash is an AI Engineer specializing in FastAPI and LangGraph.", "text/plain")},
        headers=headers,
    )
    doc_id = up.json()["documents"][0]["id"]

    # Deterministic query_analyzer + fast query_rewriter skip LLM calls, so only:
    # 1. relevance_grader -> relevant
    # 2. answer_generator -> summary
    # 3. hallucination_checker -> grounded
    mock_responses = [
        json.dumps({"grade": "relevant", "reason": "Contains profile overview"}),
        "Summary: Suyash is an AI Engineer specializing in FastAPI and LangGraph [1].",
        json.dumps({"status": "grounded", "reason": "Supported by excerpt [1]"}),
    ]

    with patch(
        "app.agents.agentic_rag.llm_service.ainvoke_messages",
        new=AsyncMock(side_effect=mock_responses),
    ):
        result = await run_agentic_rag(
            query="give me summary",
            user_id=user["id"],
            chat_history=[],
            document_ids=[doc_id],
            top_k=5,
        )

    assert "Suyash is an AI Engineer" in result["answer"]
    assert result["metadata"]["intent"] == "summarization"
    assert result["metadata"]["requires_retrieval"] is True
    assert len(result["citations"]) >= 1


def test_streaming_chat_and_settings_endpoints(isolated_env):
    client = isolated_env["client"]
    token, _ = register_and_login(client, "Stream User", "stream@example.com")
    headers = {"Authorization": f"Bearer {token}"}

    # Settings GET and PUT
    get_set = client.get("/api/settings", headers=headers)
    assert get_set.status_code == 200
    assert get_set.json()["top_k"] == 5

    upd_set = client.put(
        "/api/settings",
        json={"rag_mode": "traditional", "top_k": 4, "chunk_size": 800, "chunk_overlap": 150},
        headers=headers,
    )
    assert upd_set.status_code == 200
    assert upd_set.json()["top_k"] == 4
    assert upd_set.json()["chunk_size"] == 800

    # Upload doc & stream via /api/chat/stream
    up = client.post(
        "/api/documents/upload",
        files={"files": ("guide.txt", b"Streaming SSE delivers real-time citations and tokens.", "text/plain")},
        headers=headers,
    )
    assert up.status_code == 201
    doc_id = up.json()["documents"][0]["id"]

    # Reindex check
    reindex = client.post(f"/api/documents/{doc_id}/reindex", headers=headers)
    assert reindex.status_code == 200

    async def fake_stream(*args, **kwargs):
        yield "Streaming SSE "
        yield "works [1]."

    with patch("app.rag.traditional_rag.llm_service.astream_messages", new=fake_stream):
        stream_resp = client.post(
            "/api/chat/stream",
            json={"query": "How does streaming work?", "rag_mode": "traditional"},
            headers=headers,
        )

    assert stream_resp.status_code == 200
    body = stream_resp.text
    assert '"type": "init"' in body
    assert '"type": "citations"' in body
    assert '"type": "token"' in body
    assert '"type": "done"' in body
    assert "Streaming SSE works [1]." in body


def test_semantic_cache_hit_isolation_and_invalidation(isolated_env):
    client = isolated_env["client"]
    token_a, _ = register_and_login(client, "Cache User A", "cachea@example.com")
    token_b, _ = register_and_login(client, "Cache User B", "cacheb@example.com")
    headers_a = {"Authorization": f"Bearer {token_a}"}
    headers_b = {"Authorization": f"Bearer {token_b}"}

    client.post(
        "/api/documents/upload",
        files={"files": ("resume.txt", b"Suyash is an AI Engineer building LangGraph RAG systems.", "text/plain")},
        headers=headers_a,
    )
    client.post(
        "/api/documents/upload",
        files={"files": ("other.txt", b"Different user document about cloud infrastructure.", "text/plain")},
        headers=headers_b,
    )

    llm_mock = AsyncMock(return_value="Summary: Suyash is an AI Engineer [1].")
    with patch("app.rag.traditional_rag.llm_service.ainvoke_messages", new=llm_mock):
        # 1. First query populates semantic cache
        r1 = client.post(
            "/api/chat",
            json={"query": "give summary", "rag_mode": "traditional"},
            headers=headers_a,
        )
        assert r1.status_code == 200
        assert r1.json()["assistant_message"]["metadata"].get("cache_hit") is not True
        assert llm_mock.await_count == 1

        # 2. Similar query hits semantic cache without calling LLM again
        r2 = client.post(
            "/api/chat",
            json={"query": "summarize the document", "rag_mode": "traditional"},
            headers=headers_a,
        )
        assert r2.status_code == 200
        meta2 = r2.json()["assistant_message"]["metadata"]
        assert meta2.get("cache_hit") is True
        assert meta2.get("cache_similarity", 0) >= 0.78
        assert llm_mock.await_count == 1

        # 3. User B asking the same question must NOT get User A's cached answer
        r_b = client.post(
            "/api/chat",
            json={"query": "summarize the document", "rag_mode": "traditional"},
            headers=headers_b,
        )
        assert r_b.status_code == 200
        assert r_b.json()["assistant_message"]["metadata"].get("cache_hit") is not True
        assert llm_mock.await_count == 2

        # 4. Uploading a new document invalidates User A's cache
        client.post(
            "/api/documents/upload",
            files={"files": ("extra.txt", b"Additional certification in Kubernetes.", "text/plain")},
            headers=headers_a,
        )
        r3 = client.post(
            "/api/chat",
            json={"query": "summarize the document", "rag_mode": "traditional"},
            headers=headers_a,
        )
        assert r3.status_code == 200
        assert r3.json()["assistant_message"]["metadata"].get("cache_hit") is not True
        assert llm_mock.await_count == 3

