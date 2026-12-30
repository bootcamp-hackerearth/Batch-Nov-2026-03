"""Create one deliberately overdue training query, without changing other records."""
from datetime import datetime, timedelta, timezone
from uuid import uuid4
from app import create_app
from coding.models import Encounter, Query
from extensions import db
from config import QUERY_DUE_HOURS


def seed_demo():
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    due = now - timedelta(minutes=15)
    encounter = Encounter(patient_ref="TRAIN-" + uuid4().hex[:8],
                          setting="outpatient", dos=now.date(), status="queried")
    db.session.add(encounter)
    db.session.flush()
    question = Query(enc_id=encounter.enc_id, question="Can the organism be specified?",
                     options=["Unspecified", "Other", "Clinically undetermined"],
                     created_at=due - timedelta(hours=QUERY_DUE_HOURS), due_at=due,
                     status="open")
    db.session.add(question)
    db.session.commit()
    print("Synthetic record", encounter.patient_ref, question.query_id)
    print("Due", due.isoformat() + "Z", "| Watcher will escalate on next scan.")


if __name__ == "__main__":
    with create_app().app_context():
        if db.engine.url.database != "coding_sprint3":
            raise SystemExit("Use the isolated coding_sprint3 training database.")
        seed_demo()
