"""
Knowledge Retrieval Node for LangGraph Workflow

This node retrieves relevant HR best practices from the FAISS vector store
and augments the workflow state with retrieved practices for the Gap_Analyst node to use.

This is where RAG (Retrieval Augmented Generation) happens:
- Query: Resume text + Job description requirements
- Retrieve: Top 5 most similar best practice documents
- Augment: Pass practices to Gap_Analyst for context-aware suggestions
"""
"""
WORKFLOW STEPS:

Input Validation — Checks if resume_text exists; logs warning if jd_parsed missing but doesn't fail workflow.

Query Construction — Combines resume snippet (first 500 chars) + job title + required skills + experience + keywords into a single normalized query string.

Vector Store Initialization — Calls singleton get_vector_store() to fetch initialized FAISS index (avoids redundant re-initialization).

Semantic Search — Performs vector similarity search with k=5 parameter to retrieve top 5 most contextually relevant best practice documents.

State Augmentation — Stores retrieved practices in state.retrieved_practices for downstream Gap_Analyst node consumption.

Error Resilience — Catches exceptions, logs them, continues workflow with empty practices instead of crashing (graceful degradation).

Output Formatting — Helper functions (format_practices_for_prompt, get_practice_titles) prepare practices for LLM prompt embedding.

INTERVIEW-WORTHY POINTS:

RAG Pattern — Why retrieve before analysis? Answer: Context-grounded recommendations are more reliable than LLM hallucinations.

Singleton Pattern — Why get_vector_store()? Answer: One shared FAISS index prevents memory duplication and speeds up subsequent searches.

k=5 Tuning — Why not k=10? Answer: Balance between coverage and token limits in LLM prompts.

Graceful Degradation — Why not fail on error? Answer: Analysis proceeds without practices rather than blocking entire workflow.

Query Design — Why combine resume+JD? Answer: Hybrid query captures both candidate strengths AND job needs for better practice retrieval.

Snippet Length (500 chars) — Why truncate? Answer: Prevents embedding bloat while retaining enough context for semantic matching.
"""

import logging
from typing import Any, Dict

from src.rag import get_vector_store
from src.models.schemas import ResumeValidatorState

logger = logging.getLogger(__name__)


def create_query_for_rag(state: ResumeValidatorState) -> str:
    """
    Create a combined query string from resume and job description.
    
    This query will be embedded and compared to best practices documents.
    We want to capture:
    - What the candidate has (resume context)
    - What the job requires (job description context)
    - Keywords and skills from both
    
    Example:
    ```
    Resume: "Python, Django, built REST APIs, 3 years experience..."
    Job Description: "Required: Python, AWS, Docker, microservices..."
    
    Query: "Python skills experience REST APIs. Job requires Python AWS 
            Docker microservices DevOps."
    ```
    
    Args:
        state: ResumeValidatorState with resume_text and jd_parsed
    
    Returns:
        str: Combined query string for FAISS search
    """
    query_parts = []
    
    # Add resume snippet (first 500 chars gives context without overwhelming)
    if state.resume_text:
        resume_snippet = state.resume_text[:500].replace('\n', ' ')
        query_parts.append(f"Resume: {resume_snippet}")
    
    # Add job description requirements if parsed
    if state.jd_parsed:
        jd_parts = []
        
        if state.jd_parsed.job_title:
            jd_parts.append(f"Job: {state.jd_parsed.job_title}")
        
        if state.jd_parsed.required_skills:
            skills_str = ", ".join(state.jd_parsed.required_skills[:10])  # Top 10 skills
            jd_parts.append(f"Skills needed: {skills_str}")
        
        if state.jd_parsed.required_experience:
            jd_parts.append(f"Experience: {state.jd_parsed.required_experience}")
        
        if state.jd_parsed.keywords:
            keywords_str = ", ".join(state.jd_parsed.keywords[:5])
            jd_parts.append(f"Keywords: {keywords_str}")
        
        query_parts.append("Job description: " + " ".join(jd_parts))
    
    # Combine all parts into single query
    combined_query = ". ".join(query_parts)
    
    logger.debug(f"RAG Query created: {combined_query[:200]}...")
    
    return combined_query


def knowledge_retrieval_node(state: ResumeValidatorState) -> Dict[str, Any]:
    """
    LangGraph node: Retrieve relevant best practices from FAISS vector store.
    
    This node:
    1. Creates a query from resume + job description
    2. Queries FAISS vector store for top 5 most similar best practices
    3. Stores retrieved practices in state for Gap_Analyst node to use
    4. Returns updated state
    
    The retrieved practices will be embedded in the Gap_Analyst's LLM prompt,
    enabling context-aware and grounded recommendations.
    
    Args:
        state: ResumeValidatorState with resume_text and jd_parsed
    
    Returns:
        Dict[str, Any]: Updated state with retrieved_practices
    
    Raises:
        ValueError: If vector store initialization fails
        Exception: If FAISS search fails
    """
    
    logger.info("Starting Knowledge_Retrieval node")
    
    # Validate required fields
    if not state.resume_text:
        logger.warning("Resume text is empty, cannot retrieve practices")
        state.retrieved_practices = []
        return {"retrieved_practices": []}
    
    if not state.jd_parsed:
        logger.warning("Job description not parsed, cannot retrieve practices optimally")
    
    try:
        # Step 1: Create query from resume + JD
        query = create_query_for_rag(state)
        logger.info(f"Created RAG query ({len(query)} chars)")
        
        # Step 2: Get vector store singleton
        vector_store = get_vector_store()
        logger.info("Vector store initialized")
        
        # Step 3: Search for top 5 most similar best practices
        # k=5 gives good balance between relevance and information overload
        retrieved = vector_store.search(query, k=5)
        logger.info(f"Retrieved {len(retrieved)} best practice documents")
        
        # Step 4: Store in state for Gap_Analyst to use
        state.retrieved_practices = retrieved
        
        # Log snippet of first retrieved practice for verification
        if retrieved:
            first_practice_snippet = retrieved[0][:150].replace('\n', ' ')
            logger.debug(f"First practice snippet: {first_practice_snippet}...")
        
        return {"retrieved_practices": retrieved}
        
    except Exception as e:
        logger.error(f"Error in Knowledge_Retrieval node: {e}")
        # Don't fail the workflow; continue with empty practices
        state.retrieved_practices = []
        state.error = f"Knowledge retrieval failed: {str(e)}"
        return {"retrieved_practices": [], "error": state.error}


# ============================================================================
# Helper Functions for Testing & Integration
# ============================================================================

def format_practices_for_prompt(practices: list[str]) -> str:
    """
    Format retrieved practices for inclusion in LLM prompt.
    
    Converts list of practice documents into a formatted string
    that can be embedded in the LLM system prompt.
    
    Example output:
    ```
    BEST PRACTICES CONTEXT:
    
    [Practice 1]
    BEST PRACTICE: Technical Skills Highlighting
    
    Use the exact names of technologies and frameworks...
    (key points extracted)
    
    [Practice 2]
    BEST PRACTICE: Quantifiable Impact and Metrics
    
    Replace result-focused language with metric-focused language...
    (key points extracted)
    
    ...
    ```
    
    Args:
        practices: List of best practice document texts
    
    Returns:
        str: Formatted practices for LLM prompt
    """
    if not practices:
        return "No best practices retrieved."
    
    formatted = "BEST PRACTICES CONTEXT:\n\n"
    
    for i, practice in enumerate(practices, 1):
        # Extract title (first line)
        lines = practice.split('\n')
        title = lines[0] if lines else "Best Practice"
        
        # Extract first few key points (avoid overwhelming the LLM)
        key_points = []
        for line in lines[1:10]:  # First 10 lines after title
            stripped = line.strip()
            if stripped and not stripped.startswith('#'):
                key_points.append(stripped)
        
        # Format this practice
        formatted += f"[Practice {i}]\n"
        formatted += f"{title}\n\n"
        formatted += "\n".join(key_points[:3])  # First 3 key points
        formatted += "\n\n"
    
    return formatted


def get_practice_titles(practices: list[str]) -> list[str]:
    """
    Extract titles from best practice documents.
    
    Useful for logging, debugging, and understanding what practices were retrieved.
    
    Args:
        practices: List of best practice document texts
    
    Returns:
        List[str]: Titles (first line) of each practice
    """
    titles = []
    for practice in practices:
        lines = practice.split('\n')
        title = lines[0] if lines else "Unknown Practice"
        titles.append(title)
    return titles


# ============================================================================
# Example Usage (for testing)
# ============================================================================

if __name__ == "__main__":
    """
    Test the knowledge retrieval node with sample data.
    
    Usage:
        python -m src.nodes.knowledge_retrieval
    """
    from src.models.schemas import ParsedJD
    
    # Setup logging
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )
    
    # Create sample state
    sample_state = ResumeValidatorState(
        resume_pdf_path="sample.pdf",
        job_description="Senior Python Engineer needed",
        resume_text="""
            Senior Software Engineer
            Python, Django, FastAPI, PostgreSQL, AWS
            Built scalable REST APIs, microservices, implemented CI/CD
            5+ years software development experience
        """,
        resume_extracted=True,
        jd_parsed=ParsedJD(
            job_title="Senior Python Engineer",
            required_skills=["Python", "AWS", "Docker", "PostgreSQL"],
            required_experience="5+ years",
            certifications=[],
            keywords=["microservices", "DevOps", "API design"],
        ),
    )
    
    # Run the node
    print("\n" + "="*80)
    print("KNOWLEDGE RETRIEVAL NODE TEST")
    print("="*80 + "\n")
    
    result = knowledge_retrieval_node(sample_state)
    
    print("\nRETRIEVED PRACTICES:")
    print("-" * 80)
    titles = get_practice_titles(result["retrieved_practices"])
    for i, title in enumerate(titles, 1):
        print(f"{i}. {title}")
    
    print("\nFORMATTED FOR LLM PROMPT:")
    print("-" * 80)
    formatted = format_practices_for_prompt(result["retrieved_practices"])
    print(formatted[:500] + "...")
    
    print("\n" + "="*80)
