"""CLI interface for Windows auto-start manager."""

import argparse
import sys
from manager import list_startup_items, disable_startup, add_startup


def cmd_list(args):
    items = list_startup_items(include_times=args.times)
    if not items:
        print("No auto-start items found.")
        return
    if args.times:
        fmt = "{:<4} {:<25} {:<44} {:<22} {:<10} {}"
        print(fmt.format("#", "Name", "Command", "Start Time", "PID", "Source"))
        print("-" * 150)
        for i, item in enumerate(items, 1):
            name = item["name"][:23]
            cmd = item["command"][:42]
            st = item.get("start_time", "")
            if st:
                # Parse ISO format and display local time
                from datetime import datetime
                try:
                    dt = datetime.fromisoformat(st)
                    st = dt.strftime("%Y-%m-%d %H:%M:%S")
                except ValueError:
                    pass
            pid = str(item.get("pid", "")) if item.get("pid") else "-"
            status = "Running" if item.get("running") else ""
            print(fmt.format(i, name, cmd, st or "-", pid, f"{item['source']} {status}"))
    else:
        fmt = "{:<4} {:<30} {:<50} {}"
        print(fmt.format("#", "Name", "Command", "Source"))
        print("-" * 130)
        for i, item in enumerate(items, 1):
            name = item["name"][:28]
            cmd = item["command"][:48]
            print(fmt.format(i, name, cmd, item["source"]))
    print(f"\nTotal: {len(items)} items")


def cmd_disable(args):
    items = list_startup_items()
    targets = [it for it in items if it["name"] == args.name]
    if not targets:
        print(f"Error: '{args.name}' not found in startup items.")
        sys.exit(1)
    for target in targets:
        ok, msg = disable_startup(target["name"], target["type"],
                                   hive=target.get("hive"),
                                   folder=target.get("folder"))
        print(f"[{'OK' if ok else 'FAIL'}] {msg}")


def cmd_add(args):
    ok, msg = add_startup(args.name, args.path, source=args.source)
    print(f"[{'OK' if ok else 'FAIL'}] {msg}")


def main():
    parser = argparse.ArgumentParser(description="Windows Auto-Start Manager")
    sub = parser.add_subparsers(dest="command", required=True)

    p_list = sub.add_parser("list", help="List all auto-start items")
    p_list.add_argument("--times", action="store_true", help="Show process start times")

    p_disable = sub.add_parser("disable", help="Disable an auto-start item")
    p_disable.add_argument("--name", required=True, help="Name of the item to disable")

    p_add = sub.add_parser("add", help="Add an auto-start item")
    p_add.add_argument("--name", required=True, help="Display name for the item")
    p_add.add_argument("--path", required=True, help="Full path to the program executable")
    p_add.add_argument("--source", default="HKCU", choices=["HKCU", "HKLM", "UserStartup", "AllUsersStartup"],
                        help="Where to register (default: HKCU)")

    args = parser.parse_args()
    {"list": cmd_list, "disable": cmd_disable, "add": cmd_add}[args.command](args)


if __name__ == "__main__":
    main()
