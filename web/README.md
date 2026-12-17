# Kasauti evidence dashboard

Open `index.html` in a browser. No installation or build step is required.
The **Offline snapshot** uses `data/offline.js` because browsers restrict
reading nearby JSON files from a `file://` page.

To read the JSON files directly, run this command from `web/` and open
[localhost:8000](http://localhost:8000/).

```sh
python -m http.server
```

Select a gate row with a click, tap, or Enter. N1 and N2 show the recorded
changes and repair options. S6 compares an empty selector with the passing
control. Its gate row reports the empty selector. Both bars use the full
inventory as their scale. **View JSON** opens the corresponding source file.

**MEASURED** marks counts from the runs. The payment scenarios are
**SIMULATED**. Scenario names, run IDs, request IDs and option numbers
identify records. They are not counts.

## Refreshing the offline snapshot

After changing `data/n1.json`, `data/n2.json` or `data/s6.json`, run the
following in a Python shell started in `web/`. Commit the refreshed snapshot
with the records. The HTTP view always loads the JSON files directly.

```python
import json
from pathlib import Path

data = Path("data")
records = {
    key: json.loads((data / f"{key.lower()}.json").read_text(encoding="utf-8"))
    for key in ("N1", "N2", "S6")
}
header = "// File URL snapshot. See web/README.md for refresh instructions.\n"
script = header + "window.offlineRecords = " + json.dumps(records, indent=2) + ";\n"
(data / "offline.js").write_text(script, encoding="utf-8")
```

Design doc §13.2 · Issue #18 · Owner Aniket (A/B)
