# Test Data Manager (TDM) – Solution Design

![Architecture](architecture.png)

## 1. Goal

One place to **generate, store, hand out, version, taint and clean** test data for E2E tests, usable from a **React UI**, a **REST API** and a **CLI**, with the **least possible maintenance and deployment effort** on Azure + Azure DevOps.

## 2. Design principles (why it is this small)

| Decision | Why |
|---|---|
| **One container** (FastAPI API + built React UI) | One image, one deployment, one URL. No separate static hosting, CORS or gateway to maintain. |
| **Python FastAPI + Faker** | Faker gives hundreds of realistic data providers out of the box (names, IBANs, addresses, cards, locales). FastAPI gives OpenAPI/Swagger for free, so Java/JS/any client can generate a typed client. |
| **PostgreSQL with JSON columns** | Records are schemaless JSON, so new data shapes need **no DB migrations**. Only 3 tables. SQLite works locally with zero setup. |
| **Azure Container Apps** (scale-to-zero) | No VMs/AKS to patch, managed TLS and revisions, pays almost nothing when idle. |
| **PostgreSQL Flexible Server B1ms** | Managed backups/patching, cheapest tier is enough for test data. |
| **`az acr build` in the pipeline** | No Docker-capable agent needed. |
| **Terraform once, pipeline for every release** | Infra rarely changes; the pipeline only swaps the image. |
| **API keys** (`X-API-Key`) | Simple for pipelines and other machines. Can be swapped for Entra ID (Container Apps "Easy Auth") without code changes for the UI. |

## 3. Core concepts

### Template (versioned blueprint)
A named, **immutable** set of field specs. Saving an existing name creates **v+1**; older versions remain usable (`template_version`), so tests pinned to an older app version keep working.

```json
{
  "name": "customer",
  "fields": {
    "customerId": {"type": "pattern", "pattern": "CUST-#####"},
    "email":      {"type": "faker", "provider": "email"},
    "tier":       {"type": "enum", "values": ["GOLD", "SILVER"]},
    "age":        {"type": "int", "min": 18, "max": 90},
    "dob":        {"type": "date", "start": "-80y", "end": "-18y"},
    "address":    {"type": "object", "fields": {"city": {"type": "faker", "provider": "city"}}},
    "accounts":   {"type": "list", "min": 1, "max": 3, "of": {"type": "pattern", "pattern": "ACC-########"}},
    "country":    "GB"
  }
}
```
Types: `faker, pattern, enum, int, float, bool, uuid, date, const, object, list` (plain values = constants).

### Record (a piece of test data)
JSON `data` plus labels used to slice it:
`environment`, `release`, `app_version`, `feature`, `tags[]`, `template_name/version`, `batch_id`, `expires_at` (TTL).

### Lifecycle
```
generate/import → available → (checkout) → leased → release → available
                                              └→ consumed
             any → tainted (by release / app version / feature / env / tag / date / ids / data values)
tainted | consumed | expired → cleanup (delete)
available → promote → copy labelled for the new release
```
* **Checkout/lease** gives a record to exactly one test run (Postgres `SELECT … FOR UPDATE SKIP LOCKED`), so parallel pipelines never share data. Leases expire automatically. If the pool is empty it **generates on demand**.
* **Taint** marks data unusable with a reason (e.g. "R5 changed account schema"); tainted data is never handed out and can be untainted.
* **Promote** copies valid data forward to a new release/app version without changing the originals.
* **Versioning**: every change (generated, leased, edited, tainted…) writes a row in `record_history` with the full data snapshot, so you can see and restore any revision.

## 4. Ways to use it

| Need | UI | API | CLI |
|---|---|---|---|
| Build a template | Templates → Form or JSON | `POST /api/templates` | `tdm template-create -f x.json` |
| Single / bulk generate | Generate (preview, store, download) | `POST /api/generate` | `tdm generate customer -n 500 --release R5` |
| Bring your own JSON | Generate → Import my JSON | `POST /api/records/import` | `tdm import -f data.json` |
| Get data for a test | Records → Export | `POST /api/records/checkout` | `tdm checkout customer -n 2 --by run-42` |
| Give it back | Records → Release / Mark consumed | `POST /api/records/release` | `tdm release 12 13 --consumed` |
| Taint by release/date/etc. | Maintenance → Taint | `POST /api/taint` | `tdm taint --release R4 --reason "..."` |
| Carry data to new release | Maintenance → Promote | `POST /api/promote` | `tdm promote --release R4 --to-release R5` |
| Clean up | Maintenance → Clean up (dry run first) | `POST /api/cleanup` | `tdm cleanup --apply` |

Full API reference is live at `https://<your-app>/docs`.

### Java example (RestAssured)
```java
List<Map<String,Object>> data = given()
    .header("X-API-Key", System.getenv("TDM_API_KEY"))
    .contentType("application/json")
    .body(Map.of("filter", Map.of("template_name","customer","release","R5","data_contains",Map.of("tier","GOLD")),
                 "count", 1, "leased_by", "run-" + System.getenv("BUILD_BUILDID")))
    .post(System.getenv("TDM_URL") + "/api/records/checkout")
    .then().statusCode(200).extract().jsonPath().getList("");
```

## 5. Deployment (Azure DevOps)

1. **Infra, once**: `cd deploy/terraform && cp terraform.tfvars.example terraform.tfvars && terraform init && terraform apply`
   (creates RG, ACR, Container App env + app, Postgres, Log Analytics, managed identity). Validated against azurerm 5.16.
2. **Azure DevOps**: create an Azure Resource Manager service connection `tdm-azure`, point a pipeline at `azure-pipelines.yml`, set `ACR_NAME` to the Terraform output. Run it: **Test → Build → Deploy** (with a health check). The first apply uses a placeholder image until this first run.
3. **Housekeeping**: add `deploy/pipelines/tdm-nightly-cleanup.yml` as a second pipeline, with a variable group `tdm` (`TDM_URL`, secret `TDM_API_KEY`).
4. **Test pipelines**: copy the pattern in `deploy/pipelines/example-e2e-test-usage.yml` (lease → test → release).

**Running cost (indicative)**: Container Apps at scale-to-zero ≈ free tier, Postgres B1ms ≈ low tens of USD/month, ACR Basic ≈ a few USD/month. Set `min_replicas = 1` to avoid cold starts.

## 6. Hardening options (only if needed later)
* Swap API keys for Entra ID (Container Apps authentication) for the UI.
* Private networking: VNet-integrated Container Apps env + Postgres private access.
* Database URL from Key Vault reference instead of a Container App secret.
* Alembic migrations once the (small) relational schema starts changing.
* Data masking of production extracts before `import` if you seed from prod.
