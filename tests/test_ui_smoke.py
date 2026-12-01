from pathlib import Path

ROOT = Path(__file__).parent.parent
HTML = (ROOT / "app" / "static" / "index.html").read_text()
TS = (ROOT / "src" / "ui" / "main.ts").read_text()


def test_static_ui_has_required_elements():
    for needle in ['id="fsd"', 'id="swagger_url"', 'id="figma_url"', 'id="git_path"', 'id="generate"', "Duplicate to drafts", 'id="roles"', 'id="figma_file"', 'id="figma_quota"', 'name="figma_mode"']:
        assert needle in HTML
    assert "Peringatan mutu" in TS and "Kuota Figma MCP habis" in TS


def test_ui_no_raw_innerhtml():
    assert "innerHTML" not in HTML + TS


def test_ui_has_modes_and_no_bug_list():
    for needle in ['name="mode" value="read"', 'name="mode" value="review"', 'name="mode" value="check"',
                   'name="mode" value="generate"', 'id="source_job"', 'id="run_check"']:
        assert needle in HTML
    assert "Bug List" not in HTML + TS
    assert (ROOT / "app" / "static" / "main.js").read_text() .count("updateModes") >= 3  # main.js sudah dibangun dari main.ts
