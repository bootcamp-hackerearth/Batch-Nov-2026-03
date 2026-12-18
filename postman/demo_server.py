import argparse
from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory

from coding import create_app
from coding.extensions import db
from coding.models.encounter import EncounterModel
from coding.models.audit import AuditRecordModel
from coding.models.suggestion import QueryModel, utc_now


def seed_audit():

    for i in range(10):

        enc_id = f"DEMO-AUDIT-{i:03}"

        db.session.add(EncounterModel(
            enc_id=enc_id,
            patient_ref=f"DEMO-PATIENT-{i:03}",
            setting="inpatient",
            admit_date=date(2025, 8, 10),
            discharge_date=date(2025, 8, 15),
            finalised_at=datetime(2025, 8, 15, 12),
            finalised_by="CODER-001",
            payer="TEST",
            status="final"
        ))

        db.session.flush()

        db.session.add(AuditRecordModel(
            enc_id=enc_id,
            initial_drg_code="399",
            final_drg_code="322",
            initial_weight=Decimal("1.1238"),
            final_weight=Decimal("1.8092"),
            weight_delta=Decimal("0.6854"),
            status="eligible",
            evaluated_at=datetime(2025, 8, 15, 13),
            selected_for_audit=False
        ))

    db.session.commit()

    print("SUCCESS: 10 synthetic audit encounters created")


def seed_escalation():

    now = utc_now()

    encounter = EncounterModel(
        enc_id="DEMO-ESC-001",
        patient_ref="DEMO-PATIENT-001",
        setting="inpatient",
        admit_date=date(2025, 5, 12),
        discharge_date=date(2025, 5, 15),
        payer="TEST",
        status="queried"
    )

    db.session.add(encounter)
    db.session.flush()

    db.session.add(QueryModel(
        query_id="DEMO-QUERY-001",
        enc_id=encounter.enc_id,
        question="Please clarify the diagnosis.",
        options=["Yes", "No"],
        status="open",
        created_at=now - timedelta(hours=49),
        due_at=now - timedelta(hours=1)
    ))

    db.session.commit()

    print("SUCCESS: Overdue clinical query created")


def main():

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "scenario",
        choices=["audit", "escalation"]
    )

    parser.add_argument("--check", action="store_true")

    args = parser.parse_args()

    port = 5001 if args.scenario == "audit" else 5002

    with TemporaryDirectory() as temp_dir:

        db_path = Path(temp_dir) / "demo.db"

        app = create_app({
            "SQLALCHEMY_DATABASE_URI":
                f"sqlite:///{db_path.as_posix()}"
        })

        try:

            with app.app_context():

                db.create_all()

                if args.scenario == "audit":
                    seed_audit()
                else:
                    seed_escalation()

            if args.check:
                print("PASS: Demonstration database initialised")
                return

            app.run(
                host="127.0.0.1",
                port=port,
                use_reloader=False
            )

        finally:

            with app.app_context():
                db.session.remove()
                db.engine.dispose()

            print("SUCCESS: Database connections closed")


if __name__ == "__main__":
    main()
