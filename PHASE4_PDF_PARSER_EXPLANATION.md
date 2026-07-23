# PHASE 4, NODE 1: PDF_Parser Explanation

## Overview

**Purpose:** Extract text from resume PDF file

**Input:** ResumeValidatorState with `resume_pdf_path` set

**Output:**

- `resume_text`: Full extracted text from PDF
- `resume_extracted`: Boolean flag (True if successful)
- `error`: Error message if extraction fails

**Execution Time:** 500ms - 2s (depends on PDF size and complexity)

---

## Why This Node is Important

The PDF_Parser is the **entry point** to your workflow. Without it:

- No resume data to analyze
- Can't proceed to skill extraction or gap analysis
- Entire workflow fails at the start

It's the **first step** in converting unstructured resume PDFs into structured text that the LLM can work with.

---

## Function: `pdf_parser_node()`

### Step-by-Step Execution

```
Input: ResumeValidatorState
  ├─ resume_pdf_path = "resume.pdf"
  ├─ job_description = "Senior Python Engineer"
  └─ (other fields empty)
         ↓
    [PDF_Parser Node]
         ↓
Output: Updated State
  ├─ resume_text = "Senior Engineer\nPython, Django, AWS...\n..."
  ├─ resume_extracted = True
  └─ All other fields unchanged
```

### Detailed Steps

**Step 1: Validate Input**

```python
if not state.resume_pdf_path:
    return {"resume_text": "", "resume_extracted": False, "error": "Path empty"}
```

- Checks that resume_pdf_path is provided
- Returns early if not set
- Prevents attempting to open non-existent file

**Step 2: Check File Exists**

```python
pdf_path = Path(state.resume_pdf_path)
if not pdf_path.exists():
    return {"error": "PDF file not found"}
```

- Validates the file path points to an actual file
- Checks file size to ensure it's not empty (0 bytes)
- Example: If user passes "missing_resume.pdf", caught here

**Step 3: Open PDF with pypdf**

```python
pdf_reader = PdfReader(pdf_path)
num_pages = len(pdf_reader.pages)
logger.info(f"PDF contains {num_pages} pages")
```

- Opens the PDF file using pypdf library
- Counts number of pages
- Example: "PDF contains 2 pages"

**Step 4: Extract Text Page by Page**

```python
extracted_text = ""
for page_num, page in enumerate(pdf_reader.pages, 1):
    try:
        page_text = page.extract_text()
        extracted_text += page_text + "\n"
    except Exception as e:
        logger.warning(f"Error on page {page_num}: {e}")
        continue
```

For each page:

- Extract text using pypdf's `extract_text()` method
- Combine all page text with newlines between pages
- Handle errors gracefully (if one page fails, continue with others)

Example:

```
Page 1: "John Doe\nSenior Software Engineer\n..."
Page 2: "Experience:\nBuilt REST APIs using Python and Django\n..."

Combined: "John Doe\nSenior Software Engineer\n...Experience:\nBuilt REST APIs..."
```

**Step 5: Validate Extracted Text**

```python
extracted_text = extracted_text.strip()
if not extracted_text:
    return {"error": "No text could be extracted"}
```

- Removes leading/trailing whitespace
- Checks that actual content was extracted
- Handles edge case: Valid PDF but unreadable (scanned image, corrupted)

**Step 6: Return Success**

```python
return {
    "resume_text": extracted_text,
    "resume_extracted": True,
}
```

- Returns extracted text and success flag
- LangGraph merges this into state

---

## Error Handling

This node uses **soft error handling** (doesn't crash the workflow):

```python
try:
    # All extraction logic
    extracted_text = pdf_reader.extract_text()
except Exception as e:
    # Don't crash; log and continue
    logger.error(f"Error parsing PDF: {str(e)}")
    return {
        "resume_text": "",
        "resume_extracted": False,
        "error": f"Error parsing PDF: {str(e)}"
    }
```

**Why soft errors?**

- Workflow shouldn't fail due to PDF parsing issues
- Error is logged for debugging
- Downstream nodes can check `resume_extracted` flag
- Gap_Analyst can potentially work with partial data

---

## Helper Function: `validate_pdf_file()`

**Purpose:** Pre-flight validation (optional, used before running workflow)

**Checks:**

1. ✓ File exists on disk
2. ✓ Path points to a file (not directory)
3. ✓ File has `.pdf` extension
4. ✓ File size > 0 (not empty)
5. ✓ PDF is readable (can open with pypdf)
6. ✓ PDF has at least one page

**Returns:** `(is_valid: bool, message: str)`

**Example:**

```python
is_valid, msg = validate_pdf_file("resume.pdf")
if not is_valid:
    print(f"Invalid: {msg}")  # "Invalid: File not found: resume.pdf"
```

**Usage:**

```python
# In main workflow before running
if not validate_pdf_file("resume.pdf")[0]:
    print("Resume PDF validation failed!")
    exit(1)

# Start workflow knowing PDF is valid
```

---

## Real-World Examples

### Example 1: Successful Extraction

**Input:**

```
resume.pdf (2 pages, 5KB)
```

**Execution:**

```
Step 1: resume_pdf_path = "resume.pdf" ✓
Step 2: File exists, 5KB ✓
Step 3: Open PDF, 2 pages ✓
Step 4: Page 1: 800 chars, Page 2: 650 chars ✓
Step 5: Total 1,450 chars extracted ✓
Step 6: Return success
```

**Output:**

```python
{
    "resume_text": "John Doe\nSenior Engineer\n...[1,450 chars total]",
    "resume_extracted": True
}
```

---

### Example 2: File Not Found

**Input:**

```
resume_pdf_path = "does_not_exist.pdf"
```

**Execution:**

```
Step 1: Path provided ✓
Step 2: File doesn't exist ✗
```

**Output:**

```python
{
    "resume_text": "",
    "resume_extracted": False,
    "error": "PDF file not found: does_not_exist.pdf"
}
```

**Workflow continues:** Gap_Analyst can check `resume_extracted == False` and handle accordingly

---

### Example 3: Empty PDF

**Input:**

```
empty_resume.pdf (0 bytes)
```

**Execution:**

```
Step 1: Path provided ✓
Step 2: File exists but 0 bytes ✗
```

**Output:**

```python
{
    "resume_text": "",
    "resume_extracted": False,
    "error": "PDF file is empty"
}
```

---

### Example 4: Corrupted PDF or Scanned Image

**Input:**

```
scanned_resume.pdf (image-based, no text)
```

**Execution:**

```
Step 1: Path provided ✓
Step 2: File exists, 50KB ✓
Step 3: Open PDF, 1 page ✓
Step 4: Extract text: "" (empty, no text layer) ✓
Step 5: No text extracted ✗
```

**Output:**

```python
{
    "resume_text": "",
    "resume_extracted": False,
    "error": "No text could be extracted from 1 pages"
}
```

**Implication:** Scanned PDFs need OCR to be useful. This workflow doesn't include OCR support.

---

## Libraries Used

### pypdf (formerly PyPDF2)

**What it does:** Reads PDF files and extracts text

**Installation:** Already in `requirements.txt`

**Key methods:**

```python
PdfReader(filename)         # Opens PDF
reader.pages               # List of pages
page.extract_text()        # Extract text from single page
len(reader.pages)          # Number of pages
```

**Limitations:**

- Can't extract scanned/image PDFs (need OCR)
- May fail on corrupted PDFs
- Text extraction depends on PDF structure (some PDFs are poorly structured)

---

## Integration with Workflow

### Where PDF_Parser Fits

```
PDF_Parser (Node 1) ← YOU ARE HERE
    ↓
    Extracts: resume_text, resume_extracted=True
    ↓
JD_Analyzer (Node 2)
    Receives: resume_text
    Uses: To understand candidate's background
    ↓
Knowledge_Retrieval (Node 3)
    Receives: resume_text
    Uses: To create RAG query
    ↓
Gap_Analyst (Node 4)
    Receives: resume_text
    Uses: To compare against job requirements
    ↓
Final_Reviewer (Node 5)
    Receives: resume_text
    Uses: To validate overall quality
```

**Critical Path:** Without PDF_Parser extracting resume_text, all downstream nodes fail.

---

## Testing

### Test File

```bash
python -m src.nodes.pdf_parser
```

**What it does:**

1. Checks if `sample.pdf` exists in project root
2. Validates the PDF
3. Runs pdf_parser_node() on it
4. Displays extracted text (first 300 chars)

**Expected output:**

```
════════════════════════════════════════════════════════════════════════════════
PDF PARSER NODE TEST
════════════════════════════════════════════════════════════════════════════════

📄 Validating: sample.pdf
   Result: ✓ Valid
   Message: PDF is valid and readable

Running PDF_Parser node...

✓ Extraction successful
  Characters extracted: 1245
  resume_extracted: True

📋 First 300 characters of extracted text:
────────────────────────────────────────────────────────────────────────────────
John Doe
Senior Software Engineer
...
────────────────────────────────────────────────────────────────────────────────
```

---

## Performance Characteristics

| Scenario           | Time   |
| ------------------ | ------ |
| 1-page PDF (2KB)   | ~100ms |
| 2-page PDF (5KB)   | ~200ms |
| 5-page PDF (20KB)  | ~500ms |
| 10-page PDF (50KB) | ~1-2s  |

**Factors that affect speed:**

- File size (larger = slower)
- Number of pages (more pages = slower)
- PDF complexity (embedded images, complex formatting = slower)
- Disk speed (SSD = faster)

---

## Summary

**PDF_Parser is:**

- ✅ The workflow entry point
- ✅ Simple and focused (one job: extract text)
- ✅ Resilient (soft error handling)
- ✅ Fast (100ms - 2s depending on PDF size)
- ✅ Testable (can validate PDF before running)

**Next node:** JD_Analyzer parses the job description to extract requirements.
