# Medical Coding (HC-CP-03)

A Python project for processing and managing medical coding tasks.

## Prerequisites

- Python 3.8 or later
- `pip`
- Git

## Setup

Clone the repository:

```bash
git clone https://github.com/bootcamp-hackerearth/Batch-Nov-2026-03.git
cd Batch-Nov-2026-03
```

Create and activate a virtual environment:

```bash
python3 -m venv venv
source venv/bin/activate
```

On Windows:

```bash
python -m venv venv
venv\Scripts\activate
```

Install the required dependencies:

```bash
pip install -r requirements.txt
```

## Running the Project

Start the application with:

```bash
python main.py
```

## Command-Line Arguments

Use the built-in help option to view the arguments supported by `main.py`:

```bash
python main.py --help
```

The script accepts the following arguments:

| Argument | Description |
|---|---|
| `-h`, `--help` | Display command-line help and exit. |
| `--data-dir DATA_DIR` | Path to reference data directory (default: data) |
| `--encounter ENCOUNTER` | Optional encounter UUID or patient_ref (e.g., Patient/PAT-2025-1001) |
| `--interactive` | Prompt interactively to answer clinician queries |
| `--audit-pct AUDIT_PCT` | Upcoding audit sample percentage (default 10) |
| `--seed SEED` | Random seed for reproducible audit sampling (default: 42)

## Key Design Decisions

- **Suggestion method:** Rules are used for this sprint. Future sprints may adopt a hybrid rules and text-model approach.
- **Confidence threshold:** The auto-suggestion versus manual-review threshold is `0.80`.
- **Licensed codes:** CPT is omitted because its licensed code set is not provided.
## Sprint 2 Documentation

- [R03 - Clinical Query Escalation](docs/query_escalation.md)
