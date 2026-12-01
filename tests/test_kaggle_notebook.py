import json
from pathlib import Path


NOTEBOOK = Path(__file__).resolve().parents[1] / "notebooks" / "kaggle_cogvideox2b_pink_salt_test.ipynb"


def test_kaggle_video_notebook_is_valid_and_manual_only():
    notebook = json.loads(NOTEBOOK.read_text(encoding="utf-8"))
    assert notebook["nbformat"] == 4
    assert len(notebook["cells"]) >= 8
    text = "\n".join(
        "".join(cell.get("source", []))
        for cell in notebook["cells"]
    ).lower()
    assert "only when you press run" in text
    assert "do not select paid hardware" in text
    assert "commercial_rights_reviewed': false" in text
    assert "output_training_allowed': false" in text
    assert "output_sha256" in text
    assert "model_revision" in text
    assert "torch.cuda.set_device(0)" in text
    assert "api_key" not in text
    assert "kaggle.json" not in text


def test_kaggle_notebook_python_cells_compile():
    notebook = json.loads(NOTEBOOK.read_text(encoding="utf-8"))
    for index, cell in enumerate(notebook["cells"]):
        if cell["cell_type"] != "code":
            continue
        source = "".join(cell.get("source", []))
        if source.lstrip().startswith("%"):
            continue
        compile(source, f"kaggle_notebook_cell_{index}", "exec")
