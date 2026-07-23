"""
Main Workflow - LangGraph State Machine Assembly

This file orchestrates all 5 nodes into a single LangGraph workflow:
1. PDF_Parser: Extract resume text from PDF
2. JD_Analyzer: Parse job description requirements
3. Knowledge_Retrieval: Get relevant best practices via RAG
4. Gap_Analyst: Analyze gaps with LLM + best practices
5. Final_Reviewer: Evaluate quality and control loop

Workflow Pattern:
PDF_Parser → JD_Analyzer → Knowledge_Retrieval → Gap_Analyst → Final_Reviewer
                                                       ↓
                                                   (if not specific enough)
                                                       ↓
                                                   Loop back to Gap_Analyst
                                                   (max 3 iterations)
"""

import argparse
import logging
import os
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any, Dict, Optional

try:
    from dotenv import load_dotenv
except ImportError:  # pragma: no cover - optional dependency in some Python envs
    def load_dotenv(*_args, **_kwargs):
        return False

from langgraph.graph import StateGraph, END

from src.models.schemas import ResumeValidatorState


PROJECT_ROOT = Path(__file__).resolve().parent.parent
for env_path in (Path.cwd() / ".env", PROJECT_ROOT / ".env"):
    if env_path.exists():
        load_dotenv(env_path, override=False)


def _state_to_dict(state: Any) -> Dict[str, Any]:
    if isinstance(state, dict):
        return dict(state)
    if hasattr(state, "__dict__"):
        return {k: v for k, v in vars(state).items() if not k.startswith("__")}
    return dict(state)


def _dict_to_state(data: Dict[str, Any]) -> ResumeValidatorState:
    state = ResumeValidatorState()
    for key, value in data.items():
        setattr(state, key, value)
    return state

logger = logging.getLogger(__name__)


def _read_text_from_input_file(file_path: Path) -> str:
    """Read text content from common input file formats such as txt, md, and docx."""
    suffix = file_path.suffix.lower()

    if suffix == ".docx":
        try:
            with zipfile.ZipFile(file_path) as archive:
                document_xml = archive.read("word/document.xml")
            root = ET.fromstring(document_xml)
            namespace = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
            paragraphs = [
                "".join(text.text or "" for text in paragraph.findall(".//w:t", namespace))
                for paragraph in root.findall(".//w:p", namespace)
            ]
            text = "\n".join(part for part in paragraphs if part).strip()
            if text:
                return text
        except Exception as exc:
            logger.warning(f"Failed to read DOCX file {file_path}: {exc}")

        try:
            return file_path.read_text(encoding="utf-8", errors="ignore").strip()
        except Exception as exc:
            logger.warning(f"Failed to read DOCX fallback text from {file_path}: {exc}")
            return ""

    try:
        return file_path.read_text(encoding="utf-8", errors="ignore").strip()
    except Exception as exc:
        logger.warning(f"Failed to read input file {file_path}: {exc}")
        return ""


def prepare_state_from_folder(input_dir: str, state: Optional[ResumeValidatorState] = None) -> ResumeValidatorState:
    """
    Populate ResumeValidatorState from a folder containing input files.

    Expected files:
    - resume.pdf: PDF resume
    - job_description.txt: plain text job description

    If state already has values, those are preserved.
    """
    state = state or ResumeValidatorState()
    input_path = Path(input_dir)

    if not input_path.exists() or not input_path.is_dir():
        logger.warning(f"Input folder not found or not a directory: {input_dir}")
        return state

    if not state.resume_pdf_path:
        resume_candidates = sorted(input_path.glob("*.pdf"))
        if resume_candidates:
            state.resume_pdf_path = str(resume_candidates[0])
            logger.info(f"Resolved resume PDF from folder: {state.resume_pdf_path}")

    if not state.job_description:
        candidate_names = [
            "job_description.txt",
            "job-description.txt",
            "jd.txt",
            "job_desc.txt",
            "job_description.md",
            "job-description.md",
            "jd.md",
            "jobdescription.docx",
            "job_description.docx",
            "jd.docx",
        ]

        for candidate_name in candidate_names:
            candidate_path = input_path / candidate_name
            if candidate_path.exists() and candidate_path.is_file():
                state.job_description = _read_text_from_input_file(candidate_path)
                logger.info(f"Resolved job description from folder: {candidate_path}")
                break

        if not state.job_description:
            text_candidates = (
                sorted(input_path.glob("*.txt"))
                + sorted(input_path.glob("*.md"))
                + sorted(input_path.glob("*.docx"))
                + sorted(input_path.glob("*.doc"))
            )
            if text_candidates:
                first_text = text_candidates[0]
                state.job_description = _read_text_from_input_file(first_text)
                logger.info(f"Resolved job description from folder fallback: {first_text}")

    return state


def build_workflow() -> StateGraph:
    """
    Build the complete LangGraph workflow.
    
    Creates a StateGraph with 5 nodes and conditional routing:
    - Sequential nodes: PDF_Parser → JD_Analyzer → Knowledge_Retrieval → Gap_Analyst
    - Conditional edge: Final_Reviewer → Gap_Analyst (if not specific) or END
    
    Returns:
        StateGraph: Compiled workflow ready for execution
    
    Example:
        workflow = build_workflow()
        
        state = ResumeValidatorState(
            resume_pdf_path="resume.pdf",
            job_description="Senior Python Engineer...",
        )
        
        result = workflow.invoke(state)
        print(result["validator_report"])
    """
    
    from src.nodes.pdf_parser import pdf_parser_node
    from src.nodes.jd_analyzer import jd_analyzer_node
    from src.nodes.knowledge_retrieval import knowledge_retrieval_node
    from src.nodes.gap_analyst import gap_analyst_node
    from src.nodes.final_reviewer import final_reviewer_node

    logger.info("Building Resume Validator workflow...")
    
    # Create state graph
    workflow = StateGraph(ResumeValidatorState)
    
    # Node 1: PDF Parser
    logger.info("Adding node: PDF_Parser")
    workflow.add_node("pdf_parser", pdf_parser_node)
    
    # Node 2: JD Analyzer
    logger.info("Adding node: JD_Analyzer")
    workflow.add_node("jd_analyzer", jd_analyzer_node)
    
    # Node 3: Knowledge Retrieval (RAG)
    logger.info("Adding node: Knowledge_Retrieval")
    workflow.add_node("knowledge_retrieval", knowledge_retrieval_node)
    
    # Node 4: Gap Analyst
    logger.info("Adding node: Gap_Analyst")
    workflow.add_node("gap_analyst", gap_analyst_node)
    
    # Node 5: Final Reviewer
    logger.info("Adding node: Final_Reviewer")
    workflow.add_node("final_reviewer", final_reviewer_node)
    
    # Sequential edges: PDF_Parser → JD_Analyzer → Knowledge_Retrieval → Gap_Analyst
    logger.info("Adding sequential edges...")
    workflow.add_edge("pdf_parser", "jd_analyzer")
    workflow.add_edge("jd_analyzer", "knowledge_retrieval")
    workflow.add_edge("knowledge_retrieval", "gap_analyst")
    workflow.add_edge("gap_analyst", "final_reviewer")
    
    # Conditional edge: Final_Reviewer routes based on is_specific_enough
    logger.info("Adding conditional edge: Final_Reviewer → Gap_Analyst or END")
    
    def route_final_reviewer(state: ResumeValidatorState) -> str:
        """Route based on the final review decision."""
        state_dict = _state_to_dict(state)
        is_specific_enough = state_dict.get("is_specific_enough", True)

        if is_specific_enough:
            logger.info("Routing: Final_Reviewer → END (workflow complete)")
            return "end"
        logger.info(f"Routing: Final_Reviewer → Gap_Analyst (loop {state_dict.get('loop_count', 1)})")
        return "gap_analyst"
    
    workflow.add_conditional_edges(
        "final_reviewer",
        route_final_reviewer,
        {
            "end": END,
            "gap_analyst": "gap_analyst",
        }
    )
    
    # Set entry point
    logger.info("Setting entry point: pdf_parser")
    workflow.set_entry_point("pdf_parser")
    
    logger.info("Workflow graph built successfully")
    
    return workflow


def compile_workflow(workflow: StateGraph):
    """
    Compile the workflow into executable form.
    
    Args:
        workflow: StateGraph to compile
    
    Returns:
        Compiled workflow ready for invoke()
    
    Example:
        workflow = build_workflow()
        compiled = compile_workflow(workflow)
        result = compiled.invoke(state)
    """
    
    logger.info("Compiling workflow...")
    compiled = workflow.compile()
    logger.info("Workflow compiled successfully")
    
    return compiled


def get_workflow() -> Any:
    """
    Convenience function: Build and compile workflow in one call.
    
    Returns:
        Compiled workflow ready for execution
    
    Example:
        workflow = get_workflow()
        result = workflow.invoke(state)
    """
    
    workflow = build_workflow()
    return compile_workflow(workflow)


# ============================================================================
# Main Execution
# ============================================================================

if __name__ == "__main__":
    """
    Test the complete workflow with sample data or a folder of inputs.
    
    Usage:
        python -m src.workflow
        python -m src.workflow --input-dir path/to/folder
    
    Requirements:
        - .env file with NVIDIA_API_KEY
        - resume PDF and job description file in input folder
    """
    
    import logging
    from src.nodes.final_reviewer import format_final_report_for_display

    parser = argparse.ArgumentParser(description="Run the resume validator workflow")
    parser.add_argument(
        "--input-dir",
        default="sample_inputs",
        help="Folder containing resume.pdf and job_description.txt",
    )
    args = parser.parse_args()
    
    # Configure logging
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )
    
    print("\n" + "="*80)
    print("RESUME VALIDATOR WORKFLOW - COMPLETE TEST")
    print("="*80)
    
    # Get workflow
    try:
        workflow = get_workflow()
        logger.info("✓ Workflow compiled successfully")
    except Exception as e:
        logger.error(f"✗ Failed to compile workflow: {e}")
        exit(1)
    
    # Prepare input from folder
    print(f"\nPreparing input from folder: {args.input_dir}")
    state = prepare_state_from_folder(args.input_dir)

    if not state.resume_pdf_path or not state.job_description:
        logger.warning("No resume PDF or job description found in input folder; falling back to sample defaults")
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
        
        Experience Required:
        - 5+ years backend development
        - 3+ years with Python
        - 2+ years with AWS
        
        Nice to Have:
        - GraphQL experience
        - Redis/caching
        
        Compensation: $150K - $200K
        """
        state = ResumeValidatorState(
            resume_pdf_path=state.resume_pdf_path or "sample.pdf",
            job_description=state.job_description or sample_jd,
        )
    
    logger.info(f"Created initial state")
    logger.info(f"  PDF: {state.resume_pdf_path}")
    logger.info(f"  Job description: {len(state.job_description)} chars")
    
    # Run workflow
    print("\nExecuting workflow...\n")
    try:
        result = workflow.invoke(state)
        logger.info("✓ Workflow completed successfully")
    except Exception as e:
        logger.error(f"✗ Workflow failed: {e}", exc_info=True)
        exit(1)
    
    # Display results
    print("\n" + "="*80)
    report_text = ""
    if isinstance(result, dict):
        report = result.get("final_report") or result.get("validator_report")
        if result.get("error"):
            report_text = f"✗ Workflow Error: {result['error']}"
            print(report_text)
        elif report:
            report_text = format_final_report_for_display(report)
            print(report_text)
        else:
            state_result = _state_to_dict(result)
            report = state_result.get("final_report") or state_result.get("validator_report")
            if report:
                report_text = format_final_report_for_display(report)
                print(report_text)
            else:
                report_text = "✗ No validator report generated"
                print(report_text)
    else:
        report = getattr(result, "final_report", None) or getattr(result, "validator_report", None)
        if report:
            report_text = format_final_report_for_display(report)
            print(report_text)
        else:
            report_text = "✗ No validator report generated"
            print(report_text)

    output_path = PROJECT_ROOT / "final_report.txt"
    try:
        output_path.write_text(report_text, encoding="utf-8")
        logger.info(f"Wrote final report to {output_path}")
    except Exception as exc:
        logger.warning(f"Could not write final report to file: {exc}")

    print("="*80)
