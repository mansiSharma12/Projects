# PHASE 4, NODE 2: JD_Analyzer Explanation

## Overview

**Purpose:** Parse job description and extract structured requirements

**Input:** ResumeValidatorState with `job_description` set (raw text)

**Output:**

- `jd_parsed`: ParsedJD model with structured requirements
- `error`: Error message if parsing fails

**Execution Time:** 1-3 seconds (LLM API call via NVIDIA NIM)

---

## Why This Node is Important

The JD_Analyzer converts **unstructured job description text** into **structured data** that the rest of the workflow can use:

```
Unstructured:
"We need someone with Python and AWS experience.
5+ years backend development. Must know Docker."

Structured (ParsedJD):
{
    job_title: "Senior Backend Engineer",
    required_skills: ["Python", "AWS", "Docker"],
    required_experience: "5+ years backend development",
    ...
}
```

This structure allows:

- Knowledge_Retrieval to query for relevant best practices
- Gap_Analyst to compare resume against requirements
- Final_Reviewer to validate that suggestions are job-relevant

---

## Function: `jd_analyzer_node()`

### Architecture

This node uses **NVIDIA NIM LLM** to parse job descriptions because:

- ✅ Handles natural language job descriptions
- ✅ Extracts structured data from unstructured text
- ✅ Understands context and relationships
- ✅ Better than regex/keyword matching for complex JDs

### Step-by-Step Execution

```
Input: ResumeValidatorState
  └─ job_description = "Senior Python Engineer...Docker...AWS...5+ years"
         ↓
    [Step 1: Validate Input]
    └─ Check job_description is non-empty ✓
         ↓
    [Step 2: Create LLM Prompt]
    └─ Build user_prompt with job description ✓
         ↓
    [Step 3: Call NVIDIA NIM]
    └─ LLM analyzes job description
         ↓
    [Step 4: Parse JSON Response]
    └─ Extract structured data from LLM response
         ↓
    [Step 5: Create ParsedJD Model]
    └─ Validate and create model object
         ↓
Output: Updated State
  └─ jd_parsed = ParsedJD(job_title="Senior Python Engineer", ...)
```

### Detailed Steps

**Step 1: Validate Input**

```python
if not state.job_description:
    return {"jd_parsed": None, "error": "job_description is empty"}
```

- Ensures job_description is provided
- Can't parse empty text

**Step 2: Create LLM Prompt**

```python
user_prompt = JD_PARSING_USER_PROMPT_TEMPLATE.format(
    job_description=state.job_description
)
```

The prompt template tells the LLM exactly what to extract:

```
System Prompt: "You are an expert HR analyst. Extract job requirements..."
User Prompt: "Please parse this job description:\n[job description]\nReturn JSON..."
```

**Step 3: Call NVIDIA NIM**

```python
response_text = call_nim(
    system_prompt=JD_PARSING_SYSTEM_PROMPT,
    user_prompt=user_prompt,
    response_model=None,      # Get raw text
    temperature=0.3,          # Low temp = consistent output
    max_tokens=1000,
)
```

**Key parameters:**

- `temperature=0.3` ← Low temperature for structured output (more consistent)
- `max_tokens=1000` ← JSON won't exceed this
- `response_model=None` ← Handle JSON parsing manually for flexibility

**Example LLM Response:**

```json
{
  "job_title": "Senior Python Engineer",
  "required_skills": ["Python", "AWS", "Docker", "PostgreSQL"],
  "required_experience": "5+ years backend development",
  "certifications": ["AWS Solutions Architect"],
  "keywords": ["microservices", "REST APIs", "CI/CD"],
  "nice_to_have": ["GraphQL", "Redis"],
  "compensation_range": "$150K - $200K"
}
```

**Step 4: Parse JSON Response**

```python
try:
    parsed_data = json.loads(response_text)
except json.JSONDecodeError as e:
    logger.error(f"Failed to parse JSON: {e}")
    return {"jd_parsed": None, "error": "Failed to parse response"}
```

- Converts LLM response string to Python dict
- If LLM returns malformed JSON, logs error
- Soft error: workflow continues

**Step 5: Create ParsedJD Model**

```python
jd_parsed = ParsedJD(
    job_title=parsed_data.get("job_title", "Unknown"),
    required_skills=parsed_data.get("required_skills", []),
    required_experience=parsed_data.get("required_experience", ""),
    certifications=parsed_data.get("certifications", []),
    keywords=parsed_data.get("keywords", []),
    nice_to_have=parsed_data.get("nice_to_have", []),
    compensation_range=parsed_data.get("compensation_range"),
)
```

ParsedJD model (from schemas.py):

```python
class ParsedJD(BaseModel):
    job_title: str
    required_skills: List[str]
    required_experience: str
    certifications: List[str] = Field(default_factory=list)
    keywords: List[str] = Field(default_factory=list)
    nice_to_have: List[str] = Field(default_factory=list)
    compensation_range: Optional[str] = None
```

**Validation:**

- Pydantic validates types (skills must be List[str], etc.)
- Default values for optional fields
- If LLM returns wrong types → Pydantic raises error → caught and logged

**Step 6: Return Success**

```python
return {"jd_parsed": jd_parsed}
```

---

## Helper Function: `format_jd_for_display()`

**Purpose:** Convert ParsedJD to human-readable string

**Useful for:**

- Logging what was extracted
- Debugging (verify correct parsing)
- UI display (show user what was extracted)

**Example Output:**

```
Job Title: Senior Python Engineer
Required Skills: Python, AWS, Docker, PostgreSQL, FastAPI
Experience Required: 5+ years backend development
Certifications: AWS Solutions Architect
Keywords: microservices, REST APIs, CI/CD
Nice-to-Have: GraphQL, Redis
Compensation: $150K - $200K
```

---

## Real-World Examples

### Example 1: Successful Parsing

**Input Job Description:**

```
Senior Backend Engineer

We're looking for an experienced backend engineer with:
- 5+ years Python development
- Experience with FastAPI or Django
- PostgreSQL expertise
- AWS knowledge (Lambda, RDS, S3)
- Docker/Kubernetes experience
- REST API design

Preferred:
- GraphQL experience
- AWS certifications

$150K - $200K
```

**LLM Response:**

```json
{
  "job_title": "Senior Backend Engineer",
  "required_skills": [
    "Python",
    "FastAPI",
    "Django",
    "PostgreSQL",
    "AWS",
    "Docker",
    "Kubernetes"
  ],
  "required_experience": "5+ years Python development",
  "certifications": ["AWS Solutions Architect"],
  "keywords": ["REST API design", "backend"],
  "nice_to_have": ["GraphQL"],
  "compensation_range": "$150K - $200K"
}
```

**Output:**

```python
{
    "jd_parsed": ParsedJD(
        job_title="Senior Backend Engineer",
        required_skills=["Python", "FastAPI", "Django", ...],
        ...
    )
}
```

---

### Example 2: Incomplete Job Description

**Input:**

```
We need a Python developer.
```

**LLM Response:**

```json
{
  "job_title": "Python Developer",
  "required_skills": ["Python"],
  "required_experience": "Not specified",
  "certifications": [],
  "keywords": ["Python development"],
  "nice_to_have": [],
  "compensation_range": null
}
```

**Implication:**

- Workflow continues with minimal requirements
- Gap_Analyst works with whatever was extracted
- Can still provide useful feedback on Python skills

---

### Example 3: LLM Returns Malformed JSON

**Input:** Valid job description

**LLM Response:**

```
{job_title: "Engineer" (missing quote, invalid JSON)
```

**Step 4 Catches Error:**

```
json.JSONDecodeError: Expecting property name enclosed in double quotes
```

**Output:**

```python
{
    "jd_parsed": None,
    "error": "Failed to parse response: Expecting property name..."
}
```

**Workflow continues:** Gap_Analyst can handle `jd_parsed=None` gracefully

---

## Prompt Engineering

The system and user prompts are critical to getting good parsing.

**System Prompt Includes:**

```
"You are an expert HR analyst specializing in job description parsing.
Your task is to analyze job descriptions and extract key requirements
in a structured format.

Extract the following information:
1. Job title
2. Required skills
3. Required experience
4. Certifications needed
5. Keywords
6. Nice-to-have skills
7. Compensation range

Return ONLY a valid JSON object..."
```

**Why this prompt works:**

- ✅ Clear role ("expert HR analyst")
- ✅ Specific task ("extract key requirements")
- ✅ List of fields to extract (no ambiguity)
- ✅ Output format specified (JSON)
- ✅ Instruction to return ONLY JSON (prevents extra text)

**Why temperature=0.3?**

- `temperature=0` → Deterministic (same response every time)
- `temperature=0.3` → Mostly consistent but creative within bounds
- `temperature=1.0` → Highly random (not ideal for structured output)

---

## Error Scenarios & Handling

| Scenario               | Detection | Handling                       |
| ---------------------- | --------- | ------------------------------ |
| job_description empty  | Step 1    | Return error, jd_parsed=None   |
| LLM timeout/API error  | Step 3    | Log error, return error dict   |
| Malformed JSON         | Step 4    | Log error, return error dict   |
| Wrong data types       | Step 5    | Pydantic raises error, caught  |
| Missing required field | Step 5    | Use default value (empty list) |

**All errors are soft errors:**

- Workflow doesn't crash
- Gap_Analyst can check `if jd_parsed is None` and handle
- Error is logged for debugging

---

## Integration with Workflow

### Data Flow

```
PDF_Parser (Node 1)
    ├─ Output: resume_text ✓
    └─ Passed to: Knowledge_Retrieval

JD_Analyzer (Node 2) ← YOU ARE HERE
    ├─ Output: jd_parsed (ParsedJD model)
    └─ Used by:
        ├─ Knowledge_Retrieval: Create RAG query
        ├─ Gap_Analyst: Compare resume vs requirements
        └─ Final_Reviewer: Validate quality
```

### What Downstream Nodes Need

**Knowledge_Retrieval** needs:

- `jd_parsed.required_skills` → Extract top keywords for RAG query
- `jd_parsed.keywords` → Include in FAISS search query

**Gap_Analyst** needs:

- `jd_parsed.required_skills` → Compare against resume skills
- `jd_parsed.required_experience` → Check experience gap
- All fields → Provide context-aware recommendations

**Final_Reviewer** needs:

- `jd_parsed.job_title` → Verify job relevance
- `jd_parsed.required_skills` → Validate suggestions target right skills

---

## Testing

### Test File

```bash
python -m src.nodes.jd_analyzer
```

**What it does:**

1. Creates sample job description
2. Runs jd_analyzer_node() on it
3. Displays formatted output

**Expected output:**

```
════════════════════════════════════════════════════════════════════════════════
JD ANALYZER NODE TEST
════════════════════════════════════════════════════════════════════════════════

Sample job description (1245 chars):

Senior Python Backend Engineer
We are seeking a Senior Python Backend Engineer...

────────────────────────────────────────────────────────────────────────────────
Running JD_Analyzer node...

✓ Job description parsed successfully

Job Title: Senior Python Backend Engineer
Required Skills: Python, FastAPI, PostgreSQL, AWS, Docker, Kubernetes
Experience Required: 5+ years backend development, 3+ years with Python, 2+ years with AWS
Certifications: AWS Solutions Architect
Keywords: microservices, REST APIs, CI/CD
Nice-to-Have: GraphQL, Redis
Compensation: $150K - $200K

════════════════════════════════════════════════════════════════════════════════
```

---

## Performance

| Component           | Time             |
| ------------------- | ---------------- |
| Input validation    | <1ms             |
| Prompt creation     | <1ms             |
| NVIDIA NIM LLM call | 1-3s             |
| JSON parsing        | <10ms            |
| ParsedJD creation   | <5ms             |
| **Total**           | **~1-3 seconds** |

**Bottleneck:** NVIDIA NIM LLM API call (network latency + inference)

---

## Summary

**JD_Analyzer:**

- ✅ Uses NVIDIA NIM to understand natural language
- ✅ Extracts structured requirements from unstructured text
- ✅ Returns Pydantic-validated ParsedJD model
- ✅ Soft error handling for robustness
- ✅ Enables downstream nodes to compare resume vs job

**Next node:** Knowledge_Retrieval uses jd_parsed to create RAG query (already implemented in Phase 3).
