# Building the NiFi flow

This flow picks up the legacy CSV, cuts it into 500-row JSON batches, sends each batch to the
Spring validation API, and routes the results so a batch with rejected rows leaves an alert file
for an analyst to review.

The finished flow is saved in [`nifi/medlog-migration-flow.json`](../nifi/medlog-migration-flow.json).
To load it, drag a **Process Group** onto the canvas, click the upload icon, and choose that file.
After loading, enable the two controller services (see step 2).

![NiFi flow](nifi-flow.png)

Open http://localhost:8443/nifi after `docker compose up`. It can take 1–2 minutes to load.

## Flow

```
GetFile ──► SplitRecord ──► UpdateAttribute ──► InvokeHTTP ──► EvaluateJsonPath ──► RouteOnAttribute
 (CSV in)   (500 rows,       (batch.id)         (POST to       (pull summary       ├─ has_rejects ──► PutFile (data/alerts/)
            CSV → JSON)                         Spring API)    counts)             └─ unmatched   ──► LogAttribute
```

## 1. Processor settings

| # | Processor | Properties |
|---|---|---|
| 1 | **GetFile** | Input Directory `/opt/nifi/data/in` · **File Filter** `legacy_inventory.*\.csv` · Path Filter *(leave empty)* · Keep Source File `false` |
| 2 | **SplitRecord** | Record Reader `CSVReader` · Record Writer `JsonRecordSetWriter` · Records Per Split `500` |
| 3 | **UpdateAttribute** | Add property `batch.id` = `${UUID()}` |
| 4 | **InvokeHTTP** | HTTP Method `POST` · HTTP URL `http://validation-service:8080/api/validate/batch` · Add property `X-Batch-Id` = `${batch.id}` |
| 5 | **EvaluateJsonPath** | Destination `flowfile-attribute` · Add `rejected` = `$.rejected` · Add `accepted` = `$.accepted` |
| 6 | **RouteOnAttribute** | Add `has_rejects` = `${rejected:gt(0)}` |
| 7 | **PutFile** | Directory `/opt/nifi/data/alerts` |
| 8 | **LogAttribute** | *(defaults)* |

Notes:
- **File Filter vs. Path Filter.** File Filter matches file names. Path Filter matches *subfolder*
  names inside the input directory. A file name pattern in Path Filter means GetFile silently
  skips every file sitting directly in `data/in`.
- **InvokeHTTP headers.** Every property added with **+** is sent as an HTTP header. Add only
  `X-Batch-Id`; a stray dynamic property with a space in its name produces an invalid header.
- **InvokeHTTP URL.** In NiFi 1.28 the property is named **HTTP URL** (older versions: Remote URL).
  The host is `validation-service`, the Docker Compose service name, not `localhost`.

## 2. Controller services

SplitRecord needs a reader and a writer. These are shared controller services, and they start
**disabled**. In SplitRecord's Properties, click the **→** next to Record Reader to open the list.

| Service | Settings |
|---|---|
| **CSVReader** | Schema Access Strategy `Use String Fields From Header` · Treat First Line as Header `true` |
| **JsonRecordSetWriter** | Defaults (Output Grouping = Array) |

Click the **⚡** on each and choose **Enable**.

`Use String Fields From Header` keeps every value as text. With `Infer Schema`, a bad row such as
`N/A` in the quantity column can fail the whole batch inside NiFi, before the validator ever sees it.
Catching and explaining bad data is the API's job, so NiFi should pass it through untouched.

## 3. Relationships (Configure → Relationships tab)

A processor stays invalid until every output is either connected or terminated.

| Processor | Connected | Terminate |
|---|---|---|
| GetFile | `success` → SplitRecord | — |
| SplitRecord | `splits` → UpdateAttribute | `original`, `failure` |
| UpdateAttribute | `success` → InvokeHTTP | — |
| InvokeHTTP | `Response` → EvaluateJsonPath | `Original`, `Retry`, `No Retry`, `Failure` |
| EvaluateJsonPath | `matched` → RouteOnAttribute | `unmatched`, `failure` |
| RouteOnAttribute | `has_rejects` → PutFile, `unmatched` → LogAttribute | — |
| PutFile | — | `success`, `failure` |
| LogAttribute | — | `success` |

The flow is ready when the status bar shows **⚠ 0**.

## 4. Field names: snake_case vs. camelCase

The CSV headers are `snake_case` (`record_id`), and the Java `LegacyItemRecord` fields are
`camelCase` (`recordId`). Without a fix, every field arrives empty and every row is rejected.

Two options were considered:

| Option | Pros | Cons |
|---|---|---|
| **JoltTransformJSON** in NiFi renaming each field | Keeps the API's contract unchanged; mapping is visible in the flow | One more processor and a shift spec to maintain per field |
| **Spring `SNAKE_CASE` naming strategy** | One line in `application.yml`; no per-field mapping | Changes the API's JSON for every client (requests *and* responses) |

**Chosen: Spring `SNAKE_CASE`.** NiFi is the only client of this API, and the legacy extract is the
source of truth for field names, so the API adopts the source's convention:

```yaml
spring:
  jackson:
    property-naming-strategy: SNAKE_CASE
```

Side effect: API responses are snake_case too (`batch_id`, `failures_by_rule`). The JSON paths
`$.rejected` and `$.accepted` are single words, so EvaluateJsonPath is unaffected.

## 5. Running and watching it

```bash
uv run generator/generate_legacy_data.py --rows 5000
cp data/legacy_inventory.csv data/in/
```

5,000 rows finish in a second or two, and the canvas refreshes only about every 30 seconds.
Right-click the canvas → **Refresh** to update it. The In/Out counts cover the last 5 minutes.

To watch the batches step by step:
1. **Stop InvokeHTTP** before copying the file in. The 10 batches queue up in front of it.
2. Right-click that queue → **List queue** → ⓘ → **View** to see the JSON, and **Attributes** to see `batch.id`.
3. **Start InvokeHTTP** and refresh to watch the queue drain.
4. **☰ → Data Provenance** shows every event; open one and view the output to see the API's response.

Check the results:

```bash
curl http://localhost:8080/api/batches
ls data/alerts
```

## Troubleshooting

| Symptom | Cause / fix |
|---|---|
| File stays in `data/in` | Pattern is in Path Filter instead of File Filter, or GetFile isn't running |
| `ls: cannot access 'C:/Program Files/Git/opt/...'` | Git Bash rewrote the Linux path. Prefix the command with `MSYS_NO_PATHCONV=1` or start the path with `//` |
| Every row rejected | snake_case/camelCase mismatch; see section 4 |
| SplitRecord invalid: "Controller Service … is disabled" | Enable CSVReader and JsonRecordSetWriter (⚡) |
| Processor invalid: "Relationship … is not connected" | Connect it or terminate it on the Relationships tab |
