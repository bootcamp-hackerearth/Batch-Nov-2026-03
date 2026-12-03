from coding.routing.confidence import route_suggestion, check_confidence


def process_batch(suggestions, related_codes):
    for suggestion in suggestions:
        suggestion = suggestion.copy()

        code = suggestion["code"]
        related_code = related_codes.get(code)

        if check_confidence(suggestion["confidence"]) == "queried":
            if related_code is None:
                raise ValueError("Alternative code is required")

        status, query = route_suggestion(
            suggestion["enc_id"],
            suggestion["confidence"],
            code,
            related_code
        )

        suggestion["status"] = status

        yield suggestion, query