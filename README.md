<!-- @format -->

# TDEI Tools

Repository for tools and resources related to the Transportation Data Exchange Initiative (TDEI).

## [Images](images)

Images of pedestrian infrastructure and related features, intended to be used in AVIV ScoutRoute long form quest definitions. Uncropped original non-annotated images are included, and all of the images in the `/images/` directory and all of its subdirectories are CC0-licensed and free to use by anyone for any purpose unless otherwise noted.

Note that the intent of this resource is to facilitate the functioning of the AVIV ScoutRoute app. If you have images that you think would be useful to add - please upload them to [Wikimedia Commons](https://commons.wikimedia.org/wiki/Main_Page)!

## [Utilities](utilities)

Utilities related to the TDEI.

The Python utilities require Python 3.10+. To install the packages used by the List Members script and the Python tests, run the following from the repository root (the other Python utilities use only the standard library):

```text
python -m pip install -r requirements.txt
```

- **[JOSM ↔ Rapid Preset Converter](utilities/preset-converter/README.md)** — Converts common JOSM XML tagging presets and Rapid (id-tagging-schema) JSON presets in either direction. See the utility README for examples, supported features, and limitations.

- **[GTFS-to-TDEI Converter Script](utilities/gtfs_to_tdei_converter.py)** — Converts a GTFS `stops.txt` file to OpenSidewalks schema v0.3 GeoJSON and packages it as a dated ZIP ready for upload to the TDEI. The ZIP contains one file named `YYYY-MM-DD_GTFS_OSW.points.geojson`.

Run the converter from the repository root, with the path to the GTFS ZIP as the required positional parameter, and optionally with the `--output-dir` (or `-o`) parameter:

```text
python utilities/gtfs_to_tdei_converter.py "C:/data/google_transit.zip" --o "C:/data/output"
```

- **[Boundary GeoJSON Extractor](utilities/extract_boundary_geojson.py)** — Extracts the boundaries in a TDEI metadata JSON file to GeoJSON, whatever its `schema_version`. Each boundary that is present and valid is written to its own file, named from the metadata filename:

| Metadata field                        | Output file                               |
| ------------------------------------- | ----------------------------------------- |
| `dataset_detail.dataset_area`         | `<metadata>_dataset_area.geojson`         |
| `dataset_detail.custom_metadata.area` | `<metadata>_custom_metadata_area.geojson` |

The input can be a metadata file, or a whole TDEI connector response holding exactly one dataset, with the metadata at `data.matches[0].dataset.metadata`.

Run the extractor from the repository root, with the path to the metadata JSON file as the required positional parameter, and optionally with the `--output-dir` (or `-o`) and `--overwrite` parameters. Files are written to the current directory by default, and existing files are only replaced with `--overwrite`:

```text
python utilities/extract_boundary_geojson.py "C:/data/metadata.json" --output-dir "C:/data/output"
```

Each boundary must be a FeatureCollection of Polygon or MultiPolygon features. Features, properties, geometries, and coordinates are kept unchanged. Collection-level members other than `type` and `features`, such as `name` and `crs`, are left out, and coordinates are not reprojected.

A boundary with a latitude below -60 or above 90 gets a warning that latitude and longitude look reversed. The file is still written unchanged and the exit code stays 0. The check misses swaps that leave every latitude within that range, as can happen with data from Europe or Asia, and it also warns about real data south of -60.

A connector response cut off at 256 KB is rejected and nothing is written. Request one dataset by ID, or use the dataset's metadata file if that response is cut off too.

A missing or null boundary is skipped, and so is a `custom_metadata.area` that is plain text, such as a city name. The two boundaries are handled independently, so if one is invalid or its output file already exists, the other is still written. The script reports each problem and exits with code 1 if any boundary could not be written, or if the file has no boundary at all, so an exit code of 1 does not always mean that nothing was written.

To run the tests, use `python -m pytest utilities/tests` from the repository root.

- **[Changelog Aggregator](utilities/aggregate_changelogs.py)** — Collects release sections for a requested date from root-level `CHANGELOG.md` files on the default branch of public, non-archived, non-disabled repositories in the TaskarCenterAtUW, OpenSidewalks, and AccessMap organizations. It creates a dated file such as `utilities/CHANGELOG-2026-09-09.md`. If no date is supplied, it defaults to yesterday in UTC. For example: `python utilities/aggregate_changelogs.py --date 2026-09-08`.

The GitHub Actions workflow runs at 13:00 UTC (06:00 PDT / 05:00 PST) and accepts an optional `report_date` input for manual runs. A `GITHUB_TOKEN` is optional for local use but recommended because it provides a higher GitHub API rate limit. Additional options include `--output` and `--organizations`; run the script with `--help` for details. Generated reports are stored in [`changelog-archive`](https://github.com/TaskarCenterAtUW/tdei-tools/tree/changelog-archive).

For local runs, set `$env:GITHUB_TOKEN = gh auth token` after `gh auth login` to reduce the chance of GitHub API rate limiting. Authentication is optional.

- **[List Members Script](utilities/list-members.py)** — Exports a CSV of member names and email addresses for a TDEI project group. Requires Point of Contact (poc) role authorization.

- **[Set Line Endings Script](utilities/set-line-endings.ps1)** — Converts line endings in files to LF (Unix) or CRLF (Windows), with optional recursive directory processing.

- **[SLI Guardian](utilities/sli-guardian.ps1)** — Applies overlay images to street-level imagery (e.g., from GoPro Max cameras), processing in parallel batches while preserving EXIF metadata.

- **[TDEI Tools Images Exif Data Update Script](utilities/update-exif.ps1)** — Removes all existing EXIF metadata from PNG files and adds standardized CC0 Public Domain Dedication copyright tags.

- **[Workspaces Export Script](utilities/workspaces-export.ps1)** — Exports a complete dataset from a TDEI Workspaces environment to an `.osm` file using the Workspaces API.

- **[Workspaces JOSM Settings Script](utilities/workspaces-josm.ps1)** — Retrieves JOSM configuration settings for editing a TDEI Workspace by authenticating via the Workspaces API.
