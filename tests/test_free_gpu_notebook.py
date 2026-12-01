import ast
import json
from pathlib import Path


def test_free_gpu_notebook_is_valid_and_python_cells_parse():
    notebook_path = Path(__file__).resolve().parents[1] / "notebooks" / "kaggle_cogvideox2b_pink_salt_test.ipynb"
    notebook = json.loads(notebook_path.read_text(encoding="utf-8"))
    assert notebook["nbformat"] == 4
    assert len(notebook["cells"]) >= 8

    code_cells = [cell for cell in notebook["cells"] if cell["cell_type"] == "code"]
    assert code_cells
    for index, cell in enumerate(code_cells):
        source = "".join(cell["source"])
        # IPython shell magics are not Python syntax; all remaining code must parse.
        python_source = "\n".join(
            line for line in source.splitlines()
            if not line.lstrip().startswith("%")
        )
        ast.parse(python_source, filename=f"notebook-cell-{index}")

    combined = "\n".join("".join(cell["source"]) for cell in code_cells)
    assert "MODEL_REVISION" in combined
    assert "output_sha256" in combined
    assert "peak_allocated_vram_gib" in combined
    assert "commercial_rights_reviewed': False" in combined
    assert "output_training_allowed': False" in combined


def test_free_gpu_notebook_has_explicit_no_paid_compute_policy():
    notebook_path = Path(__file__).resolve().parents[1] / "notebooks" / "kaggle_cogvideox2b_pink_salt_test.ipynb"
    notebook = json.loads(notebook_path.read_text(encoding="utf-8"))
    text = "\n".join("".join(cell.get("source", [])) for cell in notebook["cells"])
    assert "Do not select paid hardware" in text
    assert "only when you press Run" in text
    assert "does not combine two 16GB cards" in text
