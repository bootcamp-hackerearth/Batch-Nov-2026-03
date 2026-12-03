import argparse
from typing import List
from finalise.checks import FinalCode, FinalisationError, finalise_encounter


def step1_validate_code_dos(code: str, dos: str) -> bool:
    """TODO: Connect reference/load_code_sets.py"""
    pass


def step2_generate_suggestions(encounter) -> List:
    """TODO : Connect suggest/evidence.py"""
    pass


def step3_route_suggestions(suggestions: List) -> List:
    """TODO : Connect routing/confidence.py & routing/queries.py"""
    pass


def step5_group_and_audit(encounter, final_codes: List[FinalCode]) -> dict:
    """TODO: Connect grouping/drg.py & audit/sample.py"""
    pass


def run_end_to_end_pipeline(encounter, resolve_queries: bool = True) -> dict:
    """
    TODO: Wire all 5 steps in order:
    1. Generate suggestions 
    2. Route confidence & create queries 
    3. Finalise encounter via finalise_encounter() 
    4. Group DRG & run audit check 
    """
    pass


def main():
    """TODO: Parse CLI arguments (e.g., 'python main.py demo') and run demo workflow."""
    pass


if __name__ == "__main__":
    main()