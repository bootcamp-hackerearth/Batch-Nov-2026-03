"""Keep encounter status consistent with unresolved workflow items."""


def refresh_encounter_status(encounter) -> None:
    """Update status without marking work complete while anything is unresolved."""
    if encounter.status in ("final", "grouped"):
        return

    if any(
        query.status in ("open", "answered", "escalated") for query in encounter.queries
    ):
        encounter.status = "queried"
        return

    if any(suggestion.status == "queried" for suggestion in encounter.suggestions):
        encounter.status = "queried"
        return

    if any(suggestion.status == "pending" for suggestion in encounter.suggestions):
        encounter.status = "suggested"
        return

    has_resolved_work = bool(encounter.suggestions or encounter.queries)
    if has_resolved_work:
        encounter.status = "coded"
