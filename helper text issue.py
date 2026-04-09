def _as_list(v):
    if v is None:
        return []
    if isitance(v, list):
        return[str(x).strip() for x in v if str(x).strip()]
    s = str(v).strip()
    return [s] if s else []