class RoutingError(ValueError):
    def __init__(self, message):
        super().__init__(message)


class InvalidConfidenceError(RoutingError):
    pass
class InvalidQueryOptionsError(RoutingError):
    pass
class InvalidResponseError(RoutingError):
    pass
class QueryStatusError(RoutingError):
    pass