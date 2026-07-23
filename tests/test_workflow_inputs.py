import importlib
import os
import tempfile
import unittest
import zipfile
from pathlib import Path

from src.models.schemas import GapAnalysis, ResumeValidatorState, Suggestion
from src.nodes.final_reviewer import final_reviewer_node, format_final_report_for_display
from src.workflow import prepare_state_from_folder


def write_docx(path: Path, text: str) -> None:
    content = f"""<?xml version=\"1.0\" encoding=\"UTF-8\" standalone=\"yes\"?>
<w:document xmlns:w=\"http://schemas.openxmlformats.org/wordprocessingml/2006/main\">
  <w:body>
    <w:p><w:r><w:t>{text}</w:t></w:r></w:p>
  </w:body>
</w:document>
"""
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", """<?xml version=\"1.0\" encoding=\"UTF-8\" standalone=\"yes\"?>
<Types xmlns=\"http://schemas.openxmlformats.org/package/2006/content-types\">
  <Default Extension=\"rels\" ContentType=\"application/vnd.openxmlformats-package.relationships+xml\"/>
  <Default Extension=\"xml\" ContentType=\"application/xml\"/>
  <Override PartName=\"/word/document.xml\" ContentType=\"application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml\"/>
</Types>
""")
        zf.writestr("_rels/.rels", """<?xml version=\"1.0\" encoding=\"UTF-8\" standalone=\"yes\"?>
<Relationships xmlns=\"http://schemas.openxmlformats.org/package/2006/relationships\">
  <Relationship Id=\"rId1\" Type=\"http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument\" Target=\"word/document.xml\"/>
</Relationships>
""")
        zf.writestr("word/document.xml", content)


class PrepareStateFromFolderTests(unittest.TestCase):
    def test_loads_dotenv_from_project_root_when_present(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            project_root = Path(tmp_dir)
            env_path = project_root / ".env"
            env_path.write_text("NVIDIA_API_KEY=test-key\n", encoding="utf-8")

            module_name = "src.workflow"
            if module_name in importlib.sys.modules:
                del importlib.sys.modules[module_name]

            importlib.invalidate_caches()
            os.environ.pop("NVIDIA_API_KEY", None)
            os.chdir(project_root)
            try:
                workflow_module = importlib.import_module(module_name)
            finally:
                os.chdir(Path(__file__).resolve().parent.parent)

            self.assertEqual(os.getenv("NVIDIA_API_KEY"), "test-key")
            self.assertTrue(hasattr(workflow_module, "prepare_state_from_folder"))

    def test_final_reviewer_creates_and_formats_report(self):
        gap_analysis = GapAnalysis(
            missing_skills=["AWS"],
            experience_gaps=["No cloud experience"],
            formatting_issues=["Add a summary section"],
            alignment_score=72.0,
            alignment_breakdown={"skills": 70.0, "experience": 60.0},
            suggestions=[
                Suggestion(
                    id="s1",
                    type="skill",
                    gap="Missing AWS experience",
                    recommendation="Add an AWS deployment example to your experience section.",
                    impact="This directly addresses a key job requirement.",
                    best_practice_reference="Technical Skills Highlighting",
                    priority="high",
                )
            ],
        )
        state = ResumeValidatorState(gap_analysis=gap_analysis, loop_count=1, max_loops=3)

        result = final_reviewer_node(state)

        self.assertTrue(result["is_specific_enough"])
        self.assertIsNotNone(result["final_report"])
        self.assertIn("RESUME VALIDATOR - FINAL REPORT", format_final_report_for_display(result["final_report"]))

    def test_reads_resume_and_jd_from_folder(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            input_dir = Path(tmp_dir)

            resume_path = input_dir / "resume.pdf"
            resume_path.write_bytes(b"%PDF-1.4\n")

            jd_path = input_dir / "job_description.txt"
            jd_path.write_text("Senior Python Engineer\nFastAPI\nAWS", encoding="utf-8")

            state = prepare_state_from_folder(str(input_dir), ResumeValidatorState())

            self.assertEqual(state.resume_pdf_path, str(resume_path))
            self.assertEqual(state.job_description, "Senior Python Engineer\nFastAPI\nAWS")

    def test_preserves_existing_values(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            input_dir = Path(tmp_dir)

            resume_path = input_dir / "resume.pdf"
            resume_path.write_bytes(b"%PDF-1.4\n")

            jd_path = input_dir / "job_description.txt"
            jd_path.write_text("Existing JD", encoding="utf-8")

            state = ResumeValidatorState(
                resume_pdf_path="/already/set.pdf",
                job_description="Already set",
            )
            state = prepare_state_from_folder(str(input_dir), state)

            self.assertEqual(state.resume_pdf_path, "/already/set.pdf")
            self.assertEqual(state.job_description, "Already set")

    def test_reads_docx_job_description_from_folder(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            input_dir = Path(tmp_dir)

            resume_path = input_dir / "resume.pdf"
            resume_path.write_bytes(b"%PDF-1.4\n")

            jd_path = input_dir / "JobDescription.docx"
            write_docx(jd_path, "Senior Python Engineer\nFastAPI\nAWS")

            state = prepare_state_from_folder(str(input_dir), ResumeValidatorState())

            self.assertEqual(state.resume_pdf_path, str(resume_path))
            self.assertIn("Senior Python Engineer", state.job_description)
            self.assertIn("FastAPI", state.job_description)
            self.assertIn("AWS", state.job_description)


if __name__ == "__main__":
    unittest.main()
