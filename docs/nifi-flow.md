# Building the NiFi flow

This flow picks up the legacy CSV, cuts it into 500-row JSON batches, tags each batch with a
traceable ID, sends each batch to the Spring validation API, and routes the results: a batch
with rejected rows leaves an alert file for an analyst, and a batch the API could not process
leaves an error file instead of disappearing.

The finished flow is saved in [`nifi/medlog-migration-flow.json`](../nifi/medlog-migration-flow.json).
To load it, drag a **Process Group** onto the canvas, click the upload icon, and choose that file.
After loading, enable the two controller services (section 3) and check the Parameter Context
values (section 1).

![NiFi flow](nifi-flow.png)

Open http://localhost:8443/nifi after `docker compose up`. It can take 1–2 minutes to load.

## Flow

```
GetFile ──► SplitRecord ──► UpdateAttribute ──► InvokeHTTP ──┬─ Response ──► EvaluateJsonPath ──► RouteOnAttribute
 (CSV in)   (500 rows,       (batch.id,          (POST to     │                (pull summary       ├─ has_rejects ──► PutFile (alerts)
            CSV → JSON)       filename)          Spring API)  │                 counts)            └─ unmatched   ──► LogAttribute
                                                              └─ Failure / No Retry / Retry ──► PutFile - errors
```

## 1. Parameter Context

Environment-specific values live in one Parameter Context, `medlog-local`, attached to the
root process group (right-click the canvas → **Configure** → **General** →
**Process Group Parameter Context**). Processors reference them as `#{name}`, so the same flow
deploys to another environment by attaching a different context with the same parameter names.

| Parameter | Value (local) | Used by |
|---|---|---|
| `input.dir` | `/opt/nifi/data/in` | GetFile · Input Directory |
| `file.filter` | `legacy_inventory.*\.csv` | GetFile · File Filter |
| `records.per.split` | `500` | SplitRecord · Records Per Split |
| `api.url` | `http://validation-service:8080/api/validate/batch` | InvokeHTTP · HTTP URL |
| `alert.dir` | `/opt/nifi/data/alerts` | PutFile (alerts) · Directory |
| `error.dir` | `/opt/nifi/data/errors` | PutFile - errors · Directory |

Edit values in **☰ → Parameter Contexts**. When a value changes, NiFi stops every processor that
uses it, applies the new value and restarts them.

Credentials (database passwords, API keys) belong in parameters marked **Sensitive**: NiFi hides
their values in the UI and leaves them out of exported flow definitions, so they never reach Git.

### `#{...}` vs. `${...}`

| Syntax | Name | Decided | Examples in this flow |
|---|---|---|---|
| `#{...}` | Parameter | Once per environment, in configuration | `#{api.url}`, `#{input.dir}` |
| `${...}` | Expression Language | For each FlowFile, while running | `${fragment.index}`, `${rejected:gt(0)}` |

## 2. Processor settings

| # | Processor | Properties |
|---|---|---|
| 1 | **GetFile** | Input Directory `#{input.dir}` · File Filter `#{file.filter}` · Path Filter *(leave empty)* · Keep Source File `false` |
| 2 | **SplitRecord** | Record Reader `CSVReader` · Record Writer `JsonRecordSetWriter` · Records Per Split `#{records.per.split}` |
| 3 | **UpdateAttribute** | Add `batch.id` = `${fragment.identifier}-${fragment.index}` · Add `filename` = `${fragment.identifier}-${fragment.index}.json` |
| 4 | **InvokeHTTP** | HTTP Method `POST` · HTTP URL `#{api.url}` · Add property `X-Batch-Id` = `${batch.id}` |
| 5 | **EvaluateJsonPath** | Destination `flowfile-attribute` · Add `rejected` = `$.rejected` · Add `accepted` = `$.accepted` |
| 6 | **RouteOnAttribute** | Add `has_rejects` = `${rejected:gt(0)}` |
| 7 | **PutFile** (alerts) | Directory `#{alert.dir}` |
| 8 | **PutFile - errors** | Directory `#{error.dir}` · Create Missing Directories `true` · Conflict Resolution `fail` |
| 9 | **LogAttribute** | *(defaults)* |

Notes:
- **File Filter vs. Path Filter.** File Filter matches file names. Path Filter matches *subfolder*
  names inside the input directory. A file name pattern in Path Filter means GetFile silently
  skips every file sitting directly in `data/in`.
- **InvokeHTTP headers.** Every property added with **+** is sent as an HTTP header. Add only
  `X-Batch-Id`; a stray dynamic property with a space in its name produces an invalid header.
- **InvokeHTTP URL.** In NiFi 1.28 the property is named **HTTP URL** (older versions: Remote URL).
  The host is `validation-service`, the Docker Compose service name, not `localhost`.

### Batch IDs and file names

SplitRecord tags every batch with `fragment.identifier` (one ID shared by all batches from the
same source file) and `fragment.index` (the batch number, starting at 0). Both `batch.id` and
`filename` are built from those, so a batch ID such as `5d00db67-9ef5-459c-9878-1fa3f1eb4ffa-3`
means "batch 3 of source file 5d00db67…". The same ID appears in Postgres (`batch_run`),
MongoDB (`quarantine`) and any alert or error file, so a batch can be traced end to end.

**UpdateAttribute gotcha.** All properties in one UpdateAttribute are evaluated at the same time,
against the attributes the FlowFile had when it arrived. A property cannot use a value another
property in the *same* processor is creating. An earlier version set `batch.id` = `${UUID()}` and
`filename` = `${batch.id}.json`: `batch.id` was still empty when `filename` was evaluated, every
file was named `.json`, and 9 of 10 failed batches were lost to "file already exists".

## 3. Controller services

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

## 4. Relationships (Configure → Relationships tab)

A processor stays invalid until every output is either connected or terminated. Terminate only
outputs where nothing worth keeping can arrive: a terminated `failure` drops data without a trace.

| Processor | Connected | Terminate | Retry |
|---|---|---|---|
| GetFile | `success` → SplitRecord | — | — |
| SplitRecord | `splits` → UpdateAttribute | `original`, `failure` | — |
| UpdateAttribute | `success` → InvokeHTTP | — | — |
| InvokeHTTP | `Response` → EvaluateJsonPath · `Failure`, `No Retry`, `Retry` → PutFile - errors | `Original` | — |
| EvaluateJsonPath | `matched` → RouteOnAttribute | `unmatched`, `failure` | — |
| RouteOnAttribute | `has_rejects` → PutFile (alerts) · `unmatched` → LogAttribute | — | — |
| PutFile (alerts) | — | `success`, `failure` | — |
| PutFile - errors | — | `success` | `failure` |
| LogAttribute | — | `success` | — |

InvokeHTTP's failure outputs:

| Output | When it happens |
|---|---|
| `Failure` | No connection at all (wrong address, API down) |
| `No Retry` | The API answered 4xx (bad request; retrying won't help) |
| `Retry` | The API answered 5xx (server problem; may work later) |

The flow is ready when the status bar shows **⚠ 0**.

## 5. Field names: snake_case vs. camelCase

The CSV headers are `snake_case` (`record_id`), and the Java `LegacyItemRecord` fields are
`camelCase` (`recordId`). Without a fix, every field arrives empty and every row is rejected.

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

## 6. Running and watching it

```bash
uv run generator/generate_legacy_data.py --rows 5000
cp data/legacy_inventory.csv data/in/
```

For clean numbers, reset the databases **before** copying the file in (see the README).

5,000 rows finish in a second or two, and the canvas refreshes only about every 30 seconds.
Right-click the canvas → **Refresh** to update it. The In/Out counts cover the last 5 minutes.

To watch the batches step by step:
1. **Stop InvokeHTTP** before copying the file in. The 10 batches queue up in front of it.
2. Right-click that queue → **List queue** → ⓘ → **View** to see the JSON, and **Attributes** to see `batch.id` and `filename`.
3. **Start InvokeHTTP** and refresh to watch the queue drain.
4. **☰ → Data Provenance** shows every event; open one and view the output to see the API's response.

Check the results:

```bash
curl http://localhost:8080/api/batches
ls data/alerts
```

## 7. Testing failure handling

Point the flow at a bad endpoint on purpose and confirm no batch is lost:

1. In **☰ → Parameter Contexts**, set `api.url` to `http://validation-service:8081/api/validate/batch` (wrong port).
2. Run the file through:
   ```bash
   cp data/legacy_inventory.csv data/in/
   ls data/errors
   ```
   Expect one file per batch, `<file id>-0.json` to `<file id>-9.json`, each holding that batch's 500 rows.
3. Set `api.url` back to port `8080`, then clear `data/errors`.

## Troubleshooting

| Symptom | Cause / fix |
|---|---|
| File stays in `data/in` | Pattern is in Path Filter instead of File Filter, or GetFile isn't running |
| `curl …/api/batches` returns `[]` | No file copied since the last database reset, or a processor is stopped (status bar should show ▶ 9) |
| `ls: cannot access 'C:/Program Files/Git/opt/...'` | Git Bash rewrote the Linux path. Prefix the command with `MSYS_NO_PATHCONV=1` or start the path with `//` |
| Every row rejected | snake_case/camelCase mismatch; see section 5 |
| Processor ⚠ naming a parameter | Parameter name typo, or the Parameter Context isn't attached to the canvas |
| Batches vanish when the API is unreachable | InvokeHTTP failure outputs terminated; route them to PutFile - errors (section 4) |
| Only one error file, named `.json` | `filename` built from a value set in the same UpdateAttribute; see "UpdateAttribute gotcha" |
| SplitRecord invalid: "Controller Service … is disabled" | Enable CSVReader and JsonRecordSetWriter (⚡) |
| Processor invalid: "Relationship … is not connected" | Connect it or terminate it on the Relationships tab |
