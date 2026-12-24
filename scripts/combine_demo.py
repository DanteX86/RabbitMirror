import json
from pathlib import Path

base = Path("exports")
parsed_path = base / "parsed.json"
clusters_path = base / "clusters.json"
counts_path = base / "activity-counts.json"


def load_json(p: Path):
    with p.open("r", encoding="utf-8") as f:
        return json.load(f)


parsed = load_json(parsed_path)
clusters = load_json(clusters_path)
activity_counts = load_json(counts_path)

combined = {
    "entries": parsed.get("entries", parsed),
    "clusters": clusters,
    "activity_counts": activity_counts,
    "metadata": {"source": "watch-history.html"},
}

out_path = base / "demo_data.json"
out_path.write_text(
    json.dumps(combined, ensure_ascii=False, indent=2), encoding="utf-8"
)
print(f"Wrote {out_path}")
