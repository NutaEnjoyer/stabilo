from enum import Enum

class BreakerStatus(str, Enum):
    CLOSED = "CLOSED"
    OPEN = "OPEN"
    HALF_OPEN = "HALF_OPEN"


class WindowType(str, Enum):
    COUNT = "COUNT"
    TIME = "TIME"