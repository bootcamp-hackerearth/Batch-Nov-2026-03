from coding.settings import QUERY_DUE_HOURS
from coding.routing.exceptions import (
    InvalidQueryOptionsError,
    InvalidResponseError,
    QueryStatusError,
)
from datetime import datetime, timedelta
from uuid import uuid4


class Query:
    def __init__(self, enc_id, question, options):
        if len(options) < 2:
            raise InvalidQueryOptionsError("At least two options are required")

        self.query_id = str(uuid4())
        self.enc_id = enc_id
        self.question = question
        self.options = options + ["other", "clinically undetermined"]
        self.response = None
        self.status = "open"
        self.created_at = datetime.now()
        self.due_at = self.created_at + timedelta(hours=QUERY_DUE_HOURS)

    def answer(self, response):
        if self.status != "open":
            raise QueryStatusError("Query is not open")

        if response not in self.options:
            raise InvalidResponseError("Invalid response")

        self.response = response
        self.status = "answered"

    def escalate(self):
        if self.status == "open" and datetime.now() >= self.due_at:
            self.status = "escalated"
            print(f"Physician advisor notified: Query {self.query_id}")
            return True

        return False

    def close(self):
        if self.status not in ["answered", "escalated"]:
            raise QueryStatusError("Query cannot be closed")

        self.status = "closed"
