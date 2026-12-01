from app.telephony.base import TelephonyAdapter
from app.telephony.exotel import ExotelAdapter
from app.telephony.plivo_india import PlivoIndiaAdapter
from app.telephony.vobiz import VobizAdapter

_ADAPTERS = {
    "exotel": ExotelAdapter,
    "plivo": PlivoIndiaAdapter,
    "vobiz": VobizAdapter,
}


def get_telephony_adapter(provider: str) -> TelephonyAdapter:
    cls = _ADAPTERS.get((provider or "exotel").strip().lower())
    if not cls:
        raise ValueError(f"Unsupported telephony provider: '{provider}'.")
    return cls()
