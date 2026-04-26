"""Flask Web UI for Windows auto-start manager."""

import os
from flask import Flask, render_template, jsonify, request
from manager import (
    list_startup_items, disable_startup, add_startup,
    list_groups, get_group, create_group, update_group, delete_group,
    add_program_to_group, remove_program_from_group, reorder_group,
    enable_group, disable_group, preview_bat,
)

app = Flask(__name__)

EXE_EXTENSIONS = {".exe", ".bat", ".cmd", ".ps1", ".vbs", ".msi", ".com"}


@app.route("/api/browse")
def api_browse():
    path = request.args.get("path", "")
    if not path:
        drives = []
        for letter in "CDEFGHIJKLMNOPQRSTUVWXYZAB":
            drive = f"{letter}:\\"
            if os.path.exists(drive):
                drives.append({"name": drive, "path": drive, "is_dir": True})
        return jsonify({"current": "", "items": drives})

    path = os.path.normpath(path)
    if not os.path.isdir(path):
        return jsonify({"error": f"Not a directory: {path}"}), 400

    items = []
    try:
        for entry in sorted(os.listdir(path)):
            full = os.path.join(path, entry)
            is_dir = os.path.isdir(full)
            ext = os.path.splitext(entry)[1].lower() if not is_dir else ""
            items.append({
                "name": entry,
                "path": full,
                "is_dir": is_dir,
                "is_exe": ext in EXE_EXTENSIONS,
                "ext": ext,
            })
    except PermissionError:
        return jsonify({"error": "Permission denied"}), 403

    items.sort(key=lambda x: (not x["is_dir"], not x["is_exe"], x["name"].lower()))
    parent = os.path.dirname(path) if path != os.path.dirname(path) else ""
    return jsonify({"current": path, "parent": parent, "items": items})


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/startups")
def api_list():
    include_times = request.args.get("times") == "1"
    return jsonify(list_startup_items(include_times=include_times))


@app.route("/api/startups/disable", methods=["POST"])
def api_disable():
    data = request.json
    name = data.get("name")
    item_type = data.get("type")
    if not name or not item_type:
        return jsonify({"ok": False, "message": "Missing name or type"}), 400
    ok, msg = disable_startup(name, item_type,
                               hive=data.get("hive"),
                               folder=data.get("folder"))
    return jsonify({"ok": ok, "message": msg})


@app.route("/api/startups/add", methods=["POST"])
def api_add():
    data = request.json
    name = data.get("name")
    path = data.get("path")
    source = data.get("source", "HKCU")
    if not name or not path:
        return jsonify({"ok": False, "message": "Missing name or path"}), 400
    ok, msg = add_startup(name, path, source=source)
    return jsonify({"ok": ok, "message": msg})


# ── Group APIs ──

@app.route("/api/groups")
def api_groups():
    return jsonify(list_groups())


@app.route("/api/groups/create", methods=["POST"])
def api_group_create():
    data = request.json
    name = data.get("name", "").strip()
    if not name:
        return jsonify({"ok": False, "message": "Group name is required"}), 400
    ok, msg = create_group(name)
    return jsonify({"ok": ok, "message": msg})


@app.route("/api/groups/delete", methods=["POST"])
def api_group_delete():
    data = request.json
    ok, msg = delete_group(data.get("name", ""))
    return jsonify({"ok": ok, "message": msg})


@app.route("/api/groups/rename", methods=["POST"])
def api_group_rename():
    data = request.json
    ok, msg = update_group(data.get("name", ""), new_name=data.get("new_name", ""))
    return jsonify({"ok": ok, "message": msg})


@app.route("/api/groups/add-program", methods=["POST"])
def api_group_add_program():
    data = request.json
    ok, msg = add_program_to_group(data["group"], data["name"], data["path"])
    return jsonify({"ok": ok, "message": msg})


@app.route("/api/groups/remove-program", methods=["POST"])
def api_group_remove_program():
    data = request.json
    ok, msg = remove_program_from_group(data["group"], data["index"])
    return jsonify({"ok": ok, "message": msg})


@app.route("/api/groups/reorder", methods=["POST"])
def api_group_reorder():
    data = request.json
    ok, msg = reorder_group(data["group"], data["programs"])
    return jsonify({"ok": ok, "message": msg})


@app.route("/api/groups/enable", methods=["POST"])
def api_group_enable():
    data = request.json
    ok, msg = enable_group(data.get("name", ""))
    return jsonify({"ok": ok, "message": msg})


@app.route("/api/groups/disable", methods=["POST"])
def api_group_disable():
    data = request.json
    ok, msg = disable_group(data.get("name", ""))
    return jsonify({"ok": ok, "message": msg})


@app.route("/api/groups/preview")
def api_group_preview():
    name = request.args.get("name", "")
    content = preview_bat(name)
    if content is None:
        return jsonify({"error": "Group not found"}), 404
    return jsonify({"content": content})


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True, use_reloader=True)
