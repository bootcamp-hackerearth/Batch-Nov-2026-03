from coding.routing.decorators import timing
from coding.settings import CONFIDENCE_THRESHOLD
from coding.routing.exceptions import InvalidConfidenceError
from coding.routing.queries import Query


def check_confidence(confidence):
    if not 0 <= confidence <= 1:
        raise InvalidConfidenceError("Confidence must be between 0 and 1")

    if confidence >= CONFIDENCE_THRESHOLD:
        return "pending"

    return "queried"

@timing
def route_suggestion(enc_id, confidence, code, related_code):
    status = check_confidence(confidence)

    if status == "queried":
        query = Query(
            enc_id,
            "Please confirm the diagnosis",
            [code, related_code]
        )
        return status, query

    return status, None
