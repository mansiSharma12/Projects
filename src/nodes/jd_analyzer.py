"""
JD Analyzer Node - Parse Job Description Requirements

This node uses NVIDIA NIM LLM to parse the job description
and extract structured requirements (skills, experience, keywords, etc.).

It returns a ParsedJD object containing extracted requirements.
"""

import json
import logging
from typing import Any, Dict

from src.models.schemas import ParsedJD, ResumeValidatorState
from src.provider import call_nim

logger = logging.getLogger(__name__)


# LLM Prompt for parsing job descriptions
JD_PARSING_SYSTEM_PROMPT = """
You are an expert HR analyst specializing in job description parsing.
Your task is to analyze job descriptions and extract key requirements
in a structured format.

Extract the following information:
1. Job title (primary position title)
2. Required skills (list of technical and soft skills)
3. Required experience (years, level, or specific background)
4. Certifications needed (if any)
5. Keywords (domain-specific terms, methodologies, tools)
6. Nice-to-have skills (optional/preferred skills, if mentioned)
7. Compensation range (if mentioned)

Return ONLY a valid JSON object with these fields:
{
    "job_title": "string",
    "required_skills": ["list of skills"],
    "required_experience": "string describing experience requirement",
    "certifications": ["list of certifications"],
    "keywords": ["domain keywords"],
    "nice_to_have": ["optional skills"],
    "compensation_range": "string or null"
}

Be thorough but concise. Extract ALL technical skills, not just primary ones.
Include both programming languages and tools/frameworks.
"""

JD_PARSING_USER_PROMPT_TEMPLATE = """
Please parse this job description and extract the key requirements:

{job_description}

Return only valid JSON (no markdown, no code blocks, just raw JSON).
"""


def jd_analyzer_node(state: ResumeValidatorState) -> Dict[str, Any]:
    """
    LangGraph node: Parse job description using NVIDIA NIM.
    
    This node:
    1. Validates that job_description is provided
    2. Calls NVIDIA NIM LLM with parsing prompt
    3. Parses LLM response as JSON
    4. Validates response structure
    5. Creates ParsedJD model object
    6. Stores in state
    
    Args:
        state: ResumeValidatorState with job_description set
    
    Returns:
        Dict[str, Any]: Updated state with jd_parsed (ParsedJD object)
        
    Raises:
        Exception: Caught and logged, workflow continues with error
    
    Example:
        state = ResumeValidatorState(
            resume_pdf_path="sample.pdf",
            job_description="Senior Python Engineer needed. 
                            Requires: Python, AWS, Docker...",
        )
        result = jd_analyzer_node(state)
        # result = {"jd_parsed": ParsedJD(...), ...}
    """
    
    logger.info("Starting JD_Analyzer node")
    logger.info(f"Job description length: {len(state.job_description)} chars")
    
    try:
        # Step 1: Validate input
        if not state.job_description:
            error_msg = "job_description is empty"
            logger.error(error_msg)
            return {
                "jd_parsed": None,
                "error": error_msg
            }
        
        # Step 2: Create user prompt
        user_prompt = JD_PARSING_USER_PROMPT_TEMPLATE.format(
            job_description=state.job_description
        )
        
        logger.info("Sending job description to NVIDIA NIM for parsing...")
        
        # Step 3: Call NVIDIA NIM LLM with response_model=None
        # We'll handle JSON parsing ourselves for flexibility
        response_text = call_nim(
            system_prompt=JD_PARSING_SYSTEM_PROMPT,
            user_prompt=user_prompt,
            response_model=None,  # Get raw text response
            temperature=0.3,  # Lower temp for structured output
            max_tokens=1000,
        )
        
        logger.info(f"LLM response length: {len(response_text)} chars")
        logger.debug(f"LLM response: {response_text[:200]}...")
        
        # Step 4: Parse JSON response
        try:
            parsed_data = json.loads(response_text)
            logger.info("Successfully parsed JSON response")
        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse LLM response as JSON: {e}")
            logger.error(f"Response was: {response_text[:500]}")
            return {
                "jd_parsed": None,
                "error": f"Failed to parse job description response: {str(e)}"
            }
        
        # Step 5: Create ParsedJD object (validates structure)
        try:
            jd_parsed = ParsedJD(
                job_title=parsed_data.get("job_title", "Unknown"),
                required_skills=parsed_data.get("required_skills", []),
                required_experience=parsed_data.get("required_experience", ""),
                certifications=parsed_data.get("certifications", []),
                keywords=parsed_data.get("keywords", []),
                nice_to_have=parsed_data.get("nice_to_have", []),
                compensation_range=parsed_data.get("compensation_range"),
            )
            logger.info(f"Created ParsedJD: {jd_parsed.job_title}")
            logger.info(f"Extracted skills: {', '.join(jd_parsed.required_skills[:5])}...")
            
        except Exception as e:
            logger.error(f"Failed to create ParsedJD model: {e}")
            return {
                "jd_parsed": None,
                "error": f"Failed to create job description model: {str(e)}"
            }
        
        # Step 6: Return success
        return {
            "jd_parsed": jd_parsed,
        }
        
    except Exception as e:
        error_msg = f"Error in JD_Analyzer: {str(e)}"
        logger.error(error_msg, exc_info=True)
        return {
            "jd_parsed": None,
            "error": error_msg
        }


def format_jd_for_display(jd_parsed: ParsedJD) -> str:
    """
    Format ParsedJD object into human-readable string.
    
    Useful for logging, debugging, UI display.
    
    Args:
        jd_parsed: ParsedJD object with extracted requirements
    
    Returns:
        str: Formatted job description summary
    
    Example:
        output = format_jd_for_display(jd_parsed)
        print(output)
        # Job Title: Senior Python Engineer
        # Required Skills: Python, AWS, Docker...
        # Experience: 5+ years...
    """
    
    if not jd_parsed:
        return "No job description parsed"
    
    lines = [
        f"Job Title: {jd_parsed.job_title}",
        f"Required Skills: {', '.join(jd_parsed.required_skills)}",
        f"Experience Required: {jd_parsed.required_experience}",
    ]
    
    if jd_parsed.certifications:
        lines.append(f"Certifications: {', '.join(jd_parsed.certifications)}")
    
    if jd_parsed.keywords:
        lines.append(f"Keywords: {', '.join(jd_parsed.keywords)}")
    
    if jd_parsed.nice_to_have:
        lines.append(f"Nice-to-Have: {', '.join(jd_parsed.nice_to_have)}")
    
    if jd_parsed.compensation_range:
        lines.append(f"Compensation: {jd_parsed.compensation_range}")
    
    return "\n".join(lines)


# ============================================================================
# Example Usage (for testing)
# ============================================================================

if __name__ == "__main__":
    """
    Test the JD analyzer node with sample data.
    
    Usage:
        python -m src.nodes.jd_analyzer
    """
    
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )
    
    # Sample job description
    sample_jd = """
    Senior Python Backend Engineer
    
    We are seeking a Senior Python Backend Engineer with 5+ years of experience 
    in building scalable web applications. 
    
    Required Skills:
    - Python 3.8+ (expert level)
    - FastAPI or Django (production experience)
    - PostgreSQL (advanced SQL knowledge)
    - AWS (EC2, Lambda, RDS, S3)
    - Docker and Kubernetes
    - REST API design
    - CI/CD pipelines
    
    Experience Required:
    - 5+ years backend development
    - 3+ years with Python
    - 2+ years with AWS
    - Experience with microservices architecture
    
    Nice to Have:
    - GraphQL experience
    - Redis/caching
    - AWS certifications (Solutions Architect)
    
    Compensation: $150K - $200K
    """
    
    print("\n" + "="*80)
    print("JD ANALYZER NODE TEST")
    print("="*80)
    print(f"\nSample job description ({len(sample_jd)} chars):\n")
    print(sample_jd)
    print("\n" + "-"*80)
    print("Running JD_Analyzer node...\n")
    
    # Create test state
    test_state = ResumeValidatorState(
        resume_pdf_path="sample.pdf",
        job_description=sample_jd,
    )
    
    # Run the node
    result = jd_analyzer_node(test_state)
    
    # Display results
    if result.get("error"):
        print(f"❌ Error: {result['error']}")
    else:
        jd_parsed = result.get("jd_parsed")
        if jd_parsed:
            print("✓ Job description parsed successfully\n")
            print(format_jd_for_display(jd_parsed))
            print("\n" + "="*80)
        else:
            print("❌ Failed to parse job description")
