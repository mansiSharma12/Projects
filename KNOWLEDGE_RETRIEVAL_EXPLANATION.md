"""
PHASE 3, STEP 3: KNOWLEDGE_RETRIEVAL MODULE EXPLANATION

This document explains how the Knowledge_Retrieval node works,
how it integrates with the workflow, and why it's the key to grounded recommendations.
"""

================================================================================
OVERVIEW: What is Knowledge_Retrieval?
================================================================================

Knowledge_Retrieval is Node #3 in your 5-node workflow.

It's where RAG (Retrieval Augmented Generation) happens:
┌─────────────────────────────────────────────────┐
│ Resume Text + Job Description │
│ ↓ │
│ [Query FAISS Vector Store] │
│ ↓ │
│ Top 5 Most Similar Best Practices │
│ ↓ │
│ Pass to Gap_Analyst with context │
└─────────────────────────────────────────────────┘

================================================================================
FUNCTION 1: create_query_for_rag()
================================================================================

Purpose:
Convert resume + job description into a query string for vector search.

Why we need it:
FAISS doesn't understand "resume" or "job description" by default.
We need to combine both signals into a single query string that captures:

- What the candidate has (resume)
- What the job requires (job description)

INPUT: ResumeValidatorState
──────────────────────────────────────────────────

state.resume_text = """
Senior Software Engineer
Python, Django, FastAPI, PostgreSQL, AWS
Built scalable REST APIs, microservices
5+ years experience
"""

state.jd_parsed = ParsedJD(
job_title="Senior Python Engineer",
required_skills=["Python", "AWS", "Docker", "PostgreSQL"],
required_experience="5+ years",
keywords=["microservices", "DevOps"]
)

FUNCTION LOGIC:
───────────────────────────────────────────────────

Step 1: Extract resume snippet
resume_snippet = "Senior Software Engineer Python, Django, FastAPI,
PostgreSQL, AWS Built scalable REST API..."
(First 500 chars, removes newlines)

Step 2: Extract job description parts
job_title = "Senior Python Engineer"
skills = "Python, AWS, Docker, PostgreSQL"
experience = "5+ years"
keywords = "microservices, DevOps"

Step 3: Combine all parts
combined_query = "Resume: Senior Software Engineer Python, Django...
Job description: Job: Senior Python Engineer
Skills needed: Python, AWS, Docker, PostgreSQL
Experience: 5+ years Keywords: microservices, DevOps"

OUTPUT: Query String
──────────────────────────────────────────────────

"Resume: Senior Software Engineer Python, Django, FastAPI, PostgreSQL, AWS
Built scalable REST APIs, microservices 5+ years experience. Job description:
Job: Senior Python Engineer Skills needed: Python, AWS, Docker, PostgreSQL
Experience: 5+ years Keywords: microservices, DevOps"

This query will be embedded and compared to all 6 best practice documents!

WHY THIS QUERY IS EFFECTIVE:
──────────────────────────────────────────────────

Without explicit skill matching, this query's embedding will be similar to:

✅ "Technical Skills Highlighting" doc
(mentions Python, explicit skill naming, framework terminology)

✅ "Quantifiable Impact and Metrics" doc
(mentions "Built scalable" suggests need for metrics)

✅ "ATS Optimization and Keywords" doc
(contains "AWS", "Python", keyword matching strategy)

❌ Less similar to unrelated docs

================================================================================
FUNCTION 2: knowledge_retrieval_node()
================================================================================

Purpose:
Main LangGraph node that orchestrates RAG retrieval.

Input: ResumeValidatorState

- resume_text: Extracted from PDF
- jd_parsed: Parsed job description
- All other fields from previous nodes

Output: Dict[str, Any]

- retrieved_practices: List[str] of top 5 best practice documents
- (Plus error field if something fails)

STEP-BY-STEP EXECUTION:
──────────────────────────────────────────────────

Step 1: Validate inputs
if not state.resume_text:
return {"retrieved_practices": []}

Checks: Do we have a resume to analyze?
If no → Can't retrieve relevant practices, return empty

Step 2: Create query
query = create_query_for_rag(state)

Converts resume + JD into searchable query string
Log: "Created RAG query (342 chars)"

Step 3: Get vector store
vector_store = get_vector_store()

Lazy loads FAISS if not already loaded
Retrieves singleton instance (same one for all nodes)

Step 4: Search FAISS index
retrieved = vector_store.search(query, k=5)

Query embedding is compared to all 6 practice embeddings
Returns top 5 most similar practices
Log: "Retrieved 5 best practice documents"

Step 5: Store in state
state.retrieved_practices = retrieved

Stores list of practice texts in state for Gap_Analyst to access
Example:
state.retrieved_practices = [
"BEST PRACTICE: Technical Skills Highlighting\n...",
"BEST PRACTICE: Quantifiable Impact and Metrics\n...",
"BEST PRACTICE: ATS Optimization and Keywords\n...",
"BEST PRACTICE: Experience Descriptions and Achievements\n...",
"BEST PRACTICE: Resume Formatting and Structure\n..."
]

Step 6: Return updated state
return {"retrieved_practices": retrieved}

LangGraph merges this into the workflow state

ERROR HANDLING:
──────────────────────────────────────────────────

try: # All the retrieval logic
retrieved = vector_store.search(query, k=5)
except Exception as e: # Don't crash the workflow
state.retrieved_practices = []
state.error = f"Knowledge retrieval failed: {str(e)}"
return {"retrieved_practices": [], "error": state.error}

Why soft error handling?

- Workflow should continue even if RAG fails
- Gap_Analyst can work without practices (fallback behavior)
- Error is logged for debugging

EXECUTION TIME:
──────────────────────────────────────────────────

create_query_for_rag(): ~5ms (string concatenation)
get_vector_store(): ~0ms (singleton already loaded from JD_Analyzer)
vector_store.search(): ~20-50ms (FAISS similarity search)
state storage: ~1ms (dictionary assignment)

TOTAL: ~30-60ms per resume ✅ VERY FAST

================================================================================
FUNCTION 3: format_practices_for_prompt()
================================================================================

Purpose:
Convert list of practice documents into LLM-friendly formatted string.

Why we need it:
Raw practice documents are 3000+ characters each.
LLM prompt tokens are expensive.
We need to extract key points and format nicely.

INPUT: practices = [
"BEST PRACTICE: Technical Skills Highlighting\n\nOVERVIEW:\n...",
"BEST PRACTICE: Quantifiable Impact and Metrics\n\nOVERVIEW:\n...",
...
]

PROCESSING:
──────────────────────────────────────────────────

For each practice document:

1. Extract title (first line)
   title = "BEST PRACTICE: Technical Skills Highlighting"

2. Extract first 10 key lines (skip empty lines and headers)
   key_points = [
   "Use the exact names of technologies and frameworks.",
   "✓ CORRECT: Python, React, PostgreSQL, AWS Lambda, Docker",
   "✗ WRONG: 'programming languages', 'web frameworks'",
   ...
   ]

3. Take first 3 key points (most impactful)
   extracted = key_points[:3]

4. Format with practice number
   formatted += "[Practice 1]\n"
   formatted += "BEST PRACTICE: Technical Skills Highlighting\n\n"
   formatted += "\n".join(extracted)

OUTPUT: Formatted String
──────────────────────────────────────────────────

BEST PRACTICES CONTEXT:

[Practice 1]
BEST PRACTICE: Technical Skills Highlighting

Use the exact names of technologies and frameworks.
✓ CORRECT: Python, React, PostgreSQL, AWS Lambda, Docker
✗ WRONG: 'programming languages', 'web frameworks'

[Practice 2]
BEST PRACTICE: Quantifiable Impact and Metrics

"Increased sales" sounds good. "Increased sales by 35%" proves impact.
"Reduced costs by $50K annually" is better than "optimized costs".
Numbers create immediacy. They make claims verifiable and impressive.

...

This is what gets embedded in the Gap_Analyst's system prompt!

WHY THIS FORMAT IS GOOD:
──────────────────────────────────────────────────

✅ Concise: Only key points, not entire documents
✅ LLM-readable: Numbered sections, clear structure
✅ Contextual: Includes examples and explanations
✅ Token-efficient: ~500-600 tokens vs 3000+ for full docs
✅ Actionable: LLM can reference specific practices

================================================================================
FUNCTION 4: get_practice_titles()
================================================================================

Purpose:
Extract just the titles from practice documents.

Use case:
Logging, debugging, understanding what was retrieved.

Example:

INPUT: practices = ["BEST PRACTICE: Technical Skills...", "BEST PRACTICE: Metrics..."]

OUTPUT: ["BEST PRACTICE: Technical Skills Highlighting",
"BEST PRACTICE: Quantifiable Impact and Metrics"]

Used in:

- Logging: "Retrieved 5 practices: [list of titles]"
- Debugging: See what FAISS matched without reading full docs
- UI display: Show user which practices were used

================================================================================
WORKFLOW INTEGRATION: How It All Fits Together
================================================================================

BEFORE Knowledge_Retrieval:
──────────────────────────────────────────────────

State after JD_Analyzer:
{
resume_pdf_path: "sample.pdf",
job_description: "Senior Python Engineer",
resume_text: "Python, Django, AWS...", ✓ Extracted
resume_extracted: True, ✓ Set
jd_parsed: ParsedJD(...), ✓ Parsed
retrieved_practices: [], ← EMPTY (no RAG yet)
gap_analysis: None,
...
}

Knowledge_Retrieval Node:
──────────────────────────────────────────────────

1. Takes state with resume_text + jd_parsed
2. Creates query: "Resume: Python, Django... Job: Python, AWS..."
3. Queries FAISS with this query
4. Gets back 5 most similar documents
5. Stores in state.retrieved_practices

AFTER Knowledge_Retrieval:
──────────────────────────────────────────────────

State passed to Gap_Analyst:
{
resume_pdf_path: "sample.pdf",
job_description: "Senior Python Engineer",
resume_text: "Python, Django, AWS...",
resume_extracted: True,
jd_parsed: ParsedJD(...),
retrieved_practices: [ ← NOW POPULATED!
"BEST PRACTICE: Technical Skills...",
"BEST PRACTICE: Quantifiable Impact...",
"BEST PRACTICE: ATS Optimization...",
"BEST PRACTICE: Experience Descriptions...",
"BEST PRACTICE: Certifications..."
],
gap_analysis: None,
...
}

Gap_Analyst Uses Retrieved Practices:
──────────────────────────────────────────────────

LLM System Prompt to Gap_Analyst includes:

"""
You are a resume analyzer. Analyze the resume against the job description.

BEST PRACTICES CONTEXT:

[Practice 1]
BEST PRACTICE: Technical Skills Highlighting
Use the exact names of technologies and frameworks...

[Practice 2]
BEST PRACTICE: Quantifiable Impact and Metrics
Replace result-focused language with metric-focused language...

[Practice 3]
...

Using these best practices, what gaps exist in this resume?
Provide specific, actionable suggestions that reference these practices.
"""

Example Gap_Analyst output (WITH RAG context):

Gap: "Missing quantified impact in achievements"
Recommendation: "Add metrics to experience bullets. Example: 'Built REST
API serving 1M+ daily requests' instead of just 'Built REST API'"
Best Practice Reference: "See Quantifiable Impact and Metrics for examples"
Priority: High

WITHOUT RAG (for comparison):

Gap: "Experience section needs improvement"
Recommendation: "Add more details to your bullet points"
(Vague, not actionable, no reference to best practices)

================================================================================
KEY INSIGHT: Why RAG Makes Recommendations Better
================================================================================

WITHOUT RAG:
────────────

Gap_Analyst LLM gets:
✓ Resume text
✓ Job description
✗ No domain knowledge (HR best practices)

Result:

- Generic suggestions ("improve your resume")
- No specific examples
- Suggestions might contradict actual best practices
- No credibility (how would candidate know why?)

WITH RAG (what we're building):
─────────────────────────────────

Gap_Analyst LLM gets:
✓ Resume text
✓ Job description
✓ Curated HR best practices relevant to this specific resume

Result:

- Specific suggestions ("Add metrics like 'reduced latency by 45%'")
- Real examples from best practices
- Suggestions grounded in industry standards
- Credibility ("According to HR best practices on quantifying impact...")

================================================================================
TESTING: Run the Knowledge_Retrieval Node
================================================================================

File: src/nodes/knowledge_retrieval.py

To test the node:

```bash
python -m src.nodes.knowledge_retrieval
```

What it does:

1. Creates sample ResumeValidatorState
2. Runs knowledge_retrieval_node()
3. Displays retrieved practice titles
4. Shows formatted practices

Expected output:

```
════════════════════════════════════════════════════════════
KNOWLEDGE RETRIEVAL NODE TEST
════════════════════════════════════════════════════════════

RETRIEVED PRACTICES:
────────────────────────────────────────────────────────────
1. BEST PRACTICE: Technical Skills Highlighting
2. BEST PRACTICE: Quantifiable Impact and Metrics
3. BEST PRACTICE: ATS Optimization and Keywords
4. BEST PRACTICE: Experience Descriptions and Achievements
5. BEST PRACTICE: Resume Formatting and Structure

FORMATTED FOR LLM PROMPT:
────────────────────────────────────────────────────────────
BEST PRACTICES CONTEXT:

[Practice 1]
BEST PRACTICE: Technical Skills Highlighting

Use the exact names of technologies and frameworks.
✓ CORRECT: Python, React, PostgreSQL, AWS Lambda, Docker
✗ WRONG: 'programming languages', 'web frameworks'
...
```

================================================================================
NEXT STEPS (PHASE 4)
================================================================================

Now that Knowledge_Retrieval is implemented, we're ready for Phase 4:

The 5 Workflow Nodes (in order):

1. PDF_Parser → Extract resume text from PDF
2. JD_Analyzer → Parse job description requirements
3. Knowledge_Retrieval → ✅ DONE (retrieve relevant practices)
4. Gap_Analyst → Analyze gaps USING retrieved practices
5. Final_Reviewer → Review quality, decide if loop continues

Phase 4 will implement nodes 1, 2, 4, and 5 in the LangGraph workflow.

================================================================================
SUMMARY: What You Now Have
================================================================================

✅ FAISS Vector Store (src/rag/vector_store.py)

- Loads best practices
- Builds semantic index
- Searches by similarity

✅ Knowledge_Retrieval Node (src/nodes/knowledge_retrieval.py)

- Queries vector store
- Integrates with LangGraph workflow
- Formats practices for LLM use

✅ Helper Functions

- create_query_for_rag()
- format_practices_for_prompt()
- get_practice_titles()

This is the foundation for Phase 4: building the complete 5-node LangGraph workflow!
"""
