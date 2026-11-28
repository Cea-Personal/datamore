"""Definitive no-fill failures; timeout/connection/error codes deliberately excluded."""

DEFINITE_REJECTION_CODES = frozenset(
    {
        10004,
        10006,
        10013,
        10014,
        10015,
        10016,
        10017,
        10018,
        10019,
        10020,
        10021,
        10022,
        10030,
        10035,
        10042,
        10043,
        10044,
    }
)
