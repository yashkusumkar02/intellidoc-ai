export interface User {
  id: number;
  name: string;
  email: string;
  created_at: string;
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
  user: User;
}

export interface KnowledgeBase {
  id: number;
  user_id: number;
  name: string;
  description: string;
  document_count: number;
  total_chunks: number;
  created_at: string;
}

export interface DocumentItem {
  id: number;
  user_id: number;
  knowledge_base_id: number | null;
  knowledge_base_name: string | null;
  filename: string;
  file_type: string;
  file_size: number;
  status: "pending" | "processing" | "indexed" | "failed" | string;
  error_message: string | null;
  total_chunks: number;
  page_count: number | null;
  created_at: string;
}

export interface DocumentPreviewChunk {
  chunk_id: string;
  chunk_index: number;
  page_number: number | null;
  content: string;
}

export interface DocumentPreview {
  id: number;
  filename: string;
  file_type: string;
  file_size: number;
  status: string;
  total_chunks: number;
  page_count: number | null;
  extracted_text: string;
  chunks: DocumentPreviewChunk[];
}

export interface Citation {
  index: number;
  document_id: number;
  document_name: string;
  knowledge_base_id: number | null;
  chunk_id: string;
  page_number: number | null;
  snippet: string;
  relevance_score: number | null;
  metadata: Record<string, unknown>;
}

export interface ChatMessage {
  id: number;
  conversation_id: number;
  role: "user" | "assistant" | "system";
  content: string;
  citations: Citation[];
  metadata: Record<string, unknown>;
  created_at: string;
}

export interface Conversation {
  id: number;
  user_id: number;
  knowledge_base_id: number | null;
  knowledge_base_name: string | null;
  title: string;
  message_count: number;
  last_message_preview: string | null;
  created_at: string;
  updated_at: string;
}

export interface ConversationDetail extends Conversation {
  messages: ChatMessage[];
}

export interface OpenRouterModelInfo {
  id: string;
  name: string;
  context_length: number | null;
  pricing_prompt?: string | null;
  pricing_completion?: string | null;
}

export interface UserSettings {
  id: number;
  user_id: number;
  selected_model: string;
  rag_mode: "traditional" | "agentic";
  chunk_size: number;
  chunk_overlap: number;
  top_k: number;
  temperature: number;
  max_tokens: number;
  retrieval_strategy: "similarity" | "mmr";
  theme: "light" | "dark" | "system";
  provider_configured: boolean;
  provider_status: string;
  available_models: OpenRouterModelInfo[];
}

export interface AnalyticsOverview {
  total_documents: number;
  indexed_documents: number;
  processing_documents: number;
  failed_documents: number;
  total_knowledge_bases: number;
  total_chunks: number;
  total_conversations: number;
  total_questions_asked: number;
  documents_by_type: { file_type: string; count: number }[];
  documents_by_status: { status: string; count: number }[];
  most_used_knowledge_bases: {
    id: number;
    name: string;
    document_count: number;
    chunk_count: number;
    conversation_count: number;
  }[];
  recent_activity: {
    id: number;
    action: string;
    resource_type: string;
    resource_id: number | null;
    details: string;
    created_at: string;
  }[];
  daily_activity: {
    date: string;
    documents: number;
    questions: number;
  }[];
}
