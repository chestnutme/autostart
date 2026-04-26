# Windows Auto-Start Manager

A Python tool for managing Windows auto-start programs. Supports querying, adding, and disabling startup items, with startup group management and process start time retrieval.

## Features

- **Query startup items** - Scan registry (HKCU/HKLM) and startup folders
- **Add/Disable** - Manage individual auto-start programs
- **Startup Groups** - Create ordered program groups, generate sequential `.bat` scripts
- **Start Time Tracking** - View when each startup program launched
- **File Browser** - Browse and select executables from the Web UI
- **Dual Interface** - CLI + Web UI

## Requirements

```
pip install -r autostart_manager/requirements.txt
```

Dependencies: `pywin32`, `flask`, `psutil`

## Quick Start

### CLI

```bash
cd autostart_manager

# List all auto-start items
python cli.py list

# List with process start times
python cli.py list --times

# Add a startup item
python cli.py add --name "MyApp" --path "C:\path\to\app.exe"

# Disable a startup item
python cli.py disable --name "MyApp"
```

### Web UI

```bash
cd autostart_manager
python web.py
```

Open http://localhost:5000 in your browser.

## Startup Groups

Group multiple programs and control their launch order:

1. Create a group in the Web UI
2. Add programs to the group
3. Drag to reorder
4. Enable the group - it generates a `.bat` script and registers it as auto-start

The generated script uses `start /wait` to launch programs sequentially:

```bat
@echo off
title Startup Group: MyGroup
start "" /wait "C:\Program Files\App1\app1.exe"
start "" /wait "C:\Program Files\App2\app2.exe"
```

## Data Sources

| Source | Scope | Notes |
|--------|-------|-------|
| Registry `HKCU\...\Run` | Current user | No admin required |
| Registry `HKLM\...\Run` | All users | Admin required |
| Startup Folder (User) | Current user | `%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup` |
| Startup Folder (All) | All users | `%ProgramData%\Microsoft\Windows\Start Menu\Programs\Startup` |

## Project Structure

```
autostart_manager/
  manager.py              # Core logic: registry, folders, groups, process times
  cli.py                  # CLI entry point
  web.py                  # Flask Web UI + REST API
  requirements.txt        # Python dependencies
  templates/
    index.html            # Web UI (single page)
```

## API Endpoints

| Method | Path | Description |
|--------|------|-------------|
| GET | `/api/startups` | List startup items (`?times=1` for process times) |
| POST | `/api/startups/add` | Add startup item |
| POST | `/api/startups/disable` | Disable startup item |
| GET | `/api/browse?path=` | File browser |
| GET | `/api/groups` | List all groups |
| POST | `/api/groups/create` | Create group |
| POST | `/api/groups/delete` | Delete group |
| POST | `/api/groups/add-program` | Add program to group |
| POST | `/api/groups/remove-program` | Remove program from group |
| POST | `/api/groups/reorder` | Reorder group programs |
| POST | `/api/groups/enable` | Enable group (register as auto-start) |
| POST | `/api/groups/disable` | Disable group |
| GET | `/api/groups/preview?name=` | Preview generated .bat content |

## License

MIT
