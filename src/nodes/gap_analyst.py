"""
Gap Analyst Node - Analyze Resume Gaps Using RAG Best Practices

This node is the core of the workflow. It uses the retrieved best practices
to provide specific, grounded recommendations on resume gaps.

It combines:
- Resume text (from PDF_Parser)
- Job description (from JD_Analyzer)
- Retrieved best practices (from Knowledge_Retrieval)
- NVIDIA NIM LLM

To produce: GapAnalysis with specific, actionable suggestions
"""

import logging
from typing import Any, Dict

from src.models.schemas import GapAnalysis, ResumeValidatorState
from src.nodes.knowledge_retrieval import format_practices_for_prompt, get_practice_titles
from src.provider import call_nim

logger = logging.getLogger(__name__)


# LLM Prompt for gap analysis
GAP_ANALYSIS_SYSTEM_PROMPT = """
You are an expert resume analyst and HR consultant.
Your task is to analyze a candidate's resume against job requirements
and identify gaps. You have access to industry best practices.

For each gap identified, provide:
1. Type: skill, experience, certification, formatting
2. Gap: What's missing or deficient
3. Recommendation: Specific, actionable advice to fix the gap
4. Impact: Why this matters (how it helps candidacy)
5. Best practice reference: Which best practice applies

Make recommendations SPECIFIC and ACTIONABLE.
Don't say "improve your resume" - say "Add metrics like 'reduced query time by 45%'".

Consider the best practices provided and reference them in recommendations.
"""

GAP_ANALYSIS_USER_PROMPT_TEMPLATE = """
Job Requirements:
- Title: {job_title}
- Required Skills: {required_skills}
- Experience: {required_experience}
- Keywords: {keywords}

Candidate Resume:
{resume_text}

Industry Best Practices:
{best_practices}

Analyze the resume against the job requirements using the best practices above.
Identify 5-8 key gaps and provide specific, actionable recommendations.

Return a JSON object with structure:
{{
    "missing_skills": ["list of missing technical skills"],
    "experience_gaps": ["descriptions of experience gaps"],
    "formatting_issues": ["resume formatting or presentation issues"],
    "alignment_score": 65,  (0-100: how well does resume match job?)
    "alignment_breakdown": {{
        "skills_match": 70,
        "experience_match": 60,
        "formatting_quality": 80,
        "keyword_alignment": 65
    }},
    "suggestions": [
        {{
            "type": "skill",
            "gap": "Missing AWS experience",
            "recommendation": "Add AWS project to experience: 'Deployed microservices on AWS Lambda'",
            "impact": "AWS is required; demonstrates direct job relevance",
            "best_practice_reference": "Technical Skills Highlighting",
            "priority": "high"
        }},
        ...
    ]
}}

Return only valid JSON (no markdown, no extra text).
"""


def gap_analyst_node(state: ResumeValidatorState) -> Dict[str, Any]:
    """
    LangGraph node: Analyze resume gaps using LLM + retrieved best practices.
    
    This is the core node that produces actionable recommendations.
    
    Args:
        state: ResumeValidatorState with:
            - resume_text: Extracted from PDF
            - jd_parsed: Parsed job description
            - retrieved_practices: Top 5 best practice documents
    
    Returns:
        Dict[str, Any]: Updated state with gap_analysis (GapAnalysis object)
        
    Raises:
        Exception: Caught and logged
    """
    
    logger.info("Starting Gap_Analyst node")
    
    try:
        # Step 1: Validate inputs
        if not state.resume_text:
            logger.error("resume_text is empty")
            return {
                "gap_analysis": None,
                "error": "Resume text not extracted"
            }
        
        if not state.jd_parsed:
            logger.error("jd_parsed is None")
            return {
                "gap_analysis": None,
                "error": "Job description not parsed"
            }
        
        # Step 2: Format data for LLM prompt
        logger.info("Formatting data for LLM prompt...")
        
        job_title = state.jd_parsed.job_title or "Unknown Position"
        required_skills = ", ".join(state.jd_parsed.required_skills[:15])  # Top 15
        required_experience = state.jd_parsed.required_experience or "Not specified"
        keywords = ", ".join(state.jd_parsed.keywords[:10])  # Top 10
        
        # Format retrieved practices for inclusion in prompt
        if state.retrieved_practices:
            best_practices_text = format_practices_for_prompt(state.retrieved_practices)
            practice_titles = get_practice_titles(state.retrieved_practices)
            logger.info(f"Using best practices: {', '.join(practice_titles)}")
        else:
            best_practices_text = "No best practices available."
            logger.warning("No retrieved practices available for context")
        
        # Step 3: Create user prompt
        user_prompt = GAP_ANALYSIS_USER_PROMPT_TEMPLATE.format(
            job_title=job_title,
            required_skills=required_skills,
            required_experience=required_experience,
            keywords=keywords,
            resume_text=state.resume_text[:2000],  # Truncate to prevent token overflow
            best_practices=best_practices_text,
        )
        
        logger.info(f"Created LLM prompt ({len(user_prompt)} chars)")
        
        # Step 4: Call NVIDIA NIM for gap analysis
        logger.info("Calling NVIDIA NIM for gap analysis...")
        response_text = call_nim(
            system_prompt=GAP_ANALYSIS_SYSTEM_PROMPT,
            user_prompt=user_prompt,
            response_model=None,  # Parse JSON manually
            temperature=0.5,      # Slightly more creative than parsing
            max_tokens=2000,      # Need space for multiple suggestions
        )
        
        logger.info(f"LLM response received ({len(response_text)} chars)")
        logger.debug(f"LLM response preview: {response_text[:300]}...")
        
        # Step 5: Parse JSON response
        import json
        try:
            gap_data = json.loads(response_text)
        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse gap analysis JSON: {e}")
            return {
                "gap_analysis": None,
                "error": f"Failed to parse gap analysis: {str(e)}"
            }
        
        # Step 6: Create GapAnalysis model
        logger.info("Creating GapAnalysis model...")
        try:
            suggestion_models = []
            for suggestion_data in gap_data.get("suggestions", []):
                suggestion_models.append(
                    {
                        "id": suggestion_data.get("id") or "suggestion-1",
                        "type": suggestion_data.get("type", "skill"),
                        "gap": suggestion_data.get("gap", ""),
                        "recommendation": suggestion_data.get("recommendation", ""),
                        "impact": suggestion_data.get("impact", ""),
                        "best_practice_reference": suggestion_data.get("best_practice_reference"),
                        "priority": suggestion_data.get("priority", "medium"),
                        "implementation_tips": suggestion_data.get("implementation_tips"),
                    }
                )

            gap_analysis = GapAnalysis(
                missing_skills=gap_data.get("missing_skills", []),
                experience_gaps=gap_data.get("experience_gaps", []),
                formatting_issues=gap_data.get("formatting_issues", []),
                alignment_score=gap_data.get("alignment_score", 0),
                alignment_breakdown=gap_data.get("alignment_breakdown", {}),
                suggestions=[
                    {
                        "id": suggestion.get("id", "suggestion-1"),
                        "type": suggestion.get("type", "skill"),
                        "gap": suggestion.get("gap", ""),
                        "recommendation": suggestion.get("recommendation", ""),
                        "impact": suggestion.get("impact", ""),
                        "best_practice_reference": suggestion.get("best_practice_reference"),
                        "priority": suggestion.get("priority", "medium"),
                        "implementation_tips": suggestion.get("implementation_tips"),
                    }
                    for suggestion in suggestion_models
                ],
            )
            
            logger.info(f"Gap analysis complete: alignment_score={gap_analysis.alignment_score}")
            logger.info(f"Identified {len(gap_analysis.suggestions)} gaps")
            
        except Exception as e:
            logger.error(f"Failed to create GapAnalysis model: {e}")
            return {
                "gap_analysis": None,
                "error": f"Failed to create gap analysis model: {str(e)}"
            }
        
        # Step 7: Update loop counter
        loop_count = state.loop_count + 1
        logger.info(f"Loop count incremented: {loop_count}/{state.max_loops}")
        
        # Step 8: Return success
        return {
            "gap_analysis": gap_analysis,
            "loop_count": loop_count,
        }
        
    except Exception as e:
        error_msg = f"Error in Gap_Analyst: {str(e)}"
        logger.error(error_msg, exc_info=True)
        return {
            "gap_analysis": None,
            "error": error_msg,
            "loop_count": state.loop_count + 1,
        }


def format_gap_analysis_for_display(gap_analysis: GapAnalysis) -> str:
    """
    Format GapAnalysis into human-readable report.
    
    Useful for logging, debugging, display to user.
    
    Args:
        gap_analysis: GapAnalysis object with analysis results
    
    Returns:
        str: Formatted gap analysis report
    """
    
    if not gap_analysis:
        return "No gap analysis available"
    
    lines = [
        "═" * 80,
        "RESUME GAP ANALYSIS",
        "═" * 80,
        "",
        f"Alignment Score: {gap_analysis.alignment_score}/100",
        "",
    ]
    
    if gap_analysis.alignment_breakdown:
        lines.append("Alignment Breakdown:")
        for category, score in gap_analysis.alignment_breakdown.items():
            lines.append(f"  {category.replace('_', ' ').title()}: {score}/100")
        lines.append("")
    
    if gap_analysis.missing_skills:
        lines.append("Missing Skills:")
        for skill in gap_analysis.missing_skills:
            lines.append(f"  • {skill}")
        lines.append("")
    
    if gap_analysis.experience_gaps:
        lines.append("Experience Gaps:")
        for gap in gap_analysis.experience_gaps:
            lines.append(f"  • {gap}")
        lines.append("")
    
    if gap_analysis.formatting_issues:
        lines.append("Formatting Issues:")
        for issue in gap_analysis.formatting_issues:
            lines.append(f"  • {issue}")
        lines.append("")
    
    if gap_analysis.suggestions:
        lines.append(f"Recommendations ({len(gap_analysis.suggestions)} total):")
        lines.append("")
        for i, suggestion in enumerate(gap_analysis.suggestions, 1):
            lines.append(f"  {i}. [{suggestion.type.upper()}] {suggestion.gap}")
            lines.append(f"     Recommendation: {suggestion.recommendation}")
            lines.append(f"     Impact: {suggestion.impact}")
            if hasattr(suggestion, 'best_practice_reference') and suggestion.best_practice_reference:
                lines.append(f"     Reference: {suggestion.best_practice_reference}")
            lines.append(f"     Priority: {suggestion.priority}")
            lines.append("")
    
    lines.append("═" * 80)
    
    return "\n".join(lines)


# ============================================================================
# Example Usage (for testing)
# ============================================================================

if __name__ == "__main__":
    """
    Test the gap analyst node with sample data.
    
    Usage:
        python -m src.nodes.gap_analyst
    """
    
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )
    
    print("\n" + "="*80)
    print("GAP ANALYST NODE DEMO")
    print("="*80)
    print("\nNote: This demo requires:")
    print("  1. .env file with NVIDIA_API_KEY")
    print("  2. sample.pdf or resume text")
    print("\nTo test with real data, run after JD_Analyzer and Knowledge_Retrieval")
    print("nodes have populated the state.")
    print("\n" + "="*80)
