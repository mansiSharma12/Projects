"""
LangGraph Workflow Nodes for Resume Validator

This package contains the 5 nodes of the resume validation workflow:

1. PDF_Parser: Extract text from resume PDF
2. JD_Analyzer: Parse job description and extract requirements
3. Knowledge_Retrieval: Retrieve relevant HR best practices via RAG
4. Gap_Analyst: Analyze gaps between resume and requirements (augmented with practices)
5. Final_Reviewer: Review quality and decide if refinement loop continues

Node Execution Order:
┌─────────────────────────────────────────────────────────────┐
│                                                              │
│  PDF_Parser                                                 │
│      ↓                                                       │
│  JD_Analyzer                                                │
│      ↓                                                       │
│  Knowledge_Retrieval ← RAG HERE                             │
│      ↓                                                       │
│  Gap_Analyst (uses retrieved practices)                     │
│      ↓                                                       │
│  Final_Reviewer                                             │
│      ├─ If is_specific_enough=False → Loop back to Gap     │
│      │  (max 3 iterations)                                  │
│      └─ If is_specific_enough=True → End                   │
│                                                              │
└─────────────────────────────────────────────────────────────┘

Each node receives ResumeValidatorState as input and returns
a dictionary of updated fields to be merged back into state.
"""

from .knowledge_retrieval import (
    knowledge_retrieval_node,
    create_query_for_rag,
    format_practices_for_prompt,
    get_practice_titles,
)

__all__ = [
    "knowledge_retrieval_node",
    "create_query_for_rag",
    "format_practices_for_prompt",
    "get_practice_titles",
]
