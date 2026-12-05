# Multi-ATS Hiring Intent & Tech Stack Monitor (Greenhouse, Lever, Ashby)

**Turn public ATS job boards into real-time B2B buying signals and engineering tech stack intelligence — for just `$3.00 / 1,000 results`.**

Unlike slow, fragile LinkedIn or Indeed scrapers that require headless browsers and expensive residential proxies, this Actor connects **directly to the official public JSON APIs** of **Greenhouse**, **Lever**, and **Ashby**. Every job posting is automatically enriched with **B2B Hiring Intent Signals**, **40+ Tech Stack Fingerprints**, and **Compensation Ranges**.

---

## Why Use This Actor?

| Feature | Traditional Job Board Scrapers | Multi-ATS Hiring Intent Monitor |
| :--- | :--- | :--- |
| **Architecture** | Headless Chrome + Residential Proxies | **Pure HTTP JSON API (Zero Browser, Zero Proxy)** |
| **Speed** | Minutes per company | **Milliseconds per company** |
| **Reliability** | Breaks on CAPTCHAs & DOM changes | **Official structured JSON endpoints** |
| **Intelligence** | Raw job text only | **Auto-tagged Intent Signals + Tech Stack + Salary** |
| **Pricing** | `$10–$25 / 1,000` or `$49/mo` subscription | **`$3.00 / 1,000 results` (Pay-per-result)** |

---

## Key Use Cases

- **B2B Outbound & RevOps**: Detect accounts actively hiring for `SOC2/Security` (ready to buy compliance/security tools), `AI/LLM` (buying GPUs, vector DBs, eval platforms), or `Enterprise Sales` (scaling upmarket).
- **Technographics & Competitive Intelligence**: Discover which prospects run **Snowflake**, **Kubernetes**, **PyTorch**, **Rust**, **Next.js**, **Databricks**, or **Salesforce** directly from their engineering JDs.
- **VC & PE Sourcing**: Track sudden hiring surges and `Expansion` roles (`Founding`, `EMEA`, `APAC`, `VP`) across high-growth startups.
- **AI Agents & MCP Workflows**: Plug directly into Claude Desktop, Cursor, LangChain, or n8n via Apify's official MCP Server to give your sales/research agents live hiring intelligence.

---

## Input Configuration

Provide a list of target companies using the format `<ats>:<company_slug>`:

```json
{
  "companies": [
    "greenhouse:stripe",
    "greenhouse:anthropic",
    "lever:palantir",
    "ashby:openai"
  ],
  "keywords": [],
  "detect_tech_stack": true,
  "max_jobs_per_company": 50
}
```

### Input Parameters
- **`companies`** *(required)*: Array of targets in `greenhouse:<slug>`, `lever:<slug>`, or `ashby:<slug>` format. Invalid or 404 slugs are automatically logged and skipped without failing the run.
- **`keywords`** *(optional)*: Case-insensitive keywords to filter postings (matches title, department, location, or description).
- **`detect_tech_stack`** *(boolean, default `true`)*: Scans every JD for 40+ modern languages, frameworks, AI/ML libraries, cloud providers, and data warehouses.
- **`max_jobs_per_company`** *(integer, default `50`)*: Cap emitted jobs per company (`0` = unlimited).

---

## Output Example (Apify Dataset JSON)

```json
{
  "ats": "greenhouse",
  "company_slug": "anthropic",
  "job_id": "4492018008",
  "title": "Staff Security Engineer, Cloud Infrastructure",
  "department": "Security",
  "location": "San Francisco, CA",
  "employment_type": null,
  "published_at": "2026-12-01T18:22:10-05:00",
  "salary_range": "$320,000 - $405,000",
  "hiring_intent_signals": [
    "AI/LLM",
    "SOC2/Security",
    "Platform/Infra"
  ],
  "tech_stack": [
    "Python",
    "Kubernetes",
    "AWS",
    "GCP",
    "Terraform"
  ],
  "url": "https://boards.greenhouse.io/anthropic/jobs/4492018008",
  "description_snippet": "We are looking for a Staff Security Engineer to harden our cloud and model training infrastructure...",
  "scraped_at": "2026-12-05T05:35:00+00:00"
}
```

---

## MCP Server Integration (Claude Desktop / Cursor / AI Agents)

Expose this Actor as a native **Model Context Protocol (MCP)** tool using `@apify/actors-mcp-server`:

```json
{
  "mcpServers": {
    "apify-ats-monitor": {
      "command": "npx",
      "args": [
        "-y",
        "@apify/actors-mcp-server",
        "--actors",
        "YOUR_USERNAME/multi-ats-hiring-intent-monitor"
      ],
      "env": {
        "APIFY_TOKEN": "YOUR_APIFY_API_TOKEN"
      }
    }
  }
}
```

---

## Local Development & Deployment

```bash
# 1. Run live demo locally (zero external dependencies required!)
python src/main.py --demo

# 2. Deploy directly to Apify Store
npm install -g apify-cli
apify login
apify push
```

## Pricing

Simple, transparent **Pay-Per-Result** pricing: **`$3.00` per 1,000 job records** (`$0.003` per enriched job). No monthly lock-in, no proxy surcharges.
