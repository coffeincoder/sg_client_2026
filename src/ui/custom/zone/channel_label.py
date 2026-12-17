from src.data.ZoneModel import Orange


def channel_label(zone: Orange, number: int) -> str:
    """В старых настройках имя канала может совпадать с его номером."""
    name = (getattr(zone, f"subzone{number}_name") or "").strip()
    if not name or name == str(number):
        return f"Канал {number}"
    return name
