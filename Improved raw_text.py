edcation = _as_list(r.get("education"))
work = _as_list(r.get("work_expienrece"))
skills = _as_list(r.get("skills"))
projects = _as_list(r.get("projects"))
coursework = _as_list(r.get("coursework"))

raw_text = " ".join(education + work + skills + projects + coursework).strip()