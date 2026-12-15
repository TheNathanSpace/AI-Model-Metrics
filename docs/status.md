# Status

**Last updated:** 2026-12-15 — Progress Index column
**Latest change:** Progress is Artificial Analysis Progress Index v1, fetched with the coding benchmarks and shown beside Intelligence and Coding. Intelligence and Coding stay the current suite.

## Pickup

| Area | State |
| --- | --- |
| Data fetch (OR + models.dev + HF + opt-in batch web) | Implemented ([SRC-01](requirements.md#src-01), [SRC-05](requirements.md#src-05)–[SRC-06](requirements.md#src-06), [SRC-09](requirements.md#src-09)–[SRC-12](requirements.md#src-12)) |
| SQLite + FastAPI | Implemented ([PLT-01](requirements.md#plt-01), [PLT-10](requirements.md#plt-10), [SRC-02](requirements.md#src-02), [SRC-05](requirements.md#src-05), [SRC-11](requirements.md#src-11)) |
| Opt-in Public API (`/api/v1/*`) + MCP (`/mcp`) | Implemented ([PLT-11](requirements.md#plt-11), [PLT-12](requirements.md#plt-12)) |
| Next.js table + filters + mobile layout | Implemented ([QRY-01](requirements.md#qry-01)–[QRY-13](requirements.md#qry-13), [UI-01](requirements.md#ui-01), [UI-03](requirements.md#ui-03)–[UI-06](requirements.md#ui-06), [UI-09](requirements.md#ui-09)–[UI-17](requirements.md#ui-17)) |
| Plots | Not started ([UI-02](requirements.md#ui-02)) |
| Docker / env / logging / proxy | Implemented ([PLT-02](requirements.md#plt-02)–[PLT-06](requirements.md#plt-06), [PLT-09](requirements.md#plt-09)) |
| External + project OpenAPI tooling | Implemented ([PLT-07](requirements.md#plt-07), [PLT-08](requirements.md#plt-08)) |
| Requirements + backlog | [`requirements.md`](requirements.md), [`todo.md`](todo.md) |

## UI map (filters vs columns)

Reset all of these dang modifiers is first in the left column. Pin all filtered models and Clear pins share the next row, each half that column. The missing-values switch follows. Off drops a model missing a value only when that filter is narrowed, selected, or filled in. A full-span range is not active. With no active filters, off changes nothing. A ? beside the switch states this. Panel filters follow this column order. The missing-values switch stays first. Rank has no filter. Each column's default width is its header label. Name fits 90% of loaded cells, then fills the leftover width of a 1920px-wide page. Input fits all five modality icons. Sortable columns also include the sort icon. The pin column fits the pin control.

| Dimension | Column | Dedicated filter | Requirement |
| --- | --- | --- | --- |
| Pin | yes (pin control; not sortable) | yes (hide unpinned; Pin all filtered models adds the current rows; Clear pins empties the set). Pins stay in the table through other filters, and stay first unless a non-default sort is active | [UI-14](requirements.md#ui-14) |
| Rank | yes when a sort is active (1, 2, 3… in the current sort, across pages; hidden when `sort=none`; not sortable) | no | [UI-16](requirements.md#ui-16) |
| Name | yes (links to the OpenRouter page) | yes (name/slug search; punctuation ignored; whole numbers; comma OR; `-` exclude; resizable field) | [QRY-13](requirements.md#qry-13), [UI-05](requirements.md#ui-05) |
| Input / output modalities | yes (Lucide icons, OpenRouter colors, filter-option order; tooltip lists the names). Input fits all five icons. Transcription and embeddings use a darker shade of those colors | yes (after Name) | [QRY-08](requirements.md#qry-08), [QRY-09](requirements.md#qry-09), [UI-04](requirements.md#ui-04) |
| Open weights | yes | yes (switch) | [QRY-11](requirements.md#qry-11), [UI-09](requirements.md#ui-09) |
| Size | yes (thousands through 900k, e.g. `400k`; millions through 900M, e.g. `500M`; billions through 900B, e.g. `410B`; trillions above that, e.g. `1T`; 100–900 of a unit rounds to the nearest 10; tooltip is the parameter count) | yes (range) | [QRY-12](requirements.md#qry-12), [UI-09](requirements.md#ui-09) |
| Intelligence | yes (Intelligence / Coding / Progress). Coding is 60% FrontierCode 2.0 and 40% Terminal-Bench 4.1. The header tooltip states that blend. A Coding cell hover shows `FrontierCode 2.0 / Terminal-Bench 4.1: <frontier> / <terminal>` beside that cell when both inputs are stored. Intelligence is the single OpenRouter index. Progress is Artificial Analysis Progress Index v1, one scale across benchmark generations, that release at its best measured effort. o3-mini (high) is 220 and GPT-5.5 (xhigh) is 320. All three cells link to the model's Artificial Analysis page when `url_artificial_analysis` is stored | yes (three range filters) | [QRY-01](requirements.md#qry-01) |
| Context length | yes (thousands through 900k, e.g. `130k`; millions above that, e.g. `1M`; 100–900 of a unit rounds to the nearest 10; tooltip is the token count) | yes | [QRY-04](requirements.md#qry-04) |
| Usage cost | yes, when a positive token count is entered (left of input cost; cell is cents; hover is the full fractional dollars) | token-count box, then a cost range (labels are cents; thumb and endpoint hover is the full fractional dollars) | [UI-11](requirements.md#ui-11) |
| Input / output cost | yes (chosen provider; header tooltip: per million tokens) | yes | [QRY-02](requirements.md#qry-02), [UI-06](requirements.md#ui-06) |
| Throughput | yes (chosen provider p50, last 30 minutes) | yes | [QRY-03](requirements.md#qry-03), [UI-06](requirements.md#ui-06) |
| Latency | yes (chosen provider p50, seconds, last 30 minutes; tooltip is milliseconds, e.g. `4,180 ms`) | yes | [UI-06](requirements.md#ui-06) |
| Creation date | yes | yes | [QRY-05](requirements.md#qry-05) |
| Knowledge cutoff | yes (header Cutoff; tooltip Knowledge Cutoff) | yes | [QRY-07](requirements.md#qry-07) |
| Creator | yes (`Author:` prefix, else a leading word that starts the slug, else the title-cased slug) | yes | [QRY-06](requirements.md#qry-06) |

## Next session

Start from **[`todo.md`](todo.md)** (plots). Do not resurrect parallel lists.
