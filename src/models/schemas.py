"""
Pydantic models for structured data validation and serialization.

All LLM responses are validated against these models.
"""

from typing import List, Optional, Literal, Dict, Any
from dataclasses import dataclass, field
from pydantic import BaseModel, Field


# ============================================================================
# OUTPUT MODELS (from LLM responses)
# ============================================================================

class ParsedJD(BaseModel):
    """Structured job description extracted by JD_Analyzer node."""
    
    job_title: str = Field(description="Job title extracted from JD")
    required_skills: List[str] = Field(
        description="List of required technical skills"
    )
    required_experience: str = Field(
        description="Required years and domain of experience"
    )
    certifications: List[str] = Field(
        description="Required or preferred certifications"
    )
    keywords: List[str] = Field(
        description="Important keywords extracted from JD"
    )
    nice_to_have: List[str] = Field(
        default_factory=list,
        description="Preferred but not required skills"
    )
    compensation_range: Optional[str] = Field(
        default=None,
        description="Salary range if mentioned"
    )


class Suggestion(BaseModel):
    """Single actionable improvement suggestion."""
    
    id: str = Field(description="Unique identifier for this suggestion")
    type: Literal["skill", "experience", "certification", "formatting"] = Field(
        description="Type of improvement needed"
    )
    gap: str = Field(
        description="What's missing from the resume"
    )
    recommendation: str = Field(
        description="Specific action to take"
    )
    impact: str = Field(
        description="Why this matters for the job"
    )
    best_practice_reference: Optional[str] = Field(
        default=None,
        description="Reference to HR best practice from RAG"
    )
    priority: Literal["high", "medium", "low"] = Field(
        description="Priority level of this improvement"
    )
    implementation_tips: Optional[str] = Field(
        default=None,
        description="Optional tips for implementing this suggestion"
    )


class GapAnalysis(BaseModel):
    """Core gap analysis output from Gap_Analyst node."""
    
    missing_skills: List[str] = Field(
        description="Required skills not present on resume"
    )
    experience_gaps: Any = Field(
        description="Gaps in years or domain experience"
    )
    formatting_issues: List[str] = Field(
        default_factory=list,
        description="Resume formatting or structural issues"
    )
    alignment_score: float = Field(
        ge=0, le=100,
        description="Overall alignment score (0-100)"
    )
    alignment_breakdown: Dict[str, float] = Field(
        description="Alignment by category (technical, domain, experience, formatting)"
    )
    suggestions: List[Suggestion] = Field(
        description="List of improvement suggestions"
    )


class ProcessingMetadata(BaseModel):
    """Metadata about workflow processing."""
    
    total_loops: int = Field(description="Number of refinement loops executed")
    llm_calls: int = Field(description="Total NVIDIA NIM API calls made")
    processing_time_seconds: float = Field(description="Total processing time")
    model_used: str = Field(description="LLM model name used")
    timestamp: str = Field(description="ISO timestamp of completion")


class ValidatorReport(BaseModel):
    """
    Final validation report - both node output and final user-facing output.
    Used by Final_Reviewer node to decide routing (loop or finish).
    Returned to user as the complete resume validation analysis.
    """
    
    # === Alignment Assessment ===
    alignment_score: float = Field(
        ge=0, le=100,
        description="Overall alignment score (0-100)"
    )
    alignment_breakdown: Dict[str, float] = Field(
        description="Alignment percentages by category (technical, domain, experience, formatting)"
    )
    
    # === Quality Assessment (used by Final_Reviewer for routing) ===
    is_specific_enough: bool = Field(
        description="Whether suggestions are specific and actionable (controls loop routing)"
    )
    quality_score: float = Field(
        ge=0, le=100,
        description="Quality score of suggestions (0-100)"
    )
    quality_feedback: str = Field(
        description="Detailed feedback on suggestion quality"
    )
    refinement_items: List[str] = Field(
        default_factory=list,
        description="Which suggestions need refinement"
    )
    
    # === Analysis & Suggestions ===
    summary: str = Field(
        description="Executive summary of alignment and recommendations"
    )
    gap_analysis: GapAnalysis = Field(
        description="Detailed gap analysis"
    )
    final_suggestions: List[Suggestion] = Field(
        description="All final improvement suggestions (refined through validation)"
    )
    
    # === Confidence & Metadata ===
    confidence_score: float = Field(
        ge=0, le=100,
        description="Confidence in analysis (0-100)"
    )
    processing_metadata: ProcessingMetadata = Field(
        description="Workflow execution metadata"
    )



# ============================================================================
# STATE MACHINE (LangGraph State)
# ============================================================================

@dataclass
class ResumeValidatorState:
    """
    LangGraph state object shared across all nodes.
    
    All nodes read from and write to this state.
    This is the single source of truth for the workflow.
    """
    
    # === INPUT PHASE ===
    resume_pdf_path: str = ""
    job_description: str = ""
    
    # === EXTRACTION PHASE ===
    resume_text: str = ""
    resume_extracted: bool = False
    
    # === PARSING PHASE ===
    resume_parsed: Dict[str, Any] = field(default_factory=dict)
    jd_parsed: Optional[ParsedJD] = None
    
    # === RAG PHASE ===
    retrieved_practices: List[str] = field(default_factory=list)
    
    # === ANALYSIS PHASE ===
    gap_analysis: Optional[GapAnalysis] = None
    suggestions: List[Suggestion] = field(default_factory=list)
    alignment_score: float = 0.0
    
    # === VALIDATION PHASE ===
    quality_feedback: str = ""
    specificity_check: bool = False
    is_specific_enough: bool = True
    final_suggestions: List[Suggestion] = field(default_factory=list)
    
    # === CONTROL FLOW ===
    loop_count: int = 0
    max_loops: int = 3
    
    # === OUTPUT PHASE ===
    final_report: Optional[ValidatorReport] = None
    
    # === ERROR HANDLING ===
    error: str = ""
    
    # === METADATA ===
    llm_calls: int = 0
    start_time: float = 0.0
