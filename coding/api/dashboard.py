"""Read models for the local, synthetic-data dashboard."""
from flask import Blueprint, jsonify
from coding.models import Encounter, Query, Suggestion, DRGResult, CodeSet, Code, Note
from extensions import db

dashboard_bp = Blueprint("dashboard", __name__, url_prefix="/api/v1")


def iso(value):
    return value.isoformat() + "Z" if value else None


@dashboard_bp.get("/dashboard/counts")
def counts():
    """Count rows without loading the reference tables into Python."""
    return jsonify(code_sets=CodeSet.query.count(), codes=Code.query.count(),
                   encounters=Encounter.query.count(), notes=Note.query.count())


@dashboard_bp.get("/encounters")
def list_encounters():
    rows = Encounter.query.order_by(Encounter.patient_ref, Encounter.enc_id).all()
    releases = CodeSet.query.all()
    items = []
    for row in rows:
        date = row.dos or row.discharge_date
        items.append(dict(enc_id=row.enc_id, patient_ref=row.patient_ref,
                          setting=row.setting, status=row.status,
                          service_date=date.isoformat() if date else None))
    return jsonify(encounters=items, releases=[
        dict(id=r.code_set_id, start=r.effective_from.isoformat(),
             end=r.effective_to.isoformat() if r.effective_to else None,
             system=r.system, version=r.version) for r in releases
    ])


@dashboard_bp.get("/queries")
def list_queries():
    rows = Query.query.order_by(Query.due_at, Query.query_id).all()
    return jsonify([dict(query_id=q.query_id, enc_id=q.enc_id, status=q.status,
                         created_at=iso(q.created_at), due_at=iso(q.due_at),
                         escalated_at=iso(q.escalated_at)) for q in rows])


@dashboard_bp.get("/encounters/<enc_id>/review")
def review(enc_id):
    if db.session.get(Encounter, enc_id) is None:
        return jsonify(error="Encounter not found"), 404
    drg = db.session.get(DRGResult, enc_id)
    return jsonify(
        drg=dict(code=drg.drg_code, version=drg.drg_version) if drg else None,
        suggestions=[dict(sugg_id=s.sugg_id, code=s.code, type=s.type,
                          confidence=float(s.confidence), status=s.status,
                          evidence=s.evidence_text, sentence=s.evidence_sentence_no,
                          release=s.code_set_id)
                     for s in Suggestion.query.filter_by(enc_id=enc_id)],
        queries=[dict(query_id=q.query_id, question=q.question,
                      options=q.options, status=q.status, response=q.response)
                 for q in Query.query.filter_by(enc_id=enc_id)])
