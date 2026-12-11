from pathlib import Path

from src.data_catalog.catalog import classify, exclusion_reason, parse_case


def test_parse_complete_case() -> None:
    path = Path(
        "outputs/polycrystal_models/rho_-0.5/rho_-0.5_seed3/coords/edge_dropped/"
        "cube_sd7_seed3/coords_cube_sd7_seed3_state04.csv"
    )
    case = parse_case(path)
    assert case.rho == -0.5
    assert case.seed == 3
    assert case.texture == "cube"
    assert case.sd == 7
    assert case.state == 4
    assert case.complete


def test_classification_prefers_edge_dropped_height() -> None:
    result = classify(
        Path("outputs/polycrystal_models/rho_1/rho_1_seed1/coords/edge_dropped/cube_sd2_seed1_state01.csv")
    )
    assert result.role == "surface_height"
    assert result.representation == "edge_dropped"
    assert result.priority == 10


def test_classification_orientation_metrics() -> None:
    result = classify(
        Path(
            "outputs/polycrystal_models/rho_0/rho_0_seed2/angles/grain_orientation_metrics/"
            "cube_sd2_seed2/grain_orientation_metrics_cube_sd2_seed2_state13.csv"
        )
    )
    assert result.role == "orientation_metrics"


def test_classification_id_set_shear() -> None:
    result = classify(
        Path(
            "outputs/polycrystal_models/rho_1/rho_1_seed4/shear_strains/id_set/"
            "id_set_shear_strain_goss_sd9_seed4/shear_strain_goss_sd9_seed4_state03.csv"
        )
    )
    assert result.role == "accumulated_shear_strain"
    assert result.priority == 10


def test_excludes_visualization_and_documents() -> None:
    assert exclusion_reason(Path("outputs/case/figure.png")) == "visualization_png"
    assert exclusion_reason(Path("docs/report.pdf")) == "document"
    assert exclusion_reason(Path("docs/index.html")) == "document"


def test_excludes_source_executables_and_bundled_mtex() -> None:
    assert exclusion_reason(Path("tools/process.py")) == "source_code"
    assert exclusion_reason(Path("external/solver.exe")) == "executable"
    assert (
        exclusion_reason(Path("src/mtex-5.11.1/data/example.csv"))
        == "bundled_matlab_mtex"
    )


def test_keeps_research_data() -> None:
    assert exclusion_reason(Path("outputs/polycrystal_models/rho_1/case/values.csv")) is None
    assert exclusion_reason(Path("models/polycrystal_models/rho_1/model.k")) is None
    assert exclusion_reason(Path("database/spatial_model/seed1/elements.csv")) is None


def test_standard_sd_catalog_filter_keeps_sources(tmp_path):
    from src.dashboard.catalog import scan_outputs
    from src.config.case_selection import CATALOG_SD_LEVELS
    paths=[]
    for sd in range(1,11):
        path=tmp_path/f'rho_0/rho_0_seed1/coords/rawdata/cube_sd{sd}_seed1/coords_cube_sd{sd}_seed1_state02.csv'
        path.parent.mkdir(parents=True,exist_ok=True)
        path.write_text('node_id,x,y,z\n1,0,0,0\n')
        paths.append(path)
        reason=exclusion_reason(path.relative_to(tmp_path))
        assert reason==('nonstandard_sd' if sd not in CATALOG_SD_LEVELS else None)
    assert {r.sd for r in scan_outputs(tmp_path)}==set(CATALOG_SD_LEVELS)
    assert all(p.exists() for p in paths)
