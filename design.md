# Resume Validator & Optimizer - System Design

## Executive Summary

A production-grade agentic workflow that validates resumes against job descriptions, identifies gaps, and generates specific, actionable improvement suggestions using LangGraph, LangChain, and RAG (Retrieval Augmented Generation).

**Architecture Pattern:** LangGraph State Machine with conditional feedback loops  
**LLM Backend:** NVIDIA NIM (meta/llama-3.1-70b-instruct)  
**Knowledge Base:** FAISS vector store with curated HR best practices  
**Rate Management:** 40 RPM limit with exponential backoff + jitter  
**Output Format:** Structured Pydantic models (JSON-serializable)

---

## System Architecture

### Data Flow Diagram

```
┌─────────────────────────────────────────────────────────────────┐
│                     RESUME VALIDATOR WORKFLOW                   │
│                       (LangGraph State Machine)                  │
└─────────────────────────────────────────────────────────────────┘

INPUT LAYER
├── resume_pdf: PDF file path
└── job_description: Text input

                        ↓

NODE 1: PDF_PARSER
├─ Responsibility: Extract & clean resume text
├─ Input: resume_pdf (binary)
├─ Process: pypdf/pdfplumber extraction
├─ Output: resume_text (str), resume_extracted (bool)
└─ LLM Calls: 0

                        ↓

NODE 2: JD_ANALYZER
├─ Responsibility: Parse JD into structured components
├─ Input: job_description (text), resume_text (context)
├─ Process: NVIDIA NIM prompt → structured extraction
├─ Output: ParsedJD (Pydantic) with:
│   ├─ required_skills: List[str]
│   ├─ required_experience: str
│   ├─ certifications: List[str]
│   ├─ keywords: List[str]
│   ├─ nice_to_have: List[str]
│   └─ compensation_range: Optional[str]
└─ LLM Calls: 1 (NVIDIA NIM)

                        ↓

NODE 3: KNOWLEDGE_RETRIEVAL (RAG)
├─ Responsibility: Fetch HR best practices from vector store
├─ Input: resume_parsed (dict), jd_parsed (ParsedJD)
├─ Process:
│   ├─ Embed (resume_skills + jd_requirements)
│   ├─ Query FAISS vector store
│   └─ Retrieve top-K best practices (k=5)
├─ Output: retrieved_practices: List[str]
└─ LLM Calls: 0 (only embedding via sentence-transformers)

                        ↓

NODE 4: GAP_ANALYST
├─ Responsibility: Core analysis - identify gaps & generate suggestions
├─ Input:
│   ├─ resume_parsed: dict
│   ├─ jd_parsed: ParsedJD
│   └─ retrieved_practices: List[str]
├─ Process: NVIDIA NIM analysis prompt
├─ Output: GapAnalysis (Pydantic) with:
│   ├─ missing_skills: List[str]
│   ├─ experience_gaps: str
│   ├─ formatting_issues: List[str]
│   ├─ alignment_score: float (0-100)
│   ├─ alignment_breakdown: dict
│   │   ├─ technical_skills: float
│   │   ├─ domain_experience: float
│   │   ├─ certifications: float
│   │   └─ formatting: float
│   └─ suggestions: List[Suggestion]
└─ LLM Calls: 1 (NVIDIA NIM)

                        ↓

NODE 5: FINAL_REVIEWER
├─ Responsibility: Quality gate - validate suggestion specificity
├─ Input:
│   ├─ gap_analysis: GapAnalysis
│   ├─ suggestions: List[Suggestion]
│   ├─ loop_count: int
│   └─ retrieved_practices: List[str]
├─ Process: NVIDIA NIM evaluation prompt
├─ Output: ValidatorReport (Pydantic) with:
│   ├─ is_specific_enough: bool
│   ├─ quality_score: float (0-100)
│   ├─ quality_feedback: str
│   ├─ final_suggestions: List[Suggestion] (refined)
│   ├─ alignment_score: float
│   ├─ gap_analysis: GapAnalysis
│   ├─ confidence_score: float
│   └─ processing_metadata: ProcessingMetadata
└─ LLM Calls: 1 (NVIDIA NIM)

                        ↓

CONDITIONAL EDGE LOGIC
├─ If is_specific_enough == True:
│   └─ Route to OUTPUT
├─ Else if loop_count < MAX_LOOPS (3):
│   └─ LOOP BACK to GAP_ANALYST with feedback
│       ├─ Pass: quality_feedback from Final_Reviewer
│       ├─ Increment loop_count
│       └─ Re-analyze with refinement prompt
└─ Else (loop_count >= 3):
    └─ OUTPUT (fail gracefully)

                        ↓

OUTPUT LAYER
└─ ValidatorReport (Pydantic) with:
    ├─ alignment_score: float
    ├─ alignment_breakdown: dict
    ├─ summary: str
    ├─ gap_analysis: GapAnalysis
    ├─ final_suggestions: List[Suggestion]
    ├─ confidence_score: float
    └─ processing_metadata: dict
        ├─ total_loops: int
        ├─ llm_calls: int
        ├─ processing_time_seconds: float
        └─ model_used: str
```

---

## Shared State Machine

All nodes communicate through a **single immutable state object** (LangGraph convention):

```python
@dataclass
class ResumeValidatorState:
    # === INPUT PHASE ===
    resume_pdf_path: str = ""           # Path to resume PDF
    job_description: str = ""           # Raw JD text

    # === EXTRACTION PHASE ===
    resume_text: str = ""               # Extracted resume text
    resume_extracted: bool = False      # Extraction success flag

    # === PARSING PHASE ===
    resume_parsed: dict = field(default_factory=dict)      # Structured resume
    jd_parsed: ParsedJD = None                              # Parsed job description

    # === RAG PHASE ===
    retrieved_practices: list = field(default_factory=list)  # Best practices from vector store

    # === ANALYSIS PHASE ===
    gap_analysis: GapAnalysis = None    # Gap findings
    suggestions: list = field(default_factory=list)        # Raw suggestions
    alignment_score: float = 0.0        # Overall alignment (0-100)

    # === VALIDATION PHASE ===
    quality_feedback: str = ""          # Feedback from Final_Reviewer
    specificity_check: bool = False     # Quality gate result
    final_suggestions: list = field(default_factory=list)  # Refined suggestions

    # === CONTROL FLOW ===
    loop_count: int = 0                 # Track refinement loops
    max_loops: int = 3                  # Max refinement attempts

    # === OUTPUT PHASE ===
    final_report: ValidatorReport = None  # Final JSON output
    error: str = ""                     # Error message if any
```

**Why single state?**

- ✅ All node dependencies explicit
- ✅ Easy to debug (print state after each node)
- ✅ Simple to test (mock state, call node)
- ✅ Built-in for LangGraph best practices

---

## Node Specifications

### Node 1: PDF_Parser

**Purpose:** Extract text from resume PDF

**Consumes:**

- `resume_pdf_path` (str): File path

**Produces:**

- `resume_text` (str): Cleaned, extracted text
- `resume_extracted` (bool): True if successful

**Logic:**

```
1. Load PDF using pypdf or pdfplumber
2. Extract all text from all pages
3. Clean whitespace, normalize line breaks
4. Return extracted text
```

**No LLM involvement** ✓  
**Error Handling:** If PDF unreadable, set `error` and halt workflow

---

### Node 2: JD_Analyzer

**Purpose:** Parse job description into structured components

**Consumes:**

- `job_description` (str): Raw JD text
- `resume_text` (str): For context (optional embedding context)

**Produces:**

- `jd_parsed` (ParsedJD): Structured JD with:
  - `required_skills`: List of required technical skills
  - `required_experience`: Years + domain description
  - `certifications`: Required/preferred certs
  - `keywords`: Important keywords extracted
  - `nice_to_have`: Preferred (non-required) skills
  - `compensation_range`: Optional salary info
  - `job_title`: Extracted job title

**LLM Prompt Template:**

```
Extract the following structured data from the job description:
- Required technical skills (list)
- Required years of experience and domain
- Required certifications
- Important keywords
- Nice-to-have skills
- Compensation range if mentioned
- Job title

Respond ONLY with valid JSON matching the ParsedJD schema.
```

**LLM Provider:** NVIDIA NIM (meta/llama-3.1-70b-instruct)  
**Retry Logic:** Exponential backoff on 429 (rate limit), max 3 retries

---

### Node 3: Knowledge_Retrieval

**Purpose:** Augment gap analysis with curated HR best practices

**Consumes:**

- `resume_parsed` (dict): Structured resume
- `jd_parsed` (ParsedJD): Parsed job description

**Produces:**

- `retrieved_practices` (List[str]): Top-5 relevant best practices

**Logic:**

```
1. Create embedding query: concatenate(resume_skills, jd_requirements)
2. Use sentence-transformers to embed query
3. Query FAISS index with top_k=5
4. Retrieve practice documents
5. Return as list of strings
```

**Vector Store:** FAISS (local, ~100 best practices docs)  
**Embedding Model:** sentence-transformers/all-MiniLM-L6-v2 (lightweight, free)  
**No LLM involved** ✓

---

### Node 4: Gap_Analyst

**Purpose:** Analyze gaps between resume and JD; generate suggestions

**Consumes:**

- `resume_parsed` (dict): Structured resume
- `jd_parsed` (ParsedJD): Parsed JD
- `retrieved_practices` (List[str]): Best practices from RAG

**Produces:**

- `gap_analysis` (GapAnalysis): Core analysis object with:
  - `missing_skills`: List of required skills not on resume
  - `experience_gaps`: Description of experience mismatches
  - `formatting_issues`: Resume structure/formatting problems
  - `alignment_score` (float): Overall 0-100
  - `alignment_breakdown` (dict): Breakdown by category (technical, domain, etc.)
  - `suggestions` (List[Suggestion]): Specific, actionable improvements

**LLM Prompt Template:**

```
You are an expert HR professional and resume optimizer.

Resume (parsed):
[INSERT resume_parsed JSON]

Job Description (parsed):
[INSERT jd_parsed JSON]

Best Practices Reference:
[INSERT retrieved_practices joined by newlines]

Task:
1. Identify missing skills from the resume that are required by the JD
2. Identify experience gaps (years, domain misalignment)
3. Identify formatting/structural issues
4. Calculate alignment score (0-100) across:
   - Technical skills match (%)
   - Domain experience alignment (%)
   - Certification alignment (%)
   - Overall alignment (%)

5. Generate 3-5 specific, actionable suggestions that:
   - Reference the best practices where applicable
   - Include WHY each suggestion matters
   - Indicate priority (high/medium/low)

Respond ONLY with valid JSON matching the GapAnalysis schema.
```

**LLM Provider:** NVIDIA NIM  
**Retry Logic:** Exponential backoff, max 3 retries

---

### Node 5: Final_Reviewer

**Purpose:** Quality gate—ensure suggestions are specific and actionable

**Consumes:**

- `gap_analysis` (GapAnalysis): From Gap_Analyst
- `suggestions` (List[Suggestion]): Generated suggestions
- `loop_count` (int): Current refinement iteration
- `quality_feedback` (str): Empty first time, feedback on retry

**Produces:**

- `specificity_check` (bool): True if suggestions are specific enough
- `final_suggestions` (List[Suggestion]): Refined suggestions if needed
- `quality_feedback` (str): Detailed evaluation
- `final_report` (ValidatorReport): Complete output if approved

**LLM Prompt Template (First Pass):**

```
Evaluate the following suggestions for specificity and actionability:

[INSERT suggestions JSON]

For EACH suggestion, evaluate:
1. Is it specific? (Not vague like "improve your resume")
2. Is it actionable? (Can the candidate actually do it?)
3. Does it reference industry best practices?
4. Is the priority clear?

If ANY suggestion fails these criteria, mark it for refinement.
Respond with JSON indicating:
- is_specific_enough: bool
- refinement_needed: List[str] (which suggestions need work)
- quality_feedback: str
```

**LLM Prompt Template (Refinement - if loop_count > 0):**

```
The following suggestions were deemed not specific enough:
[Previous feedback]

Please REFINE the suggestions to be:
- More concrete (include specific actions, tools, resources)
- More measurable (include success metrics if possible)
- Better tied to best practices

Respond ONLY with JSON matching the ValidatorReport schema.
```

**Routing Logic:**

```
if is_specific_enough == True:
    → Output final_report
elif loop_count < max_loops:
    → Loop back to Gap_Analyst
    → Pass quality_feedback for context
    → Increment loop_count
else:
    → Output final_report (fail gracefully)
```

**LLM Provider:** NVIDIA NIM  
**Retry Logic:** Exponential backoff, max 3 retries

---

## Pydantic Models (Structured Output)

All responses are strongly typed:

```python
class ParsedJD(BaseModel):
    job_title: str
    required_skills: List[str]
    required_experience: str
    certifications: List[str]
    keywords: List[str]
    nice_to_have: List[str]
    compensation_range: Optional[str] = None

class Suggestion(BaseModel):
    id: str  # Unique identifier
    type: Literal["skill", "experience", "certification", "formatting"]
    gap: str  # What's missing
    recommendation: str  # What to do about it
    impact: str  # Why it matters
    best_practice_reference: Optional[str]  # From RAG
    priority: Literal["high", "medium", "low"]
    implementation_tips: Optional[str] = None

class GapAnalysis(BaseModel):
    missing_skills: List[str]
    experience_gaps: str
    formatting_issues: List[str]
    alignment_score: float  # 0-100
    alignment_breakdown: dict  # {category: percentage}
    suggestions: List[Suggestion]

class ValidatorReport(BaseModel):
    is_specific_enough: bool
    quality_score: float  # 0-100
    quality_feedback: str
    refinement_items: List[str] = []
    final_suggestions: List[Suggestion]
    alignment_score: float
    alignment_breakdown: dict
    summary: str
    gap_analysis: GapAnalysis
    confidence_score: float
    processing_metadata: dict
```

---

## Rate Limiting Strategy

**Constraint:** 40 RPM (requests per minute) = 1.5 requests per second

**Total LLM Calls Per Workflow:**

- JD_Analyzer: 1 call
- Gap_Analyst: 1-3 calls (1 + up to 2 refinements)
- Final_Reviewer: 1 call
- **Total: 3-5 calls per workflow**

**Exponential Backoff Implementation:**

```python
base_delay = 1.5  # seconds (safe for 40 RPM)

on_429_error:
    delay = min(
        60,  # max delay
        base_delay * (2 ** attempt_number)  # exponential
    ) + random(0, 1)  # jitter

    wait(delay)
    retry()

max_retries_per_node = 3
```

**Middleware:** LangChain's `RateLimitHandler` wraps all NVIDIA NIM calls

---

## Error Handling

| Error                  | Node       | Handling                           |
| ---------------------- | ---------- | ---------------------------------- |
| PDF unreadable         | PDF_Parser | Set error, halt                    |
| LLM rate limited (429) | Any        | Exponential backoff, max 3 retries |
| LLM invalid JSON       | Any        | Retry with clearer schema          |
| LLM timeout            | Any        | Fallback to default response       |
| Bad resume_pdf_path    | PDF_Parser | Raise early                        |

---

## File Structure

```
Resume_Matcher/
├── design.md                      # This file
├── .env.example                   # Environment variables template
├── .env                           # (gitignored) Actual secrets
├── requirements.txt               # Python dependencies
├── config.py                      # Configuration management
│
├── src/
│   ├── __init__.py
│   ├── models/
│   │   ├── __init__.py
│   │   └── schemas.py            # Pydantic models (ParsedJD, Suggestion, etc.)
│   │
│   ├── providers/
│   │   ├── __init__.py
│   │   └── nvidia_nim.py         # NVIDIA NIM wrapper with rate limiting
│   │
│   ├── nodes/
│   │   ├── __init__.py
│   │   ├── pdf_parser.py         # Node 1
│   │   ├── jd_analyzer.py        # Node 2
│   │   ├── knowledge_retrieval.py # Node 3
│   │   ├── gap_analyst.py        # Node 4
│   │   └── final_reviewer.py     # Node 5
│   │
│   ├── rag/
│   │   ├── __init__.py
│   │   ├── vector_store.py       # FAISS operations
│   │   └── best_practices.py     # Sample HR best practices
│   │
│   └── workflow.py               # LangGraph state machine assembly
│
├── data/
│   ├── best_practices/
│   │   ├── skill_development.txt
│   │   ├── formatting_guidelines.txt
│   │   ├── experience_tips.txt
│   │   └── ... (sample docs)
│   └── vector_store/
│       └── faiss_index.bin       # Persisted FAISS index
│
├── tests/
│   ├── __init__.py
│   ├── test_nodes.py
│   ├── test_workflow.py
│   └── sample_inputs/
│       ├── sample_resume.pdf
│       └── sample_jd.txt
│
└── main.py                        # Entry point / CLI
```

---

## Key Design Decisions

| Decision                                            | Rationale                                                                     |
| --------------------------------------------------- | ----------------------------------------------------------------------------- |
| **LangGraph State Machine**                         | Explicit control flow; easy to debug; standard for agentic workflows          |
| **Single state object**                             | All dependencies transparent; single source of truth                          |
| **Conditional loop (Final_Reviewer → Gap_Analyst)** | Iterative refinement ensures specificity; aligns with human feedback patterns |
| **FAISS (local vector store)**                      | Zero cost; no external API; embeddings cached; fast retrieval                 |
| **Sentence-transformers (free embeddings)**         | Lightweight; runs locally; no rate limits                                     |
| **Pydantic models**                                 | Type safety; JSON serialization; IDE autocomplete; API contracts              |
| **Exponential backoff**                             | Respects rate limits; reduces thundering herd                                 |
| **Max 3 loops**                                     | Prevents infinite refinement; graceful degradation                            |

---

## Next Steps (Phase 3)

1. ✅ Create `.env.example` + setup instructions
2. ✅ Implement `provider.py` (NVIDIA NIM wrapper)
3. ✅ Create `requirements.txt` with all dependencies
4. ✅ Scaffold directory structure
5. Create Pydantic models (`src/models/schemas.py`)
6. Create sample HR best practices (`data/best_practices/`)
7. Build FAISS vector store (`src/rag/vector_store.py`)
8. Implement each node

---

## Appendix: Glossary

- **LangGraph:** Orchestration framework for multi-step LLM workflows with state management
- **RAG:** Retrieval Augmented Generation—augment LLM with external knowledge base
- **FAISS:** Facebook's fast similarity search library (local vector DB)
- **Pydantic:** Python type validation library (dataclass alternative with JSON)
- **NVIDIA NIM:** NVIDIA Inference Microservices (API endpoint for open models)
- **Exponential backoff:** Retry strategy that doubles wait time after each failure
- **State machine:** System with discrete states and defined transitions between them

1. PDF_Parser Node
   └─ Extracts resume text from PDF
   └─ Outputs: resume_text, resume_extracted=True

2. JD_Analyzer Node  
   └─ Parses job description, extracts skills/requirements
   └─ Outputs: jd_parsed (ParsedJD model with required_skills, etc.)

3. ★ Knowledge_Retrieval Node ← RAG HAPPENS HERE
   ├─ Input: resume_text + jd_parsed
   ├─ Action: Create query embedding from resume+JD context
   ├─ Query FAISS index: "Find best practices relevant to this resume and job"
   ├─ Output: retrieved_practices (List[str]) — top 5 matching documents
   └─ This is the AUGMENTATION step

4. Gap_Analyst Node
   ├─ Input: resume_text + jd_parsed + retrieved_practices ← USES RAG OUTPUT
   ├─ LLM Prompt includes the retrieved best practices as context
   ├─ Output: gap_analysis (GapAnalysis model with specific suggestions)
   └─ Suggestions are grounded in actual best practices

5. Final_Reviewer Node
   └─ Reviews quality, decides if loop continues or ends
