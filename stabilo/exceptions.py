class CircuitOpenError(Exception): 
    """Raised when circuit breaker is OPEN."""
    pass 


class MaxRetriesExceeded(Exception):
    """Raised when retries are exhausted."""
    pass


class RateLimitExceeded(Exception):
    """Raised when rate limit are exceeded."""
    pass
