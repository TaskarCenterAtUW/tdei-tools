#!/usr/bin/env python3
"""Extract boundary GeoJSON from a TDEI metadata JSON file.

The metadata may hold two independent boundary FeatureCollections. Each one that
is present and valid is written to its own file, named from the input file stem:

    dataset_detail.dataset_area          -> <stem>_dataset_area.geojson
    dataset_detail.custom_metadata.area  -> <stem>_custom_metadata_area.geojson

The input may also be a whole TDEI connector response for one dataset, with the
metadata at ``data.matches[0].dataset.metadata``.

Boundaries are found by field shape, so ``schema_version`` is not checked.
Features, properties, geometries, and coordinates are kept unchanged. Only the
collection-level ``type`` and ``features`` members are written, and coordinates
are not reprojected.

A boundary whose latitude and longitude look reversed, meaning a latitude below
-60 or above 90, is written unchanged with a warning. This is a heuristic: it
misses swaps that leave every latitude within that range, and it also warns about
real data south of -60. A connector response that was cut off is rejected.

Only the standard library is required.

Usage examples:

    python utilities/extract_boundary_geojson.py "C:/data/metadata.json"
    python utilities/extract_boundary_geojson.py \
        "C:/data/metadata.json" -o "C:/data/output" --overwrite

Valid parameters:

    metadata_json         Required positional path to a TDEI metadata JSON file
                          or a one-dataset connector response.
    -o, --output-dir      Optional destination directory. Defaults to the
                          current directory. Created when it does not exist.
    --overwrite           Optional. Replace output files that already exist.

A missing or null boundary is skipped, and so is a ``custom_metadata.area`` that
is plain text, such as a city name. The two boundaries are handled independently:
if one fails, the other is still written, the failure is reported, and the exit
code is 1. The exit code is also 1 when the file has no boundary. Warnings do not
change the exit code.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path
from typing import Any


# Custom metadata is free-form, so its area can be a place name instead.
CUSTOM_AREA_FIELD = ("dataset_detail", "custom_metadata", "area")
# Path to each boundary in the metadata, and the output filename suffix for it.
BOUNDARY_FIELDS: tuple[tuple[tuple[str, ...], str], ...] = (
    (("dataset_detail", "dataset_area"), "_dataset_area.geojson"),
    (CUSTOM_AREA_FIELD, "_custom_metadata_area.geojson"),
)
MIN_RING_POSITIONS = 4
# Latitudes outside this range suggest a swap: US longitudes are about -67 or
# lower or beyond 90, and there are no streets south of -60.
MIN_PLAUSIBLE_LATITUDE = -60
MAX_LATITUDE = 90


class ExtractionError(Exception):
    """An expected input, validation, or output error."""


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(
        description="Extract boundary GeoJSON from a TDEI metadata JSON file.",
        epilog=(
            "Examples:\n"
            "  python utilities/extract_boundary_geojson.py "
            '"C:/data/metadata.json"\n'
            "  python utilities/extract_boundary_geojson.py "
            '"C:/data/metadata.json" --output-dir "C:/data/output"\n\n'
            "Exit codes:\n"
            "  0  Every boundary in the file was written, "
            "with or without warnings.\n"
            "  1  No boundary was found, or at least one could not be written.\n"
            "  2  The command-line arguments were invalid."
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "metadata_json",
        type=Path,
        help="TDEI metadata JSON file, or a one-dataset connector response",
    )
    parser.add_argument(
        "-o",
        "--output-dir",
        type=Path,
        default=Path.cwd(),
        help="Directory for the GeoJSON files (default: current directory)",
    )
    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="Replace output files that already exist",
    )
    return parser.parse_args(argv)


def is_truncated_response(text: str) -> bool:
    """Return whether the text ends with the connector's truncation marker."""
    lines = text.rstrip().rsplit("\n", 1)
    if len(lines) < 2:
        return False
    try:
        marker = json.loads(lines[1])
    except (ValueError, RecursionError):
        return False
    return isinstance(marker, dict) and marker.get("truncated") is True


def read_metadata(metadata_json: Path) -> dict[str, Any]:
    """Read a metadata JSON file and return its top-level object."""
    if not metadata_json.is_file():
        raise ExtractionError(f"Metadata JSON file not found: {metadata_json}")
    try:
        text = metadata_json.read_text(encoding="utf-8-sig")
        metadata = json.loads(text)
    except OSError as exc:
        raise ExtractionError(f"Could not read {metadata_json}: {exc}") from exc
    except UnicodeDecodeError as exc:
        raise ExtractionError(f"{metadata_json} must be UTF-8 encoded") from exc
    except (ValueError, RecursionError) as exc:
        # ``text`` is set: only parsing raises these once decoding succeeded.
        if is_truncated_response(text):
            raise ExtractionError(
                f"The connector response in {metadata_json} was cut off, so its "
                "boundary may be incomplete. Request one dataset by ID, or use "
                "the dataset's metadata file if that response is cut off too."
            ) from exc
        raise ExtractionError(f"Invalid JSON in {metadata_json}: {exc}") from exc
    if not isinstance(metadata, dict):
        raise ExtractionError(f"{metadata_json} must contain a JSON object")
    return metadata


def unwrap_response(
    document: dict[str, Any], metadata_json: Path
) -> dict[str, Any]:
    """Return the metadata held by a plain file or a TDEI connector response.

    A document with a top-level ``dataset_detail``, or without ``data.matches``,
    is treated as a metadata file and returned unchanged.
    """
    if "dataset_detail" in document:
        return document
    data = document.get("data")
    if not isinstance(data, dict) or "matches" not in data:
        return document

    matches = data["matches"]
    if not isinstance(matches, list):
        raise ExtractionError(f"data.matches must be an array in {metadata_json}")
    if len(matches) != 1:
        raise ExtractionError(
            f"Expected exactly one dataset in data.matches, "
            f"found {len(matches)} in {metadata_json}"
        )
    dataset = matches[0].get("dataset") if isinstance(matches[0], dict) else None
    metadata = dataset.get("metadata") if isinstance(dataset, dict) else None
    if not isinstance(metadata, dict):
        raise ExtractionError(
            f"data.matches[0].dataset.metadata must be an object "
            f"in {metadata_json}"
        )
    return metadata


def find_candidate(metadata: dict[str, Any], keys: tuple[str, ...]) -> Any:
    """Return the value at a nested path, or None if there is no boundary.

    A missing or null value is not a boundary, and neither is a plain-text
    custom metadata area.
    """
    value: Any = metadata
    for depth, key in enumerate(keys):
        if value is None:
            return None
        if not isinstance(value, dict):
            raise ExtractionError(f"{'.'.join(keys[:depth])} must be an object")
        value = value.get(key)
    if keys == CUSTOM_AREA_FIELD and isinstance(value, str):
        return None
    return value


def is_finite_number(value: Any) -> bool:
    """Return whether a value is a finite JSON number."""
    if isinstance(value, float):
        return math.isfinite(value)
    return isinstance(value, int) and not isinstance(value, bool)


def validate_ring(ring: Any, location: str) -> None:
    """Check that a value is a closed linear ring of finite coordinates."""
    if not isinstance(ring, list) or len(ring) < MIN_RING_POSITIONS:
        raise ExtractionError(
            f"{location} must be a ring of at least "
            f"{MIN_RING_POSITIONS} positions"
        )
    for index, position in enumerate(ring):
        if (
            not isinstance(position, list)
            or len(position) < 2
            or not all(is_finite_number(number) for number in position)
        ):
            raise ExtractionError(
                f"{location}[{index}] must be a position of two or more "
                "finite numbers"
            )
    if ring[0] != ring[-1]:
        raise ExtractionError(
            f"{location} must be closed (first and last positions must match)"
        )


def validate_polygon(coordinates: Any, location: str) -> None:
    """Check that a value is a non-empty array of linear rings."""
    if not isinstance(coordinates, list) or not coordinates:
        raise ExtractionError(f"{location} must be a non-empty array of rings")
    for index, ring in enumerate(coordinates):
        validate_ring(ring, f"{location}[{index}]")


def validate_geometry(geometry: Any, location: str) -> None:
    """Check that a value is a GeoJSON Polygon or MultiPolygon."""
    geometry_type = geometry.get("type") if isinstance(geometry, dict) else None
    if geometry_type not in ("Polygon", "MultiPolygon"):
        raise ExtractionError(f"{location} must be a Polygon or MultiPolygon")

    coordinates = geometry.get("coordinates")
    location = f"{location}.coordinates"
    if geometry_type == "Polygon":
        validate_polygon(coordinates, location)
        return
    if not isinstance(coordinates, list) or not coordinates:
        raise ExtractionError(
            f"{location} must be a non-empty array of polygons"
        )
    for index, polygon in enumerate(coordinates):
        validate_polygon(polygon, f"{location}[{index}]")


def validate_feature_collection(candidate: Any, location: str) -> None:
    """Check that a value is a FeatureCollection of polygon features."""
    if (
        not isinstance(candidate, dict)
        or candidate.get("type") != "FeatureCollection"
    ):
        raise ExtractionError(f"{location} must be a GeoJSON FeatureCollection")

    features = candidate.get("features")
    if not isinstance(features, list) or not features:
        raise ExtractionError(f"{location}.features must be a non-empty array")
    for index, feature in enumerate(features):
        feature_location = f"{location}.features[{index}]"
        if not isinstance(feature, dict) or feature.get("type") != "Feature":
            raise ExtractionError(f"{feature_location} must be a GeoJSON Feature")
        if "properties" not in feature or not isinstance(
            feature["properties"], (dict, type(None))
        ):
            raise ExtractionError(
                f"{feature_location}.properties must be an object or null"
            )
        validate_geometry(
            feature.get("geometry"), f"{feature_location}.geometry"
        )


def looks_reversed(candidate: dict[str, Any]) -> bool:
    """Return whether a validated boundary has implausible latitudes."""
    for feature in candidate["features"]:
        geometry = feature["geometry"]
        polygons = geometry["coordinates"]
        if geometry["type"] == "Polygon":
            polygons = [polygons]
        for polygon in polygons:
            for ring in polygon:
                for position in ring:
                    latitude = position[1]
                    if not MIN_PLAUSIBLE_LATITUDE <= latitude <= MAX_LATITUDE:
                        return True
    return False


def serialize_boundary(candidate: dict[str, Any], location: str) -> bytes:
    """Encode only the collection-level type and features members."""
    boundary = {"type": "FeatureCollection", "features": candidate["features"]}
    try:
        text = json.dumps(
            boundary, ensure_ascii=False, indent=2, allow_nan=False
        )
        return f"{text}\n".encode("utf-8")
    except ValueError as exc:
        raise ExtractionError(
            f"{location} cannot be written as JSON: {exc}"
        ) from exc


def write_output(content: bytes, output_path: Path, overwrite: bool) -> None:
    """Write one GeoJSON file, replacing an existing one only if allowed."""
    if output_path.exists() and not overwrite:
        raise ExtractionError(
            f"Output file already exists: {output_path} "
            "(use --overwrite to replace it)"
        )
    temporary_path = output_path.with_name(f".{output_path.name}.tmp")
    try:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        try:
            temporary_path.write_bytes(content)
            temporary_path.replace(output_path)
        except OSError:
            temporary_path.unlink(missing_ok=True)
            raise
    except OSError as exc:
        raise ExtractionError(f"Could not create {output_path}: {exc}") from exc


def extract(
    metadata_json: Path, output_dir: Path, overwrite: bool = False
) -> tuple[list[Path], list[str], list[str]]:
    """Write each valid boundary; return created paths, errors, and warnings."""
    metadata = unwrap_response(read_metadata(metadata_json), metadata_json)
    created: list[Path] = []
    errors: list[str] = []
    warnings: list[str] = []
    for keys, suffix in BOUNDARY_FIELDS:
        location = ".".join(keys)
        output_path = output_dir / f"{metadata_json.stem}{suffix}"
        try:
            candidate = find_candidate(metadata, keys)
            if candidate is None:
                continue
            validate_feature_collection(candidate, location)
            content = serialize_boundary(candidate, location)
            write_output(content, output_path, overwrite)
        except ExtractionError as exc:
            # Both paths share dataset_detail, so report a bad one only once.
            if str(exc) not in errors:
                errors.append(str(exc))
        else:
            created.append(output_path)
            if looks_reversed(candidate):
                warnings.append(
                    f"{location}: latitude and longitude look reversed; "
                    "coordinates were written unchanged"
                )

    if not created and not errors:
        locations = " or ".join(".".join(keys) for keys, _ in BOUNDARY_FIELDS)
        errors.append(f"No boundary found at {locations} in {metadata_json}")
    return created, errors, warnings


def main(argv: list[str] | None = None) -> int:
    """Run the command-line extractor."""
    args = parse_args(argv)
    try:
        created, errors, warnings = extract(
            args.metadata_json, args.output_dir, args.overwrite
        )
    except (ExtractionError, OSError) as exc:
        created, errors, warnings = [], [str(exc)], []

    for output_path in created:
        print(f"Success: created {output_path}")
    for warning in warnings:
        print(f"Warning: {warning}", file=sys.stderr)
    for error in errors:
        print(f"Error: {error}", file=sys.stderr)
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
