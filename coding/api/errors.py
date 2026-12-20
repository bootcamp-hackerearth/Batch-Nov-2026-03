from flask import jsonify


class APIError(Exception):
    def __init__(self, message: str, status_code: int = 400):
        self.message, self.status_code = message, status_code


def register_error_handlers(app):
    @app.errorhandler(APIError)
    def api_error(error):
        return jsonify({"error": error.message}), error.status_code

    for status, message in (
        (400, "Bad request"),
        (404, "Not found"),
        (409, "Conflict"),
        (422, "Rule violation"),
        (500, "Internal server error"),
    ):
        app.register_error_handler(
            status,
            lambda error, status=status, message=message: (
                jsonify({"error": str(error) or message}),
                status,
            ),
        )
