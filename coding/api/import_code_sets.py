"""CLI entrypoint to import ICD-10 and MS-DRG reference files into MySQL."""

from __future__ import annotations

import argparse

from coding.api import create_app
from coding.api.services.code_set_importer import import_code_sets, import_drg_sets

app = create_app()


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Import ICD-10-CM, ICD-10-PCS, and MS-DRG reference files into MySQL."
    )
    parser.add_argument(
        "--drg-only",
        action="store_true",
        help="Import only MS-DRG Table 5 text files from data/ms-drg/.",
    )
    parser.add_argument(
        "--icd-only",
        action="store_true",
        help="Import only ICD-10-CM and ICD-10-PCS order files.",
    )
    args = parser.parse_args()

    with app.app_context():
        if args.drg_only:
            import_drg_sets()
        elif args.icd_only:
            import_code_sets(include_drg=False)
        else:
            import_code_sets(include_drg=True)


if __name__ == "__main__":
    main()
