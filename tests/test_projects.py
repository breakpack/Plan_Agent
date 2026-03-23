"""프로젝트 저장소 테스트."""

from app.projects.store import ProjectStore, slugify_project_name


def test_slugify_project_name():
    assert slugify_project_name("SaaS Expansion Q3") == "saas-expansion-q3"


def test_project_store_register_run(tmp_path):
    store = ProjectStore(str(tmp_path))
    output_dir = store.get_output_dir("Alpha Project")
    assert output_dir.endswith("alpha-project/outputs")

    record = store.register_run(
        project_name="Alpha Project",
        topic="시장 분석",
        markdown_path="/tmp/result.md",
        json_path="/tmp/result.json",
        summary="요약",
    )
    assert record.name == "Alpha Project"
    assert len(record.runs) == 1

    listed = store.list_projects()
    assert listed[0].runs[0].topic == "시장 분석"
