import json
import sys

import store


def main(verb: str, *ids: str) -> None:
    if verb == "list":
        json.dump(store.listing(), sys.stdout)
        return
    for mid in map(int, ids):
        if verb == "get":
            json.dump(store.get(mid), sys.stdout)
        elif verb == "read":
            store.mark_read(mid)
        elif verb == "rm":
            store.delete(mid)
        else:
            sys.exit(f"unknown verb {verb}")


main(*sys.argv[1:])
