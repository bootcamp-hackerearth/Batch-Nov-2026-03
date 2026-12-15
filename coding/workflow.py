from extensions import db
from coding.models import Encounter, Suggestion, Query


def update_encounter_status(enc_id):
    encounter = db.session.get(Encounter, enc_id)

    if encounter.status in ["final", "grouped"]:
        return encounter.status

    db.session.flush()

    queries = Query.query.filter_by(enc_id=enc_id).all()
    suggestions = Suggestion.query.filter_by(enc_id=enc_id).all()

    if any(q.status != "closed" for q in queries):
        encounter.status = "queried"

    elif any(
        s.status in ["pending", "queried"]
        for s in suggestions
    ):
        encounter.status = "suggested"

    elif suggestions and any(
        s.status == "accepted" for s in suggestions
    ):
        encounter.status = "coded"

    elif suggestions or queries:
        encounter.status = "suggested"

    return encounter.status