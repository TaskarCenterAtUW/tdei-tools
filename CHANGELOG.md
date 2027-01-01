<!-- @format -->

# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/), and this project adheres to [Semantic Versioning](https://semver.org/) and [Conventional Commits](https://www.conventionalcommits.org/).

## Utilities: 2026-12-30

### Added

- Added a utility to extract boundary GeoJSON from TDEI metadata files and one-dataset connector responses, rejecting cut-off responses and warning about reversed coordinates

## Utilities: 2026-12-22

### Added

- Added `requirements.txt` for the Python utilities, with install instructions in the README

### Fixed

- Fixed `update-exif.ps1` showing a parameter error instead of its intended error messages
- Fixed `workspaces-export.ps1` exiting with code 0 on invalid input and request failures
- Fixed the changelog aggregator leaving HTTP error responses unclosed
- Fixed mismatched version numbers in the SLI Guardian, EXIF update, Workspaces export, and Workspaces JOSM scripts

## Utilities: 2026-11-25

### Added

- Added OS-CONNECT Viewer-style Ultra query

## Utilities: 2026-11-05

### Added

- Added JOSM ↔ Rapid preset converter utility

## Utilities: 2026-10-19

### Fixed

- Fixed the Azure DevOps work item link userscript copying smart-linked work items from descriptions or comments instead of the currently open item

## Utilities: 2026-10-13

### Fixed

- Fixed the Azure DevOps work item link userscript using a stale URL ID instead of the currently visible work item

## Utilities: 2026-09-18

### Fixed

- Fixed workspaces-josm utility

## Utilities: 2026-09-11

### Fixed

- Fixed changelog aggregator utility
    - Moved utility to `utilities/aggregate_changelogs.py`
    - Updated workflow to use the new utility path

## Utilities: 2026-09-10

### Added

- Added changelog aggregator utility
    - Added utilities\github\changelog-aggregator\aggregate_changelogs.py
    - Added .github\workflows\changelog-aggregator.yml
    - Backfilled outputs for September 2026
