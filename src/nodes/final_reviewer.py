"""
Final Reviewer Node - Evaluate Gap Analysis Quality and Route Workflow

This node:
1. Evaluates if gap_analysis suggestions are specific/actionable enough
2. Decides whether to loop back to Gap_Analyst or end workflow
3. Consolidates all workflow data into final ValidatorReport
4. Controls the conditional edge in the LangGraph
"""

import logging
from typing import Any, Dict, Literal

from src.models.schemas import ValidatorReport, ResumeValidatorState

logger = logging.getLogger(__name__)


def final_reviewer_node(state: ResumeValidatorState) -> Dict[str, Any]:
    """
    LangGraph node: Evaluate gap analysis quality and route workflow.
    
    This node:
    1. Validates gap_analysis exists and has suggestions
    2. Evaluates quality: specificity, actionability, relevance
    3. Checks loop count (max 3 iterations)
    4. Decides: Loop back to Gap_Analyst or finish?
    5. Creates final ValidatorReport
    
    Args:
        state: ResumeValidatorState with gap_analysis and loop_count
    
    Returns:
        Dict with:
            - is_specific_enough (bool): Route decision
            - validator_report (ValidatorReport): Final consolidated output
            - error: If something went wrong
    """
    
    logger.info(f"Starting Final_Reviewer node (iteration {state.loop_count})")
    
    try:
        # Step 1: Validate inputs
        if not state.gap_analysis:
            logger.error("gap_analysis is None - cannot review")
            return {
                "is_specific_enough": False,
                "validator_report": None,
                "error": "No gap analysis available to review"
            }
        
        # Step 2: Evaluate quality
        logger.info("Evaluating gap analysis quality...")
        quality_score = evaluate_gap_analysis_quality(state.gap_analysis)
        logger.info(f"Quality score: {quality_score}/100")
        
        # Step 3: Check loop count
        logger.info(f"Loop count: {state.loop_count}/{state.max_loops}")
        at_max_loops = state.loop_count >= state.max_loops
        
        # Step 4: Decide: is analysis specific enough?
        # Quality threshold: >=70 is good, <70 needs refinement
        is_specific_enough = quality_score >= 70 or at_max_loops
        
        logger.info(f"Decision: is_specific_enough = {is_specific_enough}")
        if is_specific_enough and quality_score < 70:
            logger.info("Note: Reached max loops, finalizing despite lower quality")
        if not is_specific_enough:
            logger.info("Routing back to Gap_Analyst for refinement")
        
        # Step 5: Create final ValidatorReport
        logger.info("Creating final ValidatorReport...")
        validator_report = ValidatorReport(
            alignment_score=state.gap_analysis.alignment_score,
            alignment_breakdown=state.gap_analysis.alignment_breakdown,
            is_specific_enough=is_specific_enough,
            quality_score=quality_score,
            quality_feedback=build_quality_feedback(state.gap_analysis, quality_score),
            refinement_items=build_refinement_items(state.gap_analysis),
            summary=build_summary(state.gap_analysis, quality_score),
            gap_analysis=state.gap_analysis,
            final_suggestions=[
                suggestion.model_dump() if hasattr(suggestion, "model_dump") else suggestion
                for suggestion in state.gap_analysis.suggestions
            ],
            confidence_score=confidence_score_for_quality(quality_score),
            processing_metadata={
                "total_loops": state.loop_count,
                "llm_calls": state.llm_calls,
                "processing_time_seconds": 0.0,
                "model_used": "meta/llama-3.1-70b-instruct",
                "timestamp": "",
            },
        )
        
        logger.info(f"Final report created (quality_score={quality_score})")
        
        # Step 6: Return routing decision
        return {
            "is_specific_enough": is_specific_enough,
            "validator_report": validator_report,
            "final_report": validator_report,
        }
        
    except Exception as e:
        error_msg = f"Error in Final_Reviewer: {str(e)}"
        logger.error(error_msg, exc_info=True)
        return {
            "is_specific_enough": True,  # Force end on error
            "validator_report": None,
            "error": error_msg
        }


def evaluate_gap_analysis_quality(gap_analysis) -> int:
    """
    Score gap analysis quality on 0-100 scale.
    
    Evaluates:
    - Number of suggestions (more is better, up to a limit)
    - Specificity of suggestions (vague vs detailed)
    - Suggestion priority distribution
    - Presence of best practice references
    
    Args:
        gap_analysis: GapAnalysis object
    
    Returns:
        int: Quality score 0-100
    
    Example:
        gap_analysis with 5 specific suggestions with references = 80
        gap_analysis with 2 vague suggestions, no references = 40
    """
    
    logger.debug("Evaluating gap analysis quality...")
    
    score = 50  # Base score
    
    # Criterion 1: Number of suggestions
    suggestion_count = len(gap_analysis.suggestions) if gap_analysis.suggestions else 0
    if suggestion_count >= 5:
        score += 15  # Good number of suggestions
    elif suggestion_count >= 3:
        score += 10
    elif suggestion_count >= 1:
        score += 5
    else:
        logger.warning("No suggestions in gap analysis")
    
    # Criterion 2: Specificity (check recommendation length and keywords)
    if gap_analysis.suggestions:
        specific_suggestions = 0
        for suggestion in gap_analysis.suggestions:
            rec = suggestion.recommendation or ""
            # Specific recommendations are longer and contain examples
            if len(rec) > 100 and ("example:" in rec.lower() or ":" in rec):
                specific_suggestions += 1
        
        specificity_ratio = specific_suggestions / len(gap_analysis.suggestions)
        if specificity_ratio > 0.8:
            score += 20  # Most suggestions are specific
        elif specificity_ratio > 0.5:
            score += 10
        elif specificity_ratio > 0.2:
            score += 5
        else:
            logger.warning(f"Low specificity: {specificity_ratio}")
    
    # Criterion 3: Priority distribution (should have high priority items)
    if gap_analysis.suggestions:
        high_priority_count = sum(
            1 for s in gap_analysis.suggestions 
            if hasattr(s, 'priority') and s.priority == "high"
        )
        if high_priority_count > 0:
            score += 10
    
    # Criterion 4: Best practice references
    if gap_analysis.suggestions:
        referenced = sum(
            1 for s in gap_analysis.suggestions
            if hasattr(s, 'best_practice_reference') and s.best_practice_reference
        )
        ref_ratio = referenced / len(gap_analysis.suggestions)
        if ref_ratio > 0.7:
            score += 10  # Most have references
        elif ref_ratio > 0.3:
            score += 5
    
    # Criterion 5: Alignment score
    alignment = gap_analysis.alignment_score
    if alignment >= 75:
        score += 10  # Strong alignment
    elif alignment >= 60:
        score += 5
    # Low alignment is okay - resume might be weak
    
    # Clamp to 0-100
    score = max(0, min(100, score))
    
    logger.debug(f"Quality score: {score}/100")
    return score


def build_quality_feedback(gap_analysis, quality_score: int) -> str:
    if not gap_analysis.suggestions:
        return "No actionable suggestions were generated."

    return (
        f"The analysis produced {len(gap_analysis.suggestions)} suggestions with "
        f"an overall quality score of {quality_score}/100."
    )


def build_refinement_items(gap_analysis) -> list[str]:
    if not gap_analysis.suggestions:
        return ["Add more concrete recommendations"]

    return [
        suggestion.gap
        for suggestion in gap_analysis.suggestions
        if getattr(suggestion, "priority", "medium") == "high"
    ]


def build_summary(gap_analysis, quality_score: int) -> str:
    return (
        f"Resume alignment score is {gap_analysis.alignment_score}/100 with "
        f"{len(gap_analysis.suggestions)} recommendations and a quality score of {quality_score}/100."
    )


def confidence_score_for_quality(quality_score: int) -> float:
    return round(min(100.0, max(0.0, quality_score)), 2)


def format_final_report_for_display(validator_report: ValidatorReport) -> str:
    """
    Format final report into professional summary.
    
    Args:
        validator_report: ValidatorReport object
    
    Returns:
        str: Formatted report
    """
    
    if not validator_report:
        return "No final report available"
    
    lines = [
        "\n" + "="*80,
        "RESUME VALIDATOR - FINAL REPORT",
        "="*80,
        "",
        f"Alignment Score: {validator_report.alignment_score}/100",
        f"Quality Score: {validator_report.quality_score}/100",
        f"Confidence Score: {validator_report.confidence_score}/100",
        f"Status: {'FINALIZED' if validator_report.is_specific_enough else 'PENDING REVIEW'}",
        "",
    ]

    if validator_report.summary:
        lines.append("SUMMARY:")
        lines.append(f"  {validator_report.summary}")
        lines.append("")

    if validator_report.alignment_breakdown:
        lines.append("ALIGNMENT BREAKDOWN:")
        for category, score in validator_report.alignment_breakdown.items():
            scaled_score = max(0, min(100, float(score)))
            bar_length = int(round(scaled_score / 5))
            bar = "█" * bar_length + "░" * (20 - bar_length)
            lines.append(f"  {category.replace('_', ' ').title():.<25} {bar} {scaled_score:.0f}/100")
        lines.append("")

    if validator_report.gap_analysis and validator_report.gap_analysis.missing_skills:
        lines.append("MISSING SKILLS:")
        for skill in validator_report.gap_analysis.missing_skills[:10]:
            lines.append(f"  • {skill}")
        lines.append("")

    if validator_report.final_suggestions:
        lines.append(f"KEY RECOMMENDATIONS ({len(validator_report.final_suggestions)} total):")
        lines.append("")

        priorities = {"high": 1, "medium": 2, "low": 3}
        sorted_suggestions = sorted(
            validator_report.final_suggestions,
            key=lambda s: priorities.get(getattr(s, 'priority', 'medium'), 2)
        )

        for i, suggestion in enumerate(sorted_suggestions[:10], 1):
            if isinstance(suggestion, dict):
                suggestion_type = suggestion.get("type", "skill")
                gap = suggestion.get("gap", "")
                recommendation = suggestion.get("recommendation", "")
                priority = suggestion.get("priority", "medium")
                reference = suggestion.get("best_practice_reference")
            else:
                suggestion_type = getattr(suggestion, "type", "skill")
                gap = getattr(suggestion, "gap", "")
                recommendation = getattr(suggestion, "recommendation", "")
                priority = getattr(suggestion, "priority", "medium")
                reference = getattr(suggestion, "best_practice_reference", None)

            priority_emoji = "🔴" if priority == "high" else "🟡" if priority == "medium" else "🟢"
            lines.append(f"  {i}. {priority_emoji} [{suggestion_type.upper()}] {gap}")
            lines.append(f"     ➜ {recommendation}")
            if reference:
                lines.append(f"     📚 Reference: {reference}")
            lines.append("")
    
    lines.append("="*80 + "\n")
    
    return "\n".join(lines)


# ============================================================================
# Example Usage (for testing)
# ============================================================================

if __name__ == "__main__":
    """
    Test the final reviewer node.
    
    Usage:
        python -m src.nodes.final_reviewer
    """
    
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )
    
    print("\n" + "="*80)
    print("FINAL REVIEWER NODE DEMO")
    print("="*80)
    print("\nNote: This demo requires:")
    print("  1. Complete workflow state from prior nodes")
    print("  2. gap_analysis with suggestions")
    print("\nTo test with real data, run after Gap_Analyst node.")
    print("\n" + "="*80)
