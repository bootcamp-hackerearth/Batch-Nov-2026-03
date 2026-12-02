from coding.routing.queries import Query


def check_confidence(confidence):
    if not 0 <= confidence <= 1:
        raise ValueError("Confidence must be between 0 and 1")

    if confidence >= 0.80:
        return "pending"

    return "queried"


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