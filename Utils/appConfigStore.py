"""按行读写 app_config.ini 的单个键，保留文件里已有的注释、顺序与其他配置。

configparser 回写会把整份文件里的注释全部丢掉，而 app_config.ini 里有大量说明性注释，
所以这里只改目标 section 的目标 key（不存在就追加），其余行原样保留。
"""

import os


def _norm(text: str) -> str:
    return str(text).strip().lower()


def read_ini_value(path: str, section: str, key: str, fallback=None):
    """读取 [section] 下 key 的字符串值；文件缺失/格式不对时返回 fallback。"""
    section_n = _norm(section)
    key_n = _norm(key)
    try:
        if not os.path.exists(path):
            return fallback
        with open(path, "r", encoding="utf-8", errors="replace") as file:
            current = None
            for raw in file:
                line = raw.strip()
                if not line or line.startswith(("#", ";")):
                    continue
                if line.startswith("[") and line.endswith("]"):
                    current = _norm(line[1:-1])
                    continue
                if current == section_n and "=" in line:
                    name, value = line.split("=", 1)
                    if _norm(name) == key_n:
                        return value.strip()
    except Exception:
        pass
    return fallback


def write_ini_value(path: str, section: str, key: str, value: str) -> bool:
    """只修改 [section] 下 key 的值（没有就追加），其余行（含注释）原样保留。"""
    section_n = _norm(section)
    key_n = _norm(key)
    lines = []
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8", errors="replace") as file:
                lines = file.read().splitlines()
        except Exception:
            lines = []

    out = []
    current = None
    found_section = False
    updated = False
    for line in lines:
        stripped = line.strip()
        if stripped.startswith("[") and stripped.endswith("]"):
            current = _norm(stripped[1:-1])
            if current == section_n:
                found_section = True
            out.append(line)
            continue
        if current == section_n and "=" in stripped and not stripped.startswith(("#", ";")):
            name = stripped.split("=", 1)[0]
            if _norm(name) == key_n:
                out.append(f"{key} = {value}")
                updated = True
                continue
        out.append(line)

    if found_section and not updated:
        start = next(idx for idx, line in enumerate(out)
                     if line.strip().startswith("[") and _norm(line.strip()[1:-1]) == section_n)
        end = next((idx for idx in range(start + 1, len(out)) if out[idx].strip().startswith("[")), len(out))
        insert_at = end
        while insert_at > start + 1 and out[insert_at - 1].strip() == "":
            insert_at -= 1
        out.insert(insert_at, f"{key} = {value}")
    elif not found_section:
        if out and out[-1].strip() != "":
            out.append("")
        out.append(f"[{section}]")
        out.append(f"{key} = {value}")

    try:
        folder = os.path.dirname(os.path.abspath(path))
        if folder:
            os.makedirs(folder, exist_ok=True)
        temp_path = path + ".tmp"
        with open(temp_path, "w", encoding="utf-8") as file:
            file.write("\n".join(out) + "\n")
        os.replace(temp_path, path)
        return True
    except Exception:
        return False
