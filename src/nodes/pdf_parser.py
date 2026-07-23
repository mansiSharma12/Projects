"""
PDF Parser Node - Extract Resume Text from PDF

This node reads the resume PDF file and extracts all text content.
It validates that the PDF exists and contains readable content.

Node Input: ResumeValidatorState with resume_pdf_path
Node Output: resume_text, resume_extracted flag, or error
"""

import logging
from pathlib import Path
from typing import Any, Dict

from pypdf import PdfReader

from src.models.schemas import ResumeValidatorState

logger = logging.getLogger(__name__)


def pdf_parser_node(state: ResumeValidatorState) -> Dict[str, Any]:
    """
    LangGraph node: Extract text from resume PDF.
    
    This is the first node in the workflow. It:
    1. Validates that the PDF file exists
    2. Opens and reads the PDF using pypdf
    3. Extracts text from all pages
    4. Validates that extracted text is non-empty
    5. Updates state with extracted text
    
    Args:
        state: ResumeValidatorState with resume_pdf_path set
    
    Returns:
        Dict[str, Any]: Updated state with resume_text and resume_extracted
        
    Raises:
        Exception: Caught and logged, workflow continues with error field
    
    Example:
        state = ResumeValidatorState(
            resume_pdf_path="resume.pdf",
            ...
        )
        result = pdf_parser_node(state)
        # result = {"resume_text": "Senior Engineer...", "resume_extracted": True}
    """
    
    logger.info("Starting PDF_Parser node")
    logger.info(f"Resume PDF path: {state.resume_pdf_path}")
    
    try:
        # Step 1: Validate input
        if not state.resume_pdf_path:
            error_msg = "resume_pdf_path is empty"
            logger.error(error_msg)
            return {
                "resume_text": "",
                "resume_extracted": False,
                "error": error_msg
            }
        
        # Step 2: Check file exists
        pdf_path = Path(state.resume_pdf_path)
        if not pdf_path.exists():
            error_msg = f"PDF file not found: {state.resume_pdf_path}"
            logger.error(error_msg)
            return {
                "resume_text": "",
                "resume_extracted": False,
                "error": error_msg
            }
        
        logger.info(f"PDF file found: {pdf_path.stat().st_size} bytes")
        
        # Step 3: Open and read PDF
        logger.info("Opening PDF file...")
        pdf_reader = PdfReader(pdf_path)
        
        num_pages = len(pdf_reader.pages)
        logger.info(f"PDF contains {num_pages} pages")
        
        # Step 4: Extract text from all pages
        logger.info("Extracting text from all pages...")
        extracted_text = ""
        
        for page_num, page in enumerate(pdf_reader.pages, 1):
            try:
                page_text = page.extract_text()
                if page_text:
                    extracted_text += page_text + "\n"
                logger.debug(f"Extracted {len(page_text)} chars from page {page_num}")
            except Exception as e:
                logger.warning(f"Error extracting page {page_num}: {e}")
                continue
        
        # Step 5: Validate extracted text
        extracted_text = extracted_text.strip()
        if not extracted_text:
            error_msg = f"No text could be extracted from {num_pages} pages"
            logger.error(error_msg)
            return {
                "resume_text": "",
                "resume_extracted": False,
                "error": error_msg
            }
        
        logger.info(f"Successfully extracted {len(extracted_text)} characters from resume")
        logger.debug(f"First 200 chars: {extracted_text[:200]}...")
        
        # Step 6: Return success
        return {
            "resume_text": extracted_text,
            "resume_extracted": True,
        }
        
    except Exception as e:
        error_msg = f"Error parsing PDF: {str(e)}"
        logger.error(error_msg, exc_info=True)
        return {
            "resume_text": "",
            "resume_extracted": False,
            "error": error_msg
        }


def validate_pdf_file(pdf_path: str) -> tuple[bool, str]:
    """
    Validate that a PDF file exists and is readable.
    
    Useful for pre-flight checks before running workflow.
    
    Args:
        pdf_path: Path to PDF file
    
    Returns:
        tuple: (is_valid: bool, message: str)
    
    Example:
        is_valid, msg = validate_pdf_file("resume.pdf")
        if not is_valid:
            print(f"Invalid: {msg}")
    """
    
    path = Path(pdf_path)
    
    if not path.exists():
        return False, f"File not found: {pdf_path}"
    
    if not path.is_file():
        return False, f"Path is not a file: {pdf_path}"
    
    if path.suffix.lower() != ".pdf":
        return False, f"File is not a PDF: {pdf_path}"
    
    if path.stat().st_size == 0:
        return False, f"PDF file is empty: {pdf_path}"
    
    # Try to open it
    try:
        reader = PdfReader(pdf_path)
        if len(reader.pages) == 0:
            return False, f"PDF has no pages: {pdf_path}"
    except Exception as e:
        return False, f"PDF is corrupted or unreadable: {str(e)}"
    
    return True, "PDF is valid and readable"


# ============================================================================
# Example Usage (for testing)
# ============================================================================

if __name__ == "__main__":
    """
    Test the PDF parser node with sample data.
    
    Usage:
        python -m src.nodes.pdf_parser
    """
    import sys
    
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )
    
    # Check if sample resume exists
    sample_pdf = Path("sample.pdf")
    
    if not sample_pdf.exists():
        print("\n" + "="*80)
        print("PDF PARSER NODE TEST")
        print("="*80)
        print(f"\n❌ Sample PDF not found at: {sample_pdf.absolute()}")
        print("\nTo test this node, provide a PDF file named 'sample.pdf'")
        print("in the Resume_Matcher directory.")
        sys.exit(1)
    
    # Validate and test
    is_valid, msg = validate_pdf_file(str(sample_pdf))
    print("\n" + "="*80)
    print("PDF PARSER NODE TEST")
    print("="*80)
    print(f"\n📄 Validating: {sample_pdf}")
    print(f"   Result: {'✓ Valid' if is_valid else '✗ Invalid'}")
    print(f"   Message: {msg}\n")
    
    if is_valid:
        # Create test state
        test_state = ResumeValidatorState(
            resume_pdf_path=str(sample_pdf),
            job_description="Test",
        )
        
        # Run the node
        print("Running PDF_Parser node...\n")
        result = pdf_parser_node(test_state)
        
        # Display results
        print(f"✓ Extraction successful")
        print(f"  Characters extracted: {len(result['resume_text'])}")
        print(f"  resume_extracted: {result['resume_extracted']}")
        print(f"\n📋 First 300 characters of extracted text:")
        print("-" * 80)
        print(result['resume_text'][:300])
        print("-" * 80)
        print("\n" + "="*80)
