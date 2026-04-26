"""Windows auto-start manager: query, disable, and add startup items."""

import json
import os
import subprocess
import winreg

GROUPS_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "startup_groups.json")
BATCH_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "groups")


def _get_process_start_times():
    """Get start times and paths of all running processes via PowerShell."""
    ps_script = (
        "Get-Process | Where-Object { $_.Path } | "
        "Select-Object ProcessName, Id, StartTime, Path | "
        "ForEach-Object { "
        "$st = if ($_.StartTime) { $_.StartTime.ToString('o') } else { '' }; "
        "Write-Output ($_.ProcessName + '|' + $_.Id.ToString() + '|' + $st + '|' + $_.Path) "
        "}"
    )
    try:
        result = subprocess.run(
            ["powershell", "-NoProfile", "-Command", ps_script],
            capture_output=True, text=True, timeout=10,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
    except Exception:
        return {}

    path_map = {}
    for line in result.stdout.strip().splitlines():
        parts = line.split("|", 3)
        if len(parts) < 4:
            continue
        proc_name, pid, start_time, path = parts
        key = path.lower().replace("/", "\\")
        if key not in path_map or (start_time and start_time < path_map[key].get("start_time", "")):
            path_map[key] = {
                "process_name": proc_name,
                "pid": int(pid),
                "start_time": start_time,
                "path": path,
            }
    return path_map


def _match_startup_to_process(item_path, proc_map):
    """Try to match a startup item's command to a running process."""
    # Extract the executable path from the command string
    cmd = item_path.strip().strip('"')
    # Take the first token if there are arguments
    if " " in cmd and not os.path.exists(cmd):
        candidate = cmd.split('"')
        if len(candidate) >= 3:
            cmd = candidate[1]
        else:
            cmd = cmd.split()[0]
    cmd = cmd.replace("/", "\\").lower()
    # Direct match
    if cmd in proc_map:
        return proc_map[cmd]
    # Partial match: check if the key ends with the command or vice versa
    for key, info in proc_map.items():
        if key.endswith(cmd) or cmd.endswith(key):
            return info
    # Match by filename only
    cmd_fname = os.path.basename(cmd)
    for key, info in proc_map.items():
        if os.path.basename(key) == cmd_fname:
            return info
    return None

REG_PATHS = {
    "HKCU": (winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run"),
    "HKLM": (winreg.HKEY_LOCAL_MACHINE, r"Software\Microsoft\Windows\CurrentVersion\Run"),
}

STARTUP_FOLDERS = {
    "UserStartup": os.path.join(os.environ["APPDATA"], r"Microsoft\Windows\Start Menu\Programs\Startup"),
    "AllUsersStartup": os.path.join(os.environ.get("PROGRAMDATA", r"C:\ProgramData"), r"Microsoft\Windows\Start Menu\Programs\Startup"),
}


def _list_registry(hive_name, hive, path):
    items = []
    try:
        key = winreg.OpenKey(hive, path)
    except OSError:
        return items
    i = 0
    while True:
        try:
            name, value, _ = winreg.EnumValue(key, i)
            items.append({"name": name, "command": value, "source": f"Registry ({hive_name})", "type": "registry", "hive": hive_name})
            i += 1
        except OSError:
            break
    winreg.CloseKey(key)
    return items


def _list_startup_folder(folder_name, folder_path):
    items = []
    if not os.path.isdir(folder_path):
        return items
    for f in os.listdir(folder_path):
        full = os.path.join(folder_path, f)
        if os.path.isfile(full):
            items.append({"name": f, "command": full, "source": f"StartupFolder ({folder_name})", "type": "folder", "folder": folder_name})
    return items


def list_startup_items(include_times=False):
    items = []
    for hive_name, (hive, path) in REG_PATHS.items():
        items.extend(_list_registry(hive_name, hive, path))
    for folder_name, folder_path in STARTUP_FOLDERS.items():
        items.extend(_list_startup_folder(folder_name, folder_path))
    if include_times:
        proc_map = _get_process_start_times()
        for item in items:
            match = _match_startup_to_process(item["command"], proc_map)
            if match:
                item["start_time"] = match["start_time"]
                item["pid"] = match["pid"]
                item["running"] = True
            else:
                item["start_time"] = None
                item["pid"] = None
                item["running"] = False
    return items


def disable_startup(name, item_type, **kwargs):
    if item_type == "registry":
        hive_name = kwargs.get("hive", "HKCU")
        hive, path = REG_PATHS[hive_name]
        key = winreg.OpenKey(hive, path, 0, winreg.KEY_SET_VALUE)
        winreg.DeleteValue(key, name)
        winreg.CloseKey(key)
        return True, f"Removed '{name}' from registry ({hive_name})"
    elif item_type == "folder":
        folder_name = kwargs.get("folder", "UserStartup")
        folder_path = STARTUP_FOLDERS[folder_name]
        full = os.path.join(folder_path, name)
        if os.path.exists(full):
            os.remove(full)
            return True, f"Deleted '{full}'"
        return False, f"File not found: {full}"
    return False, f"Unknown type: {item_type}"


def add_startup(name, command, source="HKCU"):
    if source in REG_PATHS:
        hive, path = REG_PATHS[source]
        key = winreg.OpenKey(hive, path, 0, winreg.KEY_SET_VALUE)
        winreg.SetValueEx(key, name, 0, winreg.REG_SZ, command)
        winreg.CloseKey(key)
        return True, f"Added '{name}' to registry ({source})"
    elif source in STARTUP_FOLDERS:
        folder_path = STARTUP_FOLDERS[source]
        shortcut_path = os.path.join(folder_path, f"{name}.lnk")
        try:
            import win32com.client
            shell = win32com.client.Dispatch("WScript.Shell")
            shortcut = shell.CreateShortCut(shortcut_path)
            shortcut.Targetpath = command
            shortcut.WorkingDirectory = os.path.dirname(command)
            shortcut.save()
            return True, f"Created shortcut '{shortcut_path}'"
        except ImportError:
            return False, "pywin32 required for startup folder shortcuts"
    return False, f"Unknown source: {source}"


# ── Startup Group Management ──

def _load_groups():
    if not os.path.exists(GROUPS_FILE):
        return []
    with open(GROUPS_FILE, "r", encoding="utf-8") as f:
        return json.load(f)


def _save_groups(groups):
    with open(GROUPS_FILE, "w", encoding="utf-8") as f:
        json.dump(groups, f, ensure_ascii=False, indent=2)


def _generate_bat(group):
    """Generate a .bat script that launches programs sequentially."""
    os.makedirs(BATCH_DIR, exist_ok=True)
    bat_path = os.path.join(BATCH_DIR, f"{group['name']}.bat")
    lines = ["@echo off", f"title Startup Group: {group['name']}", ""]
    for prog in group["programs"]:
        path = prog["path"]
        lines.append(f'start "" /wait "{path}"')
    lines.append("")
    with open(bat_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    return bat_path


def list_groups():
    return _load_groups()


def get_group(name):
    for g in _load_groups():
        if g["name"] == name:
            return g
    return None


def create_group(name, programs=None):
    groups = _load_groups()
    if any(g["name"] == name for g in groups):
        return False, f"Group '{name}' already exists"
    group = {"name": name, "programs": programs or [], "enabled": False}
    groups.append(group)
    _save_groups(groups)
    return True, f"Group '{name}' created"


def update_group(name, **kwargs):
    groups = _load_groups()
    for g in groups:
        if g["name"] == name:
            if "new_name" in kwargs:
                # rename bat file if exists
                old_bat = os.path.join(BATCH_DIR, f"{name}.bat")
                new_bat = os.path.join(BATCH_DIR, f"{kwargs['new_name']}.bat")
                if os.path.exists(old_bat):
                    os.rename(old_bat, new_bat)
                g["name"] = kwargs["new_name"]
            if "programs" in kwargs:
                g["programs"] = kwargs["programs"]
            _save_groups(groups)
            return True, f"Group updated"
    return False, f"Group '{name}' not found"


def delete_group(name):
    groups = _load_groups()
    groups = [g for g in groups if g["name"] != name]
    _save_groups(groups)
    bat_path = os.path.join(BATCH_DIR, f"{name}.bat")
    if os.path.exists(bat_path):
        os.remove(bat_path)
    # also remove from registry if registered
    try:
        hive, path = REG_PATHS["HKCU"]
        key = winreg.OpenKey(hive, path, 0, winreg.KEY_SET_VALUE)
        winreg.DeleteValue(key, f"StartupGroup_{name}")
        winreg.CloseKey(key)
    except OSError:
        pass
    return True, f"Group '{name}' deleted"


def add_program_to_group(group_name, prog_name, prog_path):
    groups = _load_groups()
    for g in groups:
        if g["name"] == group_name:
            g["programs"].append({"name": prog_name, "path": prog_path})
            _save_groups(groups)
            return True, f"Added '{prog_name}' to group"
    return False, f"Group '{group_name}' not found"


def remove_program_from_group(group_name, index):
    groups = _load_groups()
    for g in groups:
        if g["name"] == group_name:
            if 0 <= index < len(g["programs"]):
                removed = g["programs"].pop(index)
                _save_groups(groups)
                return True, f"Removed '{removed['name']}' from group"
            return False, f"Invalid index: {index}"
    return False, f"Group '{group_name}' not found"


def reorder_group(group_name, programs):
    groups = _load_groups()
    for g in groups:
        if g["name"] == group_name:
            g["programs"] = programs
            _save_groups(groups)
            return True, "Order updated"
    return False, f"Group '{group_name}' not found"


def enable_group(group_name):
    """Generate .bat and register it as auto-start."""
    groups = _load_groups()
    for g in groups:
        if g["name"] == group_name:
            if not g["programs"]:
                return False, "Group has no programs"
            bat_path = _generate_bat(g)
            hive, reg_path = REG_PATHS["HKCU"]
            key = winreg.OpenKey(hive, reg_path, 0, winreg.KEY_SET_VALUE)
            reg_name = f"StartupGroup_{group_name}"
            winreg.SetValueEx(key, reg_name, 0, winreg.REG_SZ, bat_path)
            winreg.CloseKey(key)
            g["enabled"] = True
            _save_groups(groups)
            return True, f"Group '{group_name}' enabled (registered: {bat_path})"
    return False, f"Group '{group_name}' not found"


def disable_group(group_name):
    """Remove group from auto-start registry."""
    groups = _load_groups()
    for g in groups:
        if g["name"] == group_name:
            try:
                hive, reg_path = REG_PATHS["HKCU"]
                key = winreg.OpenKey(hive, reg_path, 0, winreg.KEY_SET_VALUE)
                winreg.DeleteValue(key, f"StartupGroup_{group_name}")
                winreg.CloseKey(key)
            except OSError:
                pass
            g["enabled"] = False
            _save_groups(groups)
            return True, f"Group '{group_name}' disabled"
    return False, f"Group '{group_name}' not found"


def preview_bat(group_name):
    """Return the .bat content without writing it."""
    g = get_group(group_name)
    if not g:
        return None
    lines = ["@echo off", f"title Startup Group: {g['name']}", ""]
    for prog in g["programs"]:
        lines.append(f'start "" /wait "{prog["path"]}"')
    lines.append("")
    return "\n".join(lines)
