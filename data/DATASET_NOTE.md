# Dataset provenance and submission gate

The included `restaurants.json`, `dishes.json`, and `intents.json` are synthetic development fixtures. They are **not** the organiser's official dataset and must not be represented as such.

Official ZIP supplied in the challenge brief:

`https://d2ufls9ug2ki79.cloudfront.net/uploaded/1797832421911-twiggy_genie_v1.zip`

Fetch it when network access is available:

```bash
python scripts/fetch_official_dataset.py
```

The current build environment could not resolve the CloudFront host, so the official archive could not be retrieved here. After extraction, inspect its actual file/field layout and map it to the app's canonical JSON schema. Then run:

```bash
python scripts/validate_dataset.py
```

Do not overwrite the synthetic fixtures with guessed field mappings. Keep a copy of the original official archive in `data/official/` for provenance. After mapping to the canonical fields, use `scripts/import_dataset.py --reset-database` while the API and MCP processes are stopped; this clears existing carts/orders/conversations and reseeds the catalogue while retaining user profiles.
