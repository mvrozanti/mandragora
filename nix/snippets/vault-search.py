import argparse
import array
import hashlib
import json
import math
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

VAULT = Path(
    os.environ.get(
        "VAULT_SEARCH_VAULT",
        os.path.expanduser("~/Documents/mandragora-desktop-obsidian-vault"),
    )
)
STATE = Path(
    os.environ.get(
        "VAULT_SEARCH_STATE", os.path.expanduser("~/.local/state/vault-search")
    )
)
OLLAMA = os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434")
MODEL = "nomic-embed-text"
MANIFEST = STATE / "manifest.json"
EMBEDS = STATE / "embeddings.bin"
BATCH = 32


def embed_batch(texts):
    payload = json.dumps(
        {"model": MODEL, "input": texts, "options": {"num_gpu": 0}}
    ).encode()
    req = urllib.request.Request(
        OLLAMA + "/api/embed", data=payload, headers={"Content-Type": "application/json"}
    )
    with urllib.request.urlopen(req, timeout=600) as resp:
        return json.load(resp)["embeddings"]


def normalize(vec):
    magnitude = math.sqrt(sum(v * v for v in vec))
    return [v / magnitude for v in vec] if magnitude else vec


def walk_notes():
    rels = []
    for root, dirs, files in os.walk(VAULT):
        dirs[:] = sorted(d for d in dirs if not d.startswith("."))
        for name in sorted(files):
            if name.endswith(".md"):
                rels.append(Path(root, name).relative_to(VAULT).as_posix())
    return rels


def read_note(rel):
    text = (VAULT / rel).read_text(encoding="utf-8", errors="replace")
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
    return text, digest


def title_of(text, rel):
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("# "):
            return stripped[2:].strip()
    return Path(rel).stem


def snippet_of(text, limit=160):
    lines = text.splitlines()
    if lines and lines[0].strip() == "---":
        try:
            lines = lines[lines.index("---", 1) + 1 :]
        except ValueError:
            lines = lines[1:]
    for line in lines:
        stripped = line.strip()
        if not stripped or stripped.startswith(("#", "-", "*", ">", "|")) or stripped == "---":
            continue
        return " ".join(stripped.split())[:limit]
    return ""


def load_manifest():
    if not MANIFEST.exists():
        return {"entries": [], "dim": 0}
    return json.loads(MANIFEST.read_text())


def load_matrix(dim, count):
    if dim <= 0 or count <= 0 or not EMBEDS.exists():
        return None
    arr = array.array("f")
    arr.frombytes(EMBEDS.read_bytes())
    return [list(arr[i * dim : (i + 1) * dim]) for i in range(count)]


def write_matrix(rows):
    arr = array.array("f")
    for row in rows:
        arr.extend(row)
    tmp = EMBEDS.with_suffix(".bin.tmp")
    tmp.write_bytes(arr.tobytes())
    os.replace(tmp, EMBEDS)


def write_manifest(entries, dim):
    data = {"model": MODEL, "dim": dim, "vault": str(VAULT), "entries": entries}
    tmp = MANIFEST.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(data, indent=2))
    os.replace(tmp, MANIFEST)


def reindex():
    STATE.mkdir(parents=True, exist_ok=True)
    manifest = load_manifest()
    old_entries = manifest.get("entries", [])
    old_dim = manifest.get("dim", 0)
    old_matrix = load_matrix(old_dim, len(old_entries))
    old_by_rel = {e["rel"]: i for i, e in enumerate(old_entries)}

    entries = []
    to_embed = []
    reused = set()
    embedded = set()
    for rel in walk_notes():
        text, digest = read_note(rel)
        old_i = old_by_rel.get(rel)
        reusable = (
            old_matrix is not None
            and old_i is not None
            and old_entries[old_i].get("sha256") == digest
        )
        if reusable:
            entries.append(old_entries[old_i])
            reused.add(rel)
        else:
            entries.append({"rel": rel, "sha256": digest, "title": title_of(text, rel)})
            to_embed.append((rel, text))
            embedded.add(rel)

    rows = [[] for _ in entries]
    for i, entry in enumerate(entries):
        old_i = old_by_rel.get(entry["rel"])
        if old_i is not None and old_matrix is not None and old_matrix[old_i] is not None:
            rows[i] = old_matrix[old_i]

    vectors = []
    for start in range(0, len(to_embed), BATCH):
        chunk = to_embed[start : start + BATCH]
        vectors.extend(embed_batch([text for _, text in chunk]))

    rel_index = {entry["rel"]: i for i, entry in enumerate(entries)}
    dim = old_dim
    for (rel, _), vec in zip(to_embed, vectors):
        rows[rel_index[rel]] = normalize(vec)
        if dim == 0:
            dim = len(vec)

    write_matrix(rows)
    write_manifest(entries, dim)

    created = sum(1 for rel in embedded if rel not in old_by_rel)
    updated = sum(1 for rel in embedded if rel in old_by_rel)
    deleted = len(set(old_by_rel) - {e["rel"] for e in entries})
    unchanged = len(reused)
    print(
        f"created={created} updated={updated} deleted={deleted} unchanged={unchanged} total={len(entries)}"
    )
    return 0


def search(query, limit, as_json):
    manifest = load_manifest()
    entries = manifest.get("entries", [])
    dim = manifest.get("dim", 0)
    matrix = load_matrix(dim, len(entries))
    if matrix is None or not entries:
        print("no index yet; run: vault-search reindex", file=sys.stderr)
        return 2

    try:
        query_vec = normalize(embed_batch([query])[0])
    except urllib.error.URLError as exc:
        print(f"ollama unavailable: {exc}", file=sys.stderr)
        return 1

    scored = sorted(
        (
            (sum(q * r for q, r in zip(query_vec, row)), i)
            for i, row in enumerate(matrix)
        ),
        reverse=True,
    )

    results = []
    for score, i in scored[:limit]:
        entry = entries[i]
        text, _ = read_note(entry["rel"])
        results.append(
            {
                "path": entry["rel"],
                "score": round(score, 4),
                "title": entry.get("title", Path(entry["rel"]).stem),
                "snippet": snippet_of(text),
            }
        )

    if as_json:
        print(json.dumps(results, indent=2))
    else:
        for r in results:
            print(f"{r['path']}\t{r['score']}")
            print(f"  {r['title']}")
            if r["snippet"]:
                print(f"  {r['snippet']}")
            print()
    return 0


def main():
    parser = argparse.ArgumentParser(
        prog="vault-search", description="semantic search over the knowledge vault"
    )
    parser.add_argument("query", nargs="*", help="search the vault by meaning")
    parser.add_argument("-n", "--limit", type=int, default=10)
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--reindex", action="store_true", help="rebuild the index")
    args = parser.parse_args()

    if args.reindex or args.query == ["reindex"]:
        return reindex()

    query = " ".join(args.query)
    if not query:
        parser.print_help()
        return 2
    return search(query, args.limit, args.json)


if __name__ == "__main__":
    sys.exit(main())
