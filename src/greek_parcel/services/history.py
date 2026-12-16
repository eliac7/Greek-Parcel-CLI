from greek_parcel.core.storage import HistoryStore


def get_store() -> HistoryStore:
    return HistoryStore()


def load_history():
    return get_store().load()


def is_in_history(tracking_number: str) -> bool:
    return get_store().is_in_history(tracking_number)


def add_to_history(tracking_number: str, courier: str, alias=None) -> bool:
    return get_store().add(tracking_number, courier, alias)


def remove_from_history(tracking_number: str) -> bool:
    return get_store().remove(tracking_number)


def update_alias(tracking_number: str, alias: str) -> bool:
    return get_store().update_alias(tracking_number, alias)
