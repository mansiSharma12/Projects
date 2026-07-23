# PHASE 4, ASSEMBLY: Main Workflow Explanation

## Overview

**Purpose:** Orchestrate all 5 nodes into a single LangGraph state machine

**Architecture:**

- Sequential flow: Node 1 → Node 2 → Node 3 → Node 4 → Node 5
- Conditional loop: Node 5 can route back to Node 4 (max 3 iterations)
- Single entry point: PDF_Parser
- Multiple exit points: END (after Final_Reviewer)

**Execution Flow:**

```
ResumeValidatorState
    ↓
[Node 1: PDF_Parser] ← Extract resume text from PDF
    ↓
[Node 2: JD_Analyzer] ← Parse job description
    ↓
[Node 3: Knowledge_Retrieval] ← Retrieve best practices (RAG)
    ↓
[Node 4: Gap_Analyst] ← Analyze gaps with LLM
    ↓
[Node 5: Final_Reviewer] ← Evaluate quality, decide routing
    ├─ is_specific_enough=True → END (output final report)
    └─ is_specific_enough=False → Loop back to Node 4

Output: ValidatorReport
```

---

## Why LangGraph?

LangGraph provides:

- ✅ **State Management:** ResumeValidatorState flows through nodes
- ✅ **Routing:** Conditional logic (loop back to Gap_Analyst)
- ✅ **Orchestration:** Nodes run in sequence automatically
- ✅ **Persistence:** Can save/load workflow state
- ✅ **Async Support:** Can run nodes in parallel (future enhancement)

Alternative (without LangGraph):

```python
# Manual orchestration - error prone
state = ResumeValidatorState(...)
state = pdf_parser_node(state)
if state.error:
    print(error)
    return
state = jd_analyzer_node(state)
if state.error:
    print(error)
    return
# ... 20+ lines of error handling for each node
```

With LangGraph:

```python
# Automatic orchestration
workflow = get_workflow()
result = workflow.invoke(state)  # All nodes run automatically with error handling
```

---

## Function: `build_workflow()`

**Purpose:** Construct the StateGraph with all nodes and edges

### Step-by-Step

**Step 1: Create StateGraph**

```python
workflow = StateGraph(ResumeValidatorState)
```

Creates a directed graph with ResumeValidatorState as the data structure.

**Step 2: Add Nodes**

```python
workflow.add_node("pdf_parser", pdf_parser_node)
workflow.add_node("jd_analyzer", jd_analyzer_node)
workflow.add_node("knowledge_retrieval", knowledge_retrieval_node)
workflow.add_node("gap_analyst", gap_analyst_node)
workflow.add_node("final_reviewer", final_reviewer_node)
```

Each node is a callable that takes state and returns updated state dict.

**Step 3: Add Sequential Edges**

```python
workflow.add_edge("pdf_parser", "jd_analyzer")
workflow.add_edge("jd_analyzer", "knowledge_retrieval")
workflow.add_edge("knowledge_retrieval", "gap_analyst")
workflow.add_edge("gap_analyst", "final_reviewer")
```

Creates linear path: Node1 → Node2 → Node3 → Node4 → Node5

**Step 4: Add Conditional Edge**

```python
def route_final_reviewer(state: ResumeValidatorState) -> str:
    is_specific_enough = state.get("is_specific_enough", True)
    return "end" if is_specific_enough else "gap_analyst"

workflow.add_conditional_edges(
    "final_reviewer",
    route_final_reviewer,
    {
        "end": END,
        "gap_analyst": "gap_analyst",
    }
)
```

Routes Final_Reviewer output:

- If `is_specific_enough=True`: Go to END
- If `is_specific_enough=False`: Go back to gap_analyst

**Step 5: Set Entry Point**

```python
workflow.set_entry_point("pdf_parser")
```

Workflow starts at PDF_Parser node.

**Result:** Complete LangGraph ready for compilation

---

## Function: `compile_workflow()`

**Purpose:** Convert graph into executable workflow

```python
def compile_workflow(workflow: StateGraph):
    logger.info("Compiling workflow...")
    compiled = workflow.compile()
    logger.info("Workflow compiled successfully")
    return compiled
```

**Why compile?**

- Graph is abstract (definition)
- Compiled version is executable
- Compilation optimizes routing logic

---

## Function: `get_workflow()`

**Convenience:** Build + compile in one call

```python
def get_workflow() -> Any:
    workflow = build_workflow()
    return compile_workflow(workflow)
```

**Usage:**

```python
workflow = get_workflow()
result = workflow.invoke(state)
```

---

## Workflow Execution

### Example: Complete Execution Flow

**Initial State:**

```python
state = ResumeValidatorState(
    resume_pdf_path="resume.pdf",
    job_description="Senior Python Engineer. 5+ years. AWS, Docker...",
)
```

**Execution:**

```python
workflow = get_workflow()
result = workflow.invoke(state)
```

**Step 1: PDF_Parser Node**

```
Input: state.resume_pdf_path = "resume.pdf"

Node runs:
  - Open PDF file
  - Extract text
  - Validate content

Output: state.resume_text = "John Doe\nSenior Developer\n..."
```

**Step 2: JD_Analyzer Node**

```
Input: state.job_description = "Senior Python Engineer..."

Node runs:
  - Create LLM prompt
  - Call NVIDIA NIM
  - Parse JSON response

Output: state.jd_parsed = ParsedJD(
    job_title="Senior Python Engineer",
    required_skills=["Python", "AWS", "Docker", ...],
)
```

**Step 3: Knowledge_Retrieval Node**

```
Input: state.jd_parsed

Node runs:
  - Extract keywords from job description
  - Query FAISS vector database
  - Retrieve top 5 best practices

Output: state.retrieved_practices = [
    "Technical Skills Highlighting",
    "Quantifiable Impact and Metrics",
    ...
]
```

**Step 4: Gap_Analyst Node (Iteration 1)**

```
Input:
  - state.resume_text
  - state.jd_parsed
  - state.retrieved_practices

Node runs:
  - Format data into LLM prompt
  - Include best practices in prompt
  - Call NVIDIA NIM
  - Parse suggestions

Output: state.gap_analysis = GapAnalysis(
    suggestions=[...],
    alignment_score=65,
)
state.loop_count = 1
```

**Step 5: Final_Reviewer Node (Iteration 1)**

```
Input: state.gap_analysis + state.loop_count

Node runs:
  - Evaluate quality (quality_score = 60)
  - Check: is_specific_enough?
    * quality_score=60 < 70 → No
    * loop_count=1 < 3 → Can loop
  - Set is_specific_enough = False

Output: state.is_specific_enough = False
→ CONDITIONAL EDGE: Route to gap_analyst (loop)
```

**Step 6: Gap_Analyst Node (Iteration 2)**

```
Input: Previous state + is_specific_enough=False feedback

Node runs:
  - Same process as iteration 1
  - But LLM sees that previous suggestions were too vague
  - Produces more specific suggestions with examples

Output: state.gap_analysis = GapAnalysis(
    suggestions=[...with examples...],
    alignment_score=70,
)
state.loop_count = 2
```

**Step 7: Final_Reviewer Node (Iteration 2)**

```
Input: New gap_analysis + loop_count=2

Node runs:
  - Evaluate quality (quality_score = 78)
  - Check: is_specific_enough?
    * quality_score=78 >= 70 → Yes
  - Set is_specific_enough = True

Output: state.is_specific_enough = True
→ CONDITIONAL EDGE: Route to END (workflow complete)
```

**Final Output:**

```python
result = {
    "resume_text": "John Doe...",
    "jd_parsed": ParsedJD(...),
    "retrieved_practices": [...],
    "gap_analysis": GapAnalysis(...),
    "validator_report": ValidatorReport(
        suggestions=[...],
        alignment_score=70,
        quality_score=78,
        refinement_iterations=2,
        is_finalized=True,
    ),
    "loop_count": 2,
    "is_specific_enough": True,
}
```

---

## State Management

### ResumeValidatorState Fields Updated

| Node                | Updates                              | Reads                                       |
| ------------------- | ------------------------------------ | ------------------------------------------- |
| PDF_Parser          | resume_text                          | resume_pdf_path                             |
| JD_Analyzer         | jd_parsed                            | job_description                             |
| Knowledge_Retrieval | retrieved_practices                  | jd_parsed                                   |
| Gap_Analyst         | gap_analysis, loop_count             | resume_text, jd_parsed, retrieved_practices |
| Final_Reviewer      | is_specific_enough, validator_report | gap_analysis, loop_count                    |

### State Flow Example

```
Initial:
{
  resume_pdf_path: "resume.pdf",
  job_description: "Senior Python Engineer...",
  resume_text: None,
  jd_parsed: None,
  retrieved_practices: None,
  gap_analysis: None,
  validator_report: None,
  loop_count: 0,
  is_specific_enough: None,
}

After PDF_Parser:
{
  ...(same),
  resume_text: "John Doe\nSenior Developer...",
}

After JD_Analyzer:
{
  ...(same),
  jd_parsed: ParsedJD(...),
}

... (continue for each node)

Final (after Final_Reviewer):
{
  ...(all fields filled),
  validator_report: ValidatorReport(...),
  is_finalized: True,
}
```

---

## Conditional Routing Logic

**Function: `route_final_reviewer()`**

```python
def route_final_reviewer(state: ResumeValidatorState) -> str:
    is_specific_enough = state.get("is_specific_enough", True)
    return "end" if is_specific_enough else "gap_analyst"
```

**Decision Tree:**

```
is_specific_enough?
  ├─ True → return "end" (route to END)
  └─ False → return "gap_analyst" (loop back)
```

**Integration with LangGraph:**

```python
workflow.add_conditional_edges(
    "final_reviewer",  # Source node
    route_final_reviewer,  # Routing function
    {
        "end": END,  # If "end" → workflow ends
        "gap_analyst": "gap_analyst",  # If "gap_analyst" → loop to gap_analyst node
    }
)
```

---

## Error Handling

**Node-Level Errors:**
Each node handles its own errors:

- If error, node returns `{"error": "message"}`
- State continues (soft error)
- Next node can check for error

**Workflow-Level Handling:**
Final result will have error field if any node failed:

```python
result = workflow.invoke(state)
if result.get("error"):
    print(f"Workflow error: {result['error']}")
else:
    print(result["validator_report"])
```

---

## Performance

| Component                | Time                                           |
| ------------------------ | ---------------------------------------------- |
| Build graph              | ~1ms                                           |
| Compile workflow         | ~5ms                                           |
| PDF_Parser               | 100ms-2s                                       |
| JD_Analyzer              | 1-3s                                           |
| Knowledge_Retrieval      | 100-500ms (first run: 5-15s if building FAISS) |
| Gap_Analyst              | 2-4s                                           |
| Final_Reviewer           | 100-200ms                                      |
| **Total (1 iteration)**  | **~4-12 seconds**                              |
| **Total (2 iterations)** | **~6-16 seconds**                              |
| **Total (3 iterations)** | **~8-20 seconds**                              |

**Bottleneck:** NVIDIA NIM LLM calls (JD_Analyzer, Gap_Analyst)

---

## Example: Running Complete Workflow

```python
from src.workflow import get_workflow
from src.models.schemas import ResumeValidatorState
from src.nodes.final_reviewer import format_final_report_for_display

# Get compiled workflow
workflow = get_workflow()

# Create initial state
state = ResumeValidatorState(
    resume_pdf_path="resume.pdf",
    job_description="Senior Python Engineer...",
)

# Run workflow
result = workflow.invoke(state)

# Display results
if result.get("error"):
    print(f"Error: {result['error']}")
else:
    print(format_final_report_for_display(result["validator_report"]))
```

**Output:**

```
════════════════════════════════════════════════════════════════════════════════
RESUME VALIDATOR - FINAL REPORT
════════════════════════════════════════════════════════════════════════════════

Job Title: Senior Python Engineer
Alignment Score: 72/100
Quality Score: 72/100
Refinement Iterations: 2
Status: FINALIZED

ALIGNMENT BREAKDOWN:
  Skills Match ............................. ██████████████░░░░░░ 70/100
  Experience Match ......................... █████████████████░░░░ 75/100
  ...
```

---

## Testing the Workflow

**Unit Tests (each node):**

```bash
python -m src.nodes.pdf_parser
python -m src.nodes.jd_analyzer
python -m src.nodes.gap_analyst
python -m src.nodes.final_reviewer
```

**Integration Test (full workflow):**

```bash
python -m src.workflow
```

**Custom Test:**

```python
from src.workflow import get_workflow
from src.models.schemas import ResumeValidatorState

workflow = get_workflow()
state = ResumeValidatorState(
    resume_pdf_path="my_resume.pdf",
    job_description="Your custom JD...",
)
result = workflow.invoke(state)
```

---

## Architecture Diagram

```
┌─────────────────────────────────────────────────────────────┐
│  Resume Validator Workflow (LangGraph)                      │
├─────────────────────────────────────────────────────────────┤
│                                                             │
│  Input: ResumeValidatorState                               │
│    ├─ resume_pdf_path                                      │
│    └─ job_description                                      │
│                                                             │
│  Node 1: PDF_Parser                                        │
│    └─ Output: resume_text                                  │
│           ↓                                                │
│  Node 2: JD_Analyzer                                       │
│    └─ Output: jd_parsed (ParsedJD)                         │
│           ↓                                                │
│  Node 3: Knowledge_Retrieval (RAG)                         │
│    ├─ FAISS Vector Database                               │
│    └─ Output: retrieved_practices                          │
│           ↓                                                │
│  Node 4: Gap_Analyst                                       │
│    ├─ NVIDIA NIM LLM                                       │
│    └─ Output: gap_analysis (GapAnalysis)                   │
│           ↓                                                │
│  Node 5: Final_Reviewer                                    │
│    ├─ Evaluate quality                                     │
│    ├─ Output: validator_report (ValidatorReport)           │
│    ├─ Output: is_specific_enough (bool)                    │
│    └─ Conditional Edge:                                    │
│        ├─ TRUE → END (workflow complete)                   │
│        └─ FALSE → Loop to Node 4 (max 3x)                  │
│                                                             │
│  Final Output: ValidatorReport                            │
│    ├─ alignment_score                                      │
│    ├─ suggestions with best practice references            │
│    ├─ quality_score                                        │
│    └─ refinement_iterations                                │
│                                                             │
└─────────────────────────────────────────────────────────────┘
```

---

## Summary

**Main Workflow Assembly:**

- ✅ Orchestrates 5 nodes with LangGraph
- ✅ Sequential flow + conditional refinement loop
- ✅ Automatic state management
- ✅ Error handling at each node
- ✅ Professional workflow architecture

**Ready to Use:**

```python
workflow = get_workflow()
result = workflow.invoke(state)
```

---

## Next Steps

**To use the complete workflow:**

1. **Setup Environment:**

   ```bash
   python configure_python_environment.py
   pip install -r requirements.txt
   ```

2. **Configure .env:**

   ```
   NVIDIA_API_KEY=your_key
   PDF_PATH=sample.pdf
   ```

3. **Run Workflow:**

   ```python
   from src.workflow import get_workflow
   workflow = get_workflow()
   result = workflow.invoke(state)
   ```

4. **Display Results:**
   ```python
   from src.nodes.final_reviewer import format_final_report_for_display
   print(format_final_report_for_display(result["validator_report"]))
   ```

**Workflow is production-ready!**
