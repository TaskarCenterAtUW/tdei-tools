from __future__ import annotations

import copy
import importlib.util
import json
import sys
from pathlib import Path
from typing import Any

import pytest

MODULE_PATH = Path(__file__).resolve().parents[1] / "extract_boundary_geojson.py"
SPEC = importlib.util.spec_from_file_location(
    "extract_boundary_geojson", MODULE_PATH)
assert SPEC is not None and SPEC.loader is not None
extractor = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = extractor
SPEC.loader.exec_module(extractor)

DATASET_AREA_NAME = "metadata_dataset_area.geojson"
CUSTOM_AREA_NAME = "metadata_custom_metadata_area.geojson"
MISSING = object()

OUTER_RING = [
    [-122.3351674, 47.6080931],
    [-122.33, 47.6080931],
    [-122.33, 47.61],
    [-122.3351674, 47.6080931],
]
INNER_RING = [
    [-122.333, 47.6085, 12.5],
    [-122.332, 47.6085, 12.5],
    [-122.332, 47.609, 12.5],
    [-122.333, 47.6085, 12.5],
]
POLYGON = {"type": "Polygon", "coordinates": [OUTER_RING, INNER_RING]}
MULTIPOLYGON = {
    "type": "MultiPolygon",
    "coordinates": [[OUTER_RING, INNER_RING], [OUTER_RING]],
}


def make_area(*geometries: Any) -> dict[str, Any]:
    """Build a FeatureCollection with collection-level name and crs members."""
    return {
        "type": "FeatureCollection",
        "name": "boundary",
        "crs": {
            "type": "name",
            "properties": {"name": "urn:ogc:def:crs:EPSG::2926"},
        },
        "features": [
            {
                "type": "Feature",
                "id": index,
                "bbox": [-122.34, 47.6, -122.33, 47.61],
                "properties": {"name": "Área 1", "nested": {"tags": [1, None]}},
                "geometry": copy.deepcopy(geometry),
            }
            for index, geometry in enumerate(geometries)
        ],
    }


def write_metadata(
    directory: Path,
    dataset_area: Any = MISSING,
    custom_area: Any = MISSING,
    name: str = "metadata.json",
) -> Path:
    """Write a metadata file that holds only the supplied boundary fields."""
    detail: dict[str, Any] = {"name": "Example", "schema_version": "v9.9"}
    if dataset_area is not MISSING:
        detail["dataset_area"] = dataset_area
    if custom_area is not MISSING:
        detail["custom_metadata"] = {"area": custom_area}
    path = directory / name
    path.write_text(json.dumps({"dataset_detail": detail}), encoding="utf-8")
    return path


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def output_names(output: Path) -> list[str]:
    return sorted(path.name for path in output.iterdir()) if output.exists() else []


@pytest.mark.parametrize(
    ("dataset_geometry", "custom_geometry"),
    [(POLYGON, MULTIPOLYGON), (MULTIPOLYGON, POLYGON)],
)
def test_both_boundaries_are_written_unchanged(
    tmp_path: Path, dataset_geometry: Any, custom_geometry: Any
) -> None:
    dataset_area = make_area(dataset_geometry, custom_geometry)
    custom_area = make_area(custom_geometry)
    metadata = write_metadata(tmp_path, dataset_area, custom_area)
    output = tmp_path / "new" / "output"

    assert extractor.main([str(metadata), "-o", str(output)]) == 0

    assert output_names(output) == [CUSTOM_AREA_NAME, DATASET_AREA_NAME]
    for name, area in (
        (DATASET_AREA_NAME, dataset_area),
        (CUSTOM_AREA_NAME, custom_area),
    ):
        assert read_json(output / name) == {
            "type": "FeatureCollection",
            "features": area["features"],
        }


@pytest.mark.parametrize("absent", [MISSING, None])
@pytest.mark.parametrize("geometry", [POLYGON, MULTIPOLYGON])
@pytest.mark.parametrize(
    ("field", "expected_name"),
    [("dataset_area", DATASET_AREA_NAME), ("custom_area", CUSTOM_AREA_NAME)],
)
def test_single_boundary_writes_only_its_file(
    tmp_path: Path, field: str, expected_name: str, geometry: Any, absent: Any
) -> None:
    fields = {"dataset_area": absent, "custom_area": absent}
    fields[field] = make_area(geometry)
    metadata = write_metadata(tmp_path, **fields)
    output = tmp_path / "output"

    assert extractor.main([str(metadata), "--output-dir", str(output)]) == 0
    assert output_names(output) == [expected_name]


@pytest.mark.parametrize(
    "content",
    [
        {},
        {"dataset_detail": None},
        {"dataset_detail": {"schema_version": "v0.2"}},
        {"dataset_detail": {"dataset_area": None, "custom_metadata": None}},
        {"dataset_detail": {"custom_metadata": {"other": 1}}},
        {"dataset_detail": {"custom_metadata": {"area": "Medina_City"}}},
        {"dataset_area": make_area(POLYGON)},
    ],
)
def test_no_boundary_is_an_error(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], content: Any
) -> None:
    metadata = tmp_path / "metadata.json"
    metadata.write_text(json.dumps(content), encoding="utf-8")
    output = tmp_path / "output"

    assert extractor.main([str(metadata), "-o", str(output)]) == 1
    assert "No boundary found" in capsys.readouterr().err
    assert output_names(output) == []


@pytest.mark.parametrize("text", ["Medina_City", ""])
def test_text_custom_area_is_skipped(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], text: str
) -> None:
    metadata = write_metadata(tmp_path, make_area(POLYGON), text)
    output = tmp_path / "output"

    assert extractor.main([str(metadata), "-o", str(output)]) == 0
    assert output_names(output) == [DATASET_AREA_NAME]
    assert capsys.readouterr().err == ""


def test_text_dataset_area_is_an_error(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    metadata = write_metadata(tmp_path, "Medina_City", make_area(POLYGON))
    output = tmp_path / "output"

    assert extractor.main([str(metadata), "-o", str(output)]) == 1
    assert output_names(output) == [CUSTOM_AREA_NAME]
    assert "Error: dataset_detail.dataset_area" in capsys.readouterr().err


def polygon_area(ring: Any) -> dict[str, Any]:
    return make_area({"type": "Polygon", "coordinates": [ring]})


def without_properties() -> dict[str, Any]:
    area = make_area(POLYGON)
    del area["features"][0]["properties"]
    return area


MALFORMED_AREAS = {
    "number": 1,
    "array": [],
    "empty object": {},
    "bare geometry": POLYGON,
    "bare feature": make_area(POLYGON)["features"][0],
    "missing features": {"type": "FeatureCollection"},
    "empty features": make_area(),
    "feature is null": {"type": "FeatureCollection", "features": [None]},
    "missing properties": without_properties(),
    "null geometry": make_area(None),
    "point": make_area({"type": "Point", "coordinates": [-122.3, 47.6]}),
    "missing coordinates": make_area({"type": "Polygon"}),
    "empty polygon": make_area({"type": "Polygon", "coordinates": []}),
    "empty multipolygon": make_area({"type": "MultiPolygon", "coordinates": []}),
    "polygon depth in multipolygon": make_area(
        {"type": "MultiPolygon", "coordinates": [OUTER_RING]}
    ),
    "short ring": polygon_area([OUTER_RING[0], OUTER_RING[1], OUTER_RING[0]]),
    "open ring": polygon_area([*OUTER_RING[:3], [-122.4, 47.7]]),
    "text coordinate": polygon_area([["-122.3", 47.6]] * 4),
    "boolean coordinate": polygon_area([[True, 47.6]] * 4),
    "short position": polygon_area([[-122.3]] * 4),
    "infinite coordinate": polygon_area([[float("inf"), 47.6]] * 4),
    "second feature invalid": make_area(POLYGON, None),
}


@pytest.mark.parametrize("malformed", MALFORMED_AREAS.values(), ids=MALFORMED_AREAS)
@pytest.mark.parametrize("malformed_field", ["dataset_area", "custom_area"])
def test_malformed_boundary_does_not_block_the_valid_one(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    malformed_field: str,
    malformed: Any,
) -> None:
    fields = {
        "dataset_area": make_area(POLYGON),
        "custom_area": make_area(MULTIPOLYGON),
        malformed_field: malformed,
    }
    metadata = write_metadata(tmp_path, **fields)
    output = tmp_path / "output"

    assert extractor.main([str(metadata), "-o", str(output)]) == 1

    captured = capsys.readouterr()
    if malformed_field == "dataset_area":
        assert output_names(output) == [CUSTOM_AREA_NAME]
        assert "Error: dataset_detail.dataset_area" in captured.err
    else:
        assert output_names(output) == [DATASET_AREA_NAME]
        assert "Error: dataset_detail.custom_metadata.area" in captured.err
    assert captured.err.count("Error:") == 1
    assert captured.out.count("Success:") == 1


def test_malformed_custom_metadata_does_not_block_dataset_area(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    metadata = tmp_path / "metadata.json"
    detail = {"dataset_area": make_area(POLYGON), "custom_metadata": "text"}
    metadata.write_text(json.dumps({"dataset_detail": detail}), encoding="utf-8")
    output = tmp_path / "output"

    assert extractor.main([str(metadata), "-o", str(output)]) == 1
    assert output_names(output) == [DATASET_AREA_NAME]
    assert "custom_metadata must be an object" in capsys.readouterr().err


def test_boundary_that_cannot_be_encoded_is_reported(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    area = make_area(POLYGON)
    area["features"][0]["properties"] = {"value": float("nan")}
    metadata = write_metadata(tmp_path, area, make_area(POLYGON))
    output = tmp_path / "output"

    assert extractor.main([str(metadata), "-o", str(output)]) == 1
    assert output_names(output) == [CUSTOM_AREA_NAME]
    assert "cannot be written as JSON" in capsys.readouterr().err


def test_output_defaults_to_current_directory_and_uses_input_stem(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = tmp_path / "source"
    working = tmp_path / "working"
    source.mkdir()
    working.mkdir()
    metadata = write_metadata(
        source, make_area(POLYGON), make_area(POLYGON), name="Seattle v1.2.json"
    )
    monkeypatch.chdir(working)

    assert extractor.main([str(metadata)]) == 0
    assert output_names(working) == [
        "Seattle v1.2_custom_metadata_area.geojson",
        "Seattle v1.2_dataset_area.geojson",
    ]
    assert output_names(source) == ["Seattle v1.2.json"]


def test_existing_file_is_kept_without_overwrite(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    metadata = write_metadata(tmp_path, make_area(POLYGON), make_area(POLYGON))
    output = tmp_path / "output"
    output.mkdir()
    existing = output / DATASET_AREA_NAME
    existing.write_text("keep me", encoding="utf-8")

    assert extractor.main([str(metadata), "-o", str(output)]) == 1

    assert existing.read_text(encoding="utf-8") == "keep me"
    assert output_names(output) == [CUSTOM_AREA_NAME, DATASET_AREA_NAME]
    assert "already exists" in capsys.readouterr().err


def test_overwrite_replaces_existing_files(tmp_path: Path) -> None:
    metadata = write_metadata(tmp_path, make_area(POLYGON), make_area(POLYGON))
    output = tmp_path / "output"
    output.mkdir()
    for name in (DATASET_AREA_NAME, CUSTOM_AREA_NAME):
        (output / name).write_text("replace me", encoding="utf-8")

    assert extractor.main([str(metadata), "-o", str(output), "--overwrite"]) == 0

    assert output_names(output) == [CUSTOM_AREA_NAME, DATASET_AREA_NAME]
    for name in (DATASET_AREA_NAME, CUSTOM_AREA_NAME):
        assert read_json(output / name)["type"] == "FeatureCollection"


def test_overwrite_keeps_existing_file_when_boundary_is_invalid(
    tmp_path: Path,
) -> None:
    metadata = write_metadata(tmp_path, {}, make_area(POLYGON))
    output = tmp_path / "output"
    output.mkdir()
    existing = output / DATASET_AREA_NAME
    existing.write_text("keep me", encoding="utf-8")

    assert extractor.main([str(metadata), "-o", str(output), "--overwrite"]) == 1
    assert existing.read_text(encoding="utf-8") == "keep me"


def write_response(directory: Path, matches: Any) -> Path:
    """Write a connector response that holds the supplied matches."""
    path = directory / "metadata.json"
    response = {"status": "complete", "data": {"matches": matches}}
    path.write_text(json.dumps(response), encoding="utf-8")
    return path


def make_match() -> dict[str, Any]:
    detail = {
        "dataset_area": make_area(POLYGON),
        "custom_metadata": {"area": make_area(MULTIPOLYGON)},
    }
    return {"dataset": {"metadata": {"dataset_detail": detail}}}


def test_connector_response_is_unwrapped(tmp_path: Path) -> None:
    response = write_response(tmp_path, [make_match()])
    output = tmp_path / "output"

    assert extractor.main([str(response), "-o", str(output)]) == 0

    assert output_names(output) == [CUSTOM_AREA_NAME, DATASET_AREA_NAME]
    assert read_json(output / DATASET_AREA_NAME)["features"] == (
        make_area(POLYGON)["features"]
    )


def test_top_level_dataset_detail_wins_over_matches(tmp_path: Path) -> None:
    metadata = tmp_path / "metadata.json"
    document = {
        "dataset_detail": {"dataset_area": make_area(POLYGON)},
        "data": {"matches": []},
    }
    metadata.write_text(json.dumps(document), encoding="utf-8")
    output = tmp_path / "output"

    assert extractor.main([str(metadata), "-o", str(output)]) == 0
    assert output_names(output) == [DATASET_AREA_NAME]


@pytest.mark.parametrize(
    ("matches", "message"),
    [
        ([], "found 0"),
        ([make_match(), make_match()], "found 2"),
        (None, "data.matches must be an array"),
        ([None], "dataset.metadata must be an object"),
        ([{"dataset": {}}], "dataset.metadata must be an object"),
    ],
)
def test_unusable_connector_response_is_reported_once(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    matches: Any,
    message: str,
) -> None:
    response = write_response(tmp_path, matches)
    output = tmp_path / "output"

    assert extractor.main([str(response), "-o", str(output)]) == 1

    error = capsys.readouterr().err
    assert message in error
    assert error.count("Error:") == 1
    assert output_names(output) == []


def square(first: float, second: float) -> list[list[float]]:
    return [
        [first, second],
        [first + 0.1, second],
        [first + 0.1, second + 0.1],
        [first, second],
    ]


@pytest.mark.parametrize(
    "ring",
    [
        square(39.29, -76.78),  # swapped Baltimore
        square(47.6, -122.33),  # swapped Seattle
        square(13.4, 144.7),  # swapped Guam
    ],
)
@pytest.mark.parametrize("multi", [False, True])
def test_reversed_coordinates_warn_and_are_kept(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    ring: Any,
    multi: bool,
) -> None:
    geometry = (
        {"type": "MultiPolygon", "coordinates": [[OUTER_RING], [ring]]}
        if multi
        else {"type": "Polygon", "coordinates": [ring]}
    )
    area = make_area(geometry)
    metadata = write_metadata(tmp_path, area, make_area(POLYGON))
    output = tmp_path / "output"

    assert extractor.main([str(metadata), "-o", str(output)]) == 0

    error = capsys.readouterr().err
    assert error.count("Warning:") == 1
    assert "dataset_detail.dataset_area: latitude and longitude" in error
    assert read_json(output / DATASET_AREA_NAME)["features"] == area["features"]


@pytest.mark.parametrize(
    "ring",
    [
        square(-122.33, 47.6),  # Seattle
        square(-68.3, -54.8),  # Ushuaia
        square(15.6, 78.2),  # Svalbard
        square(178.0, -18.1),  # Fiji
        square(0.0, -60.0),  # southern limit
        square(0.0, 89.9),  # northern limit
    ],
)
def test_plausible_coordinates_do_not_warn(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], ring: Any
) -> None:
    area = make_area({"type": "Polygon", "coordinates": [ring]})
    metadata = write_metadata(tmp_path, area)

    assert extractor.main([str(metadata), "-o", str(tmp_path / "output")]) == 0
    assert capsys.readouterr().err == ""


@pytest.mark.parametrize(
    ("content", "message"),
    [
        ('{"data": {"matches": [\n{"truncated":true,"hint":"x"}', "was cut off"),
        ('{"data": {}}\n{"truncated": true}\n', "was cut off"),
        ('{"data": {"matches": [', "Invalid JSON"),
        ('{"data": \n{"truncated":false}', "Invalid JSON"),
    ],
)
def test_cut_off_response_is_rejected(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    content: str,
    message: str,
) -> None:
    response = tmp_path / "metadata.json"
    response.write_text(content, encoding="utf-8")
    output = tmp_path / "output"

    assert extractor.main([str(response), "-o", str(output)]) == 1

    error = capsys.readouterr().err
    assert message in error
    assert error.count("Error:") == 1
    assert output_names(output) == []


@pytest.mark.parametrize(
    ("content", "message"),
    [
        (None, "not found"),
        (b"{", "Invalid JSON"),
        (b"[]", "must contain a JSON object"),
        (b"\xff", "must be UTF-8 encoded"),
        (b'{"dataset_detail": []}', "dataset_detail must be an object"),
    ],
)
def test_unusable_input_is_reported_once(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    content: bytes | None,
    message: str,
) -> None:
    metadata = tmp_path / "metadata.json"
    if content is not None:
        metadata.write_bytes(content)
    output = tmp_path / "output"

    assert extractor.main([str(metadata), "-o", str(output)]) == 1

    error = capsys.readouterr().err
    assert message in error
    assert error.count("Error:") == 1
    assert output_names(output) == []
