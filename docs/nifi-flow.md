# Building the NiFi flow

Build this by hand in the NiFi UI the first time; dragging the processors yourself is the point.
Afterwards, export it (right-click the process group → **Download flow definition**) and commit
it as `nifi/medlog-migration-flow.json` so the repo shows a real NiFi artifact.

Open http://localhost:8443/nifi after `docker compose up`.

## Flow

```
GetFile ──► SplitRecord ──► UpdateAttribute ──► InvokeHTTP ──► EvaluateJsonPath ──► RouteOnAttribute
 (CSV in)   (500 rows,       (X-Batch-Id)       (POST to       (pull summary       ├─ clean ──► LogAttribute
            CSV → JSON)                         Spring API)    counts)             └─ has_rejects ──► PutFile (alerts/)
```

## Processor settings

| # | Processor | Key properties |
|---|---|---|
| 1 | **GetFile** | Input Directory `/opt/nifi/data/in` · File Filter `legacy_inventory.*\.csv` · Keep Source File `false` |
| 2 | **SplitRecord** | Record Reader `CSVReader` (Treat First Line as Header = true, Schema Access = Infer) · Record Writer `JsonRecordSetWriter` · Records Per Split `500` |
| 3 | **UpdateAttribute** | Add property `batch.id` = `${UUID()}` |
| 4 | **InvokeHTTP** | HTTP Method `POST` · Remote URL `http://validation-service:8080/api/validate/batch` · Request Content-Type `application/json` · Attributes to Send `batch.id` is not enough — add dynamic property `X-Batch-Id` = `${batch.id}` |
| 5 | **EvaluateJsonPath** | Destination `flowfile-attribute` · `rejected` = `$.rejected` · `accepted` = `$.accepted` |
| 6 | **RouteOnAttribute** | `has_rejects` = `${rejected:gt(0)}` |
| 7 | **PutFile** | Directory `/opt/nifi/data/alerts` (batch summaries that need analyst review) |

## Field-name mapping gotcha

The CSV uses `snake_case` headers; the Java `LegacyItemRecord` uses `camelCase`. Two ways to fix it,
both worth trying:

1. Add a **JoltTransformJSON** between SplitRecord and InvokeHTTP (shift spec renaming each field).
2. Or add `spring.jackson.property-naming-strategy: SNAKE_CASE` to `application.yml`.

Option 1 is more "NiFi"; option 2 is one line. Interviewers like hearing you weighed both.

## To run

```bash
mkdir -p data/in
cp data/legacy_inventory.csv data/in/
```

Watch the queue counts move, then check `GET http://localhost:8080/api/batches`.
