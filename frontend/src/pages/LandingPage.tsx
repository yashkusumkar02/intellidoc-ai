import React from "react";
import { Link } from "react-router-dom";
import { motion } from "framer-motion";
import {
  ArrowRight,
  BookOpen,
  Bot,
  CheckCircle2,
  Cpu,
  Database,
  FileSearch,
  FileText,
  GitBranch,
  Layers,
  Moon,
  ShieldCheck,
  Sparkles,
  Sun,
  Workflow,
  Zap,
} from "lucide-react";
import { Button, Card } from "@/components/ui";
import { useAuth } from "@/context/AuthContext";
import { useTheme } from "@/context/ThemeContext";

const FEATURES = [
  {
    icon: FileText,
    title: "Multi-Format Ingestion",
    desc: "Upload PDF, DOCX, TXT, and CSV files with automatic text extraction, page tracking, and smart chunking.",
  },
  {
    icon: Bot,
    title: "LangGraph Agentic RAG",
    desc: "8-node StateGraph inspects intent, rewrites queries, grades retrieval relevance, retries, and verifies grounding.",
  },
  {
    icon: FileSearch,
    title: "Verifiable Citations",
    desc: "Every document-grounded answer links directly to exact source files, page numbers, snippets, and relevance scores.",
  },
  {
    icon: BookOpen,
    title: "Multi-Knowledge Bases",
    desc: "Organize research, legal contracts, engineering docs, and financial datasets into isolated workspaces.",
  },
  {
    icon: Zap,
    title: "Real-Time Streaming",
    desc: "Watch agentic reasoning steps unfold live and receive low-latency token streaming powered by OpenRouter.",
  },
  {
    icon: ShieldCheck,
    title: "Strict User Isolation",
    desc: "JWT authentication, bcrypt hashing, and per-user ChromaDB vector filtering protect every file and query.",
  },
];

const AGENT_NODES = [
  "1. Query Analyzer",
  "2. Query Rewriter",
  "3. Vector Retriever",
  "4. Relevance Grader",
  "5. Adaptive Retry",
  "6. Answer Generator",
  "7. Hallucination Checker",
  "8. Citation Publisher",
];

const TECH_STACK = [
  "React + TypeScript",
  "Tailwind CSS",
  "FastAPI",
  "LangChain",
  "LangGraph",
  "OpenRouter API",
  "ChromaDB",
  "Sentence Transformers",
  "SQLAlchemy",
];

const USE_CASES = [
  {
    title: "Research & Literature Synthesis",
    desc: "Compare findings across dozens of PDF papers, extract citations, and generate structured summaries.",
  },
  {
    title: "Enterprise Policy & Legal Review",
    desc: "Query contracts and compliance handbooks with hallucination checks and page-exact source verification.",
  },
  {
    title: "Engineering & Product Knowledge",
    desc: "Turn architecture specs, CSV metrics, and onboarding docs into an instant conversational assistant.",
  },
];

export const LandingPage: React.FC = () => {
  const { user } = useAuth();
  const { resolvedTheme, setTheme } = useTheme();

  return (
    <div className="min-h-screen bg-background text-foreground">
      {/* Top Navbar */}
      <header className="sticky top-0 z-30 border-b border-border/70 bg-background/80 backdrop-blur-md">
        <div className="mx-auto flex h-16 max-w-6xl items-center justify-between px-4 sm:px-6">
          <Link to="/" className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-indigo-600 to-violet-600 text-white shadow-sm">
              <Sparkles className="h-4.5 w-4.5" />
            </div>
            <span className="text-base font-bold tracking-tight">IntelliDoc AI</span>
          </Link>

          <nav className="hidden md:flex items-center gap-6 text-sm text-muted-foreground">
            <a href="#features" className="hover:text-foreground transition-colors">
              Features
            </a>
            <a href="#how-it-works" className="hover:text-foreground transition-colors">
              How It Works
            </a>
            <a href="#architecture" className="hover:text-foreground transition-colors">
              Architecture
            </a>
            <a href="#use-cases" className="hover:text-foreground transition-colors">
              Use Cases
            </a>
          </nav>

          <div className="flex items-center gap-2.5">
            <button
              type="button"
              onClick={() => setTheme(resolvedTheme === "dark" ? "light" : "dark")}
              aria-label="Toggle theme"
              className="rounded-xl border border-border p-2 text-muted-foreground hover:bg-muted hover:text-foreground transition-colors"
            >
              {resolvedTheme === "dark" ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
            </button>
            <Link to={user ? "/dashboard" : "/auth"}>
              <Button size="sm">{user ? "Open Dashboard" : "Get Started"}</Button>
            </Link>
          </div>
        </div>
      </header>

      {/* Hero Section */}
      <section className="relative overflow-hidden border-b border-border/60 py-20 sm:py-28">
        <div className="pointer-events-none absolute inset-x-0 -top-40 -z-10 flex justify-center">
          <div className="h-80 w-[42rem] rounded-full bg-indigo-500/15 blur-3xl dark:bg-indigo-500/20" />
        </div>
        <div className="mx-auto max-w-4xl px-4 text-center sm:px-6">
          <motion.div
            initial={{ opacity: 0, y: 12 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.4 }}
          >
            <span className="inline-flex items-center gap-1.5 rounded-full border border-indigo-500/30 bg-indigo-500/10 px-3.5 py-1 text-xs font-medium text-indigo-600 dark:text-indigo-300">
              <Sparkles className="h-3.5 w-3.5" />
              IntelliDoc AI • Agentic RAG Platform
            </span>
            <h1 className="mt-6 text-4xl font-bold tracking-tight sm:text-6xl">
              Your Documents.{" "}
              <span className="bg-gradient-to-r from-indigo-500 to-violet-500 bg-clip-text text-transparent">
                One Intelligent Conversation.
              </span>
            </h1>
            <p className="mx-auto mt-6 max-w-2xl text-base text-muted-foreground sm:text-lg leading-relaxed">
              Transform your documents into an intelligent knowledge assistant. Upload, search,
              understand, and discover information using AI-powered document intelligence.
            </p>
            <div className="mt-9 flex flex-wrap items-center justify-center gap-3.5">
              <Link to={user ? "/dashboard/chat" : "/auth"}>
                <Button size="lg" className="gap-2">
                  Get Started
                  <ArrowRight className="h-4 w-4" />
                </Button>
              </Link>
              <a href="#features">
                <Button size="lg" variant="outline">
                  Explore Features
                </Button>
              </a>
            </div>
          </motion.div>
        </div>
      </section>

      {/* Product Features */}
      <section id="features" className="py-20">
        <div className="mx-auto max-w-6xl px-4 sm:px-6">
          <div className="max-w-2xl">
            <h2 className="text-2xl font-bold tracking-tight sm:text-3xl">
              Built for deep document intelligence
            </h2>
            <p className="mt-2 text-sm text-muted-foreground sm:text-base">
              Combining NotebookLM-grade source grounding with an autonomous LangGraph reasoning pipeline.
            </p>
          </div>
          <div className="mt-10 grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
            {FEATURES.map((f) => {
              const Icon = f.icon;
              return (
                <Card key={f.title} className="p-6 transition-shadow hover:shadow-md">
                  <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-indigo-500/10 text-indigo-600 dark:text-indigo-400">
                    <Icon className="h-5 w-5" />
                  </div>
                  <h3 className="mt-4 text-base font-semibold">{f.title}</h3>
                  <p className="mt-2 text-sm leading-relaxed text-muted-foreground">{f.desc}</p>
                </Card>
              );
            })}
          </div>
        </div>
      </section>

      {/* How It Works */}
      <section id="how-it-works" className="border-y border-border/60 bg-muted/30 py-20">
        <div className="mx-auto max-w-6xl px-4 sm:px-6">
          <div className="text-center max-w-2xl mx-auto">
            <h2 className="text-2xl font-bold tracking-tight sm:text-3xl">How It Works</h2>
            <p className="mt-2 text-sm text-muted-foreground sm:text-base">
              From raw files to citation-verified answers in three automated stages.
            </p>
          </div>
          <div className="mt-12 grid gap-6 md:grid-cols-3">
            {[
              {
                step: "01",
                title: "Upload & Organize",
                desc: "Drag and drop PDFs, DOCX, TXT, or CSV files into dedicated Knowledge Bases.",
              },
              {
                step: "02",
                title: "Embed & Index Locally",
                desc: "Text is split with overlap, embedded via Sentence Transformers, and indexed in ChromaDB.",
              },
              {
                step: "03",
                title: "Converse with Citations",
                desc: "Ask questions or compare files. Inspect every claim through clickable source citations.",
              },
            ].map((item) => (
              <Card key={item.step} className="p-6">
                <span className="font-mono text-xs font-semibold text-indigo-500">{item.step}</span>
                <h3 className="mt-2 text-lg font-semibold">{item.title}</h3>
                <p className="mt-2 text-sm text-muted-foreground leading-relaxed">{item.desc}</p>
              </Card>
            ))}
          </div>
        </div>
      </section>

      {/* RAG Architecture & Agentic AI */}
      <section id="architecture" className="py-20">
        <div className="mx-auto max-w-6xl px-4 sm:px-6 grid gap-8 lg:grid-cols-2">
          <Card className="p-7">
            <div className="flex items-center gap-2.5 text-indigo-500">
              <Database className="h-5 w-5" />
              <span className="text-xs font-semibold uppercase tracking-wider">Dual RAG Engine</span>
            </div>
            <h3 className="mt-3 text-xl font-bold">Traditional & Agentic RAG Modes</h3>
            <p className="mt-2 text-sm text-muted-foreground leading-relaxed">
              Switch seamlessly between fast single-pass Vector RAG and multi-step LangGraph
              self-correcting Agentic RAG—both backed by local Hugging Face embeddings and OpenRouter LLMs.
            </p>
            <ul className="mt-5 space-y-2.5 text-sm">
              {[
                "Identical Sentence-Transformer model for indexing and querying",
                "Strict user_id, knowledge_base_id, and document_id Chroma filters",
                "Exponential-backoff retries and model switching via OpenRouter",
              ].map((pt) => (
                <li key={pt} className="flex items-start gap-2.5">
                  <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-500" />
                  <span>{pt}</span>
                </li>
              ))}
            </ul>
          </Card>

          <Card className="p-7">
            <div className="flex items-center gap-2.5 text-violet-500">
              <Workflow className="h-5 w-5" />
              <span className="text-xs font-semibold uppercase tracking-wider">
                LangGraph StateGraph
              </span>
            </div>
            <h3 className="mt-3 text-xl font-bold">8-Node Agentic Workflow</h3>
            <p className="mt-2 text-sm text-muted-foreground leading-relaxed">
              Conditional edges prevent hallucinations and recover from weak search results with
              bounded retries.
            </p>
            <div className="mt-5 grid grid-cols-2 gap-2.5">
              {AGENT_NODES.map((node) => (
                <div
                  key={node}
                  className="flex items-center gap-2 rounded-xl border border-border bg-background/70 px-3 py-2 text-xs font-medium"
                >
                  <GitBranch className="h-3.5 w-3.5 text-indigo-500 shrink-0" />
                  <span>{node}</span>
                </div>
              ))}
            </div>
          </Card>
        </div>
      </section>

      {/* Technology Stack */}
      <section className="border-y border-border/60 bg-muted/30 py-14">
        <div className="mx-auto max-w-6xl px-4 text-center sm:px-6">
          <div className="inline-flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-muted-foreground">
            <Cpu className="h-4 w-4 text-indigo-500" />
            <span>Production Technology Stack</span>
          </div>
          <div className="mt-6 flex flex-wrap justify-center gap-2.5">
            {TECH_STACK.map((tech) => (
              <span
                key={tech}
                className="rounded-xl border border-border bg-card px-4 py-2 text-xs font-medium shadow-sm"
              >
                {tech}
              </span>
            ))}
          </div>
        </div>
      </section>

      {/* Use Cases */}
      <section id="use-cases" className="py-20">
        <div className="mx-auto max-w-6xl px-4 sm:px-6">
          <div className="flex items-center gap-2 text-indigo-500 text-xs font-semibold uppercase tracking-wider">
            <Layers className="h-4 w-4" />
            <span>Use Cases</span>
          </div>
          <h2 className="mt-2 text-2xl font-bold tracking-tight sm:text-3xl">
            Built for teams who rely on accuracy
          </h2>
          <div className="mt-8 grid gap-5 md:grid-cols-3">
            {USE_CASES.map((uc) => (
              <Card key={uc.title} className="p-6">
                <h3 className="text-base font-semibold">{uc.title}</h3>
                <p className="mt-2 text-sm text-muted-foreground leading-relaxed">{uc.desc}</p>
              </Card>
            ))}
          </div>
        </div>
      </section>

      {/* Footer */}
      <footer className="border-t border-border py-8">
        <div className="mx-auto flex max-w-6xl flex-col items-center justify-between gap-4 px-4 text-xs text-muted-foreground sm:flex-row sm:px-6">
          <div className="flex items-center gap-2 font-medium text-foreground">
            <Sparkles className="h-4 w-4 text-indigo-500" />
            <span>IntelliDoc AI – Intelligent Document Assistant</span>
          </div>
          <p>Powered by SuyashXAI</p>
        </div>
      </footer>
    </div>
  );
};
