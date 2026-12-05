#!/usr/bin/env python3
"""
Multi-ATS Hiring Intent & Tech Stack Monitor (Greenhouse, Lever, Ashby)
-----------------------------------------------------------------------
Browserless, proxy-free Apify Actor built with Python 3.12 standard library
and optional Apify SDK integration. Directly queries public JSON job board
APIs for Greenhouse, Lever, and Ashby, then enriches every posting with
B2B hiring intent signals, tech stack fingerprints, and salary ranges.
"""

from __future__ import annotations

import argparse
import asyncio
import datetime as dt
import html
import json
import logging
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

# Optional Apify SDK import with graceful stdlib fallback for local execution
try:
    from apify import Actor  # type: ignore

    HAS_APIFY_SDK = True
except ImportError:
    Actor = None
    HAS_APIFY_SDK = False

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger("multi-ats-monitor")

USER_AGENT = (
    "MultiATS-HiringIntent-Monitor/1.0 (+https://apify.com; Python-urllib)"
)
REQUEST_TIMEOUT_SECONDS = 20
MAX_RETRIES = 2

# ---------------------------------------------------------------------------
# Hiring Intent Signal Taxonomy
# ---------------------------------------------------------------------------
INTENT_PATTERNS: dict[str, list[re.Pattern[str]]] = {
    "AI/LLM": [
        re.compile(
            r"\b(llm|llms|large language model|generative ai|genai|rag|"
            r"retrieval augmented|ai agent|agentic|prompt engineering|"
            r"fine[- ]tuning|rlhf|foundation model|multimodal|embeddings|"
            r"machine learning|deep learning|applied ai|ai engineer|"
            r"inference optimization|vllm|langchain|llamaindex|openai|anthropic)\b",
            re.IGNORECASE,
        )
    ],
    "Enterprise Sales": [
        re.compile(
            r"\b(enterprise sales|enterprise account executive|enterprise ae|"
            r"strategic accounts|solutions architect|sales engineer|"
            r"pre[- ]sales|fortune 500|mid[- ]market|channel partner|"
            r"revenue operations|revops|field sales|account director|"
            r"federal sales|public sector)\b",
            re.IGNORECASE,
        )
    ],
    "SOC2/Security": [
        re.compile(
            r"\b(soc ?2|soc2|iso ?27001|fedramp|hipaa|gdpr|grc|"
            r"information security|infosec|appsec|application security|"
            r"cloud security|security engineer|penetration testing|"
            r"vulnerability|zero trust|siem|compliance|trust & safety|"
            r"devsecops|ciso)\b",
            re.IGNORECASE,
        )
    ],
    "Expansion": [
        re.compile(
            r"\b(founding engineer|founding|0 to 1|zero to one|"
            r"new market|international expansion|emea|apac|latam|"
            r"regional director|country manager|head of|vp of|vice president|"
            r"general manager|go[- ]to[- ]market|gtm|greenfield)\b",
            re.IGNORECASE,
        )
    ],
    "Data/Analytics": [
        re.compile(
            r"\b(data engineer|analytics engineer|data warehouse|data lake|"
            r"lakehouse|business intelligence|bi engineer|data platform|"
            r"etl|elt|data pipeline|data scientist|experimentation)\b",
            re.IGNORECASE,
        )
    ],
    "Platform/Infra": [
        re.compile(
            r"\b(site reliability|sre|devops|platform engineer|"
            r"cloud infrastructure|distributed systems|kubernetes|"
            r"observability|finops|systems engineer|production engineer)\b",
            re.IGNORECASE,
        )
    ],
    "PLG/Growth": [
        re.compile(
            r"\b(product[- ]led growth|plg|growth engineer|growth marketing|"
            r"lifecycle marketing|demand generation|performance marketing|"
            r"conversion rate|onboarding|self[- ]serve)\b",
            re.IGNORECASE,
        )
    ],
}

# ---------------------------------------------------------------------------
# Tech Stack Fingerprinting Dictionary (40+ modern technologies)
# ---------------------------------------------------------------------------
TECH_STACK_PATTERNS: dict[str, re.Pattern[str]] = {
    # Languages
    "Python": re.compile(r"\bpython\b", re.IGNORECASE),
    "Rust": re.compile(r"\brust\b", re.IGNORECASE),
    "Go": re.compile(r"\b(golang|go\s+1\.\d+|in\s+go\b|go\s+and\s+)", re.IGNORECASE),
    "TypeScript": re.compile(r"\btypescript\b", re.IGNORECASE),
    "JavaScript": re.compile(r"\bjavascript\b", re.IGNORECASE),
    "Java": re.compile(r"\bjava\b", re.IGNORECASE),
    "C++": re.compile(r"(?<!\w)c\+\+(?!\w)", re.IGNORECASE),
    "Scala": re.compile(r"\bscala\b", re.IGNORECASE),
    "Ruby": re.compile(r"\b(ruby|ruby on rails|rails)\b", re.IGNORECASE),
    "SQL": re.compile(r"\bsql\b", re.IGNORECASE),
    # Frontend & Backend Frameworks
    "React": re.compile(r"\b(react|reactjs|react\.js)\b", re.IGNORECASE),
    "Next.js": re.compile(r"\b(next\.js|nextjs)\b", re.IGNORECASE),
    "Node.js": re.compile(r"\b(node\.js|nodejs)\b", re.IGNORECASE),
    "FastAPI": re.compile(r"\bfastapi\b", re.IGNORECASE),
    "Django": re.compile(r"\bdjango\b", re.IGNORECASE),
    "GraphQL": re.compile(r"\bgraphql\b", re.IGNORECASE),
    "gRPC": re.compile(r"\bgrpc\b", re.IGNORECASE),
    # AI / ML
    "PyTorch": re.compile(r"\bpytorch\b", re.IGNORECASE),
    "TensorFlow": re.compile(r"\btensorflow\b", re.IGNORECASE),
    "JAX": re.compile(r"\bjax\b", re.IGNORECASE),
    "CUDA": re.compile(r"\bcuda\b", re.IGNORECASE),
    "LangChain": re.compile(r"\blangchain\b", re.IGNORECASE),
    "vLLM": re.compile(r"\bvllm\b", re.IGNORECASE),
    "Hugging Face": re.compile(r"\b(hugging ?face|transformers)\b", re.IGNORECASE),
    "Ray": re.compile(r"\bray\b"),  # Case-sensitive to avoid common words
    # Cloud & DevOps
    "AWS": re.compile(r"\b(aws|amazon web services)\b", re.IGNORECASE),
    "GCP": re.compile(r"\b(gcp|google cloud)\b", re.IGNORECASE),
    "Azure": re.compile(r"\bazure\b", re.IGNORECASE),
    "Kubernetes": re.compile(r"\b(kubernetes|k8s)\b", re.IGNORECASE),
    "Docker": re.compile(r"\bdocker\b", re.IGNORECASE),
    "Terraform": re.compile(r"\bterraform\b", re.IGNORECASE),
    # Data & Streaming
    "Snowflake": re.compile(r"\bsnowflake\b", re.IGNORECASE),
    "Databricks": re.compile(r"\bdatabricks\b", re.IGNORECASE),
    "BigQuery": re.compile(r"\bbigquery\b", re.IGNORECASE),
    "dbt": re.compile(r"\bdbt\b", re.IGNORECASE),
    "Spark": re.compile(r"\b(apache spark|pyspark|spark)\b", re.IGNORECASE),
    "Kafka": re.compile(r"\bkafka\b", re.IGNORECASE),
    "Airflow": re.compile(r"\bairflow\b", re.IGNORECASE),
    # Databases
    "PostgreSQL": re.compile(r"\b(postgresql|postgres)\b", re.IGNORECASE),
    "Redis": re.compile(r"\bredis\b", re.IGNORECASE),
    "ClickHouse": re.compile(r"\bclickhouse\b", re.IGNORECASE),
    "Elasticsearch": re.compile(r"\belasticsearch\b", re.IGNORECASE),
    "MongoDB": re.compile(r"\bmongodb\b", re.IGNORECASE),
    # Observability & GTM/Sec
    "Datadog": re.compile(r"\bdatadog\b", re.IGNORECASE),
    "Prometheus": re.compile(r"\bprometheus\b", re.IGNORECASE),
    "OpenTelemetry": re.compile(r"\bopentelemetry\b", re.IGNORECASE),
    "Salesforce": re.compile(r"\bsalesforce\b", re.IGNORECASE),
}

# Salary extraction regex for JDs without native structured compensation
SALARY_REGEX = re.compile(
    r"(?:(?:US|USD|CAD|EUR|GBP)?\s*[\$\€\£]\s*\d{2,3}(?:,\d{3})+|\$\s*\d{2,3}k)"
    r"(?:\s*(?:-|–|—|to)\s*"
    r"(?:(?:US|USD|CAD|EUR|GBP)?\s*[\$\€\£]\s*\d{2,3}(?:,\d{3})+|\$\s*\d{2,3}k))?",
    re.IGNORECASE,
)

HTML_TAG_RE = re.compile(r"<[^>]+>")
WHITESPACE_RE = re.compile(r"\s+")


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def strip_html(raw_html: str | None) -> str:
    """Unescape HTML entities and strip markup to clean plain text."""
    if not raw_html:
        return ""
    unescaped = html.unescape(raw_html)
    # Greenhouse sometimes double-encodes HTML entities
    if "&lt;" in unescaped or "&gt;" in unescaped:
        unescaped = html.unescape(unescaped)
    text = HTML_TAG_RE.sub(" ", unescaped)
    return WHITESPACE_RE.sub(" ", text).strip()


def extract_salary_from_text(text: str) -> str | None:
    """Extract the most likely annual compensation range from job description text."""
    if not text:
        return None
    matches = SALARY_REGEX.findall(text)
    if not matches:
        return None
    # Prefer ranges (containing '-', '–', '—', or 'to') over single numbers
    for m in matches:
        if any(sep in m.lower() for sep in ("-", "–", "—", " to ")):
            return WHITESPACE_RE.sub(" ", m).strip()
    return WHITESPACE_RE.sub(" ", matches[0]).strip()


def detect_hiring_intent(title: str, department: str, description: str) -> list[str]:
    """Classify B2B hiring intent signals from title, department, and JD text."""
    combined = f"{title} {department} {description}"
    signals: list[str] = []
    for signal_name, patterns in INTENT_PATTERNS.items():
        if any(p.search(combined) for p in patterns):
            signals.append(signal_name)
    return signals


def detect_tech_stack_tags(title: str, description: str) -> list[str]:
    """Extract normalized technology stack tags from job title and description."""
    combined = f"{title}\n{description}"
    found: list[str] = []
    for tech_name, pattern in TECH_STACK_PATTERNS.items():
        if pattern.search(combined):
            found.append(tech_name)
    return found


def http_get_json(url: str) -> tuple[Any | None, int | None, str | None]:
    """
    Perform an HTTP GET request expecting JSON.
    Returns (data, status_code, error_message).
    Gracefully handles 404/410 and retries transient 429/5xx errors.
    """
    headers = {
        "User-Agent": USER_AGENT,
        "Accept": "application/json",
    }
    req = urllib.request.Request(url, headers=headers, method="GET")

    for attempt in range(MAX_RETRIES + 1):
        try:
            with urllib.request.urlopen(req, timeout=REQUEST_TIMEOUT_SECONDS) as resp:
                status = resp.status
                body = resp.read().decode("utf-8", errors="replace")
                return json.loads(body), status, None
        except urllib.error.HTTPError as exc:
            status = exc.code
            if status in (404, 410):
                return None, status, f"HTTP {status} Not Found"
            if status in (429, 500, 502, 503, 504) and attempt < MAX_RETRIES:
                backoff = 1.0 * (2**attempt)
                logger.warning(
                    "Transient HTTP %s for %s; retrying in %.1fs...",
                    status,
                    url,
                    backoff,
                )
                time.sleep(backoff)
                continue
            return None, status, f"HTTP {status}: {exc.reason}"
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
            if attempt < MAX_RETRIES:
                backoff = 1.0 * (2**attempt)
                logger.warning(
                    "Network/JSON error for %s (%s); retrying in %.1fs...",
                    url,
                    exc,
                    backoff,
                )
                time.sleep(backoff)
                continue
            return None, None, str(exc)

    return None, None, "Max retries exceeded"


def parse_target(target: str) -> tuple[str, str] | None:
    """Parse 'ats:slug' string into (ats, slug)."""
    cleaned = target.strip()
    if ":" not in cleaned:
        logger.warning("Invalid target format '%s' (expected 'ats:slug'). Skipping.", target)
        return None
    ats, slug = cleaned.split(":", 1)
    ats = ats.strip().lower()
    slug = slug.strip()
    if ats not in ("greenhouse", "lever", "ashby") or not slug:
        logger.warning(
            "Unsupported ATS or empty slug in '%s' (supported: greenhouse, lever, ashby). Skipping.",
            target,
        )
        return None
    return ats, slug


def iso_from_epoch_ms(ms: int | float | None) -> str | None:
    if not ms:
        return None
    try:
        return dt.datetime.fromtimestamp(ms / 1000.0, tz=dt.timezone.utc).isoformat()
    except (ValueError, OSError, OverflowError):
        return None


# ---------------------------------------------------------------------------
# ATS Adapters
# ---------------------------------------------------------------------------
def fetch_greenhouse(slug: str) -> tuple[list[dict[str, Any]], str | None]:
    url = f"https://boards-api.greenhouse.io/v1/boards/{urllib.parse.quote(slug)}/jobs?content=true"
    data, status, err = http_get_json(url)
    if err or not isinstance(data, dict):
        return [], err or f"Unexpected Greenhouse payload (status={status})"

    jobs_raw = data.get("jobs", [])
    results: list[dict[str, Any]] = []
    for job in jobs_raw:
        depts = [d.get("name", "") for d in (job.get("departments") or []) if d.get("name")]
        department = ", ".join(depts) if depts else ""
        location = (job.get("location") or {}).get("name") or ""
        description = strip_html(job.get("content"))
        salary = extract_salary_from_text(description)
        results.append(
            {
                "ats": "greenhouse",
                "company_slug": slug,
                "job_id": str(job.get("id", "")),
                "title": job.get("title") or "",
                "department": department,
                "location": location,
                "employment_type": None,
                "published_at": job.get("updated_at") or job.get("first_published"),
                "salary_range": salary,
                "url": job.get("absolute_url") or "",
                "description": description,
            }
        )
    return results, None


def fetch_lever(slug: str) -> tuple[list[dict[str, Any]], str | None]:
    url = f"https://api.lever.co/v0/postings/{urllib.parse.quote(slug)}?mode=json"
    data, status, err = http_get_json(url)
    if err or not isinstance(data, list):
        return [], err or f"Unexpected Lever payload (status={status})"

    results: list[dict[str, Any]] = []
    for job in data:
        categories = job.get("categories") or {}
        dept_parts = [
            p for p in (categories.get("department"), categories.get("team")) if p
        ]
        department = " / ".join(dict.fromkeys(dept_parts))
        location = categories.get("location") or ""
        commitment = categories.get("commitment")

        # Assemble full plain text from description + lists + additional
        desc_parts = [job.get("descriptionPlain") or strip_html(job.get("description"))]
        for lst in job.get("lists") or []:
            if lst.get("text"):
                desc_parts.append(str(lst["text"]))
            if lst.get("content"):
                desc_parts.append(strip_html(lst["content"]))
        if job.get("additionalPlain"):
            desc_parts.append(str(job["additionalPlain"]))
        elif job.get("additional"):
            desc_parts.append(strip_html(job["additional"]))
        description = WHITESPACE_RE.sub(" ", " ".join(p for p in desc_parts if p)).strip()

        # Native Lever salaryRange or regex fallback
        salary = None
        sr = job.get("salaryRange")
        if isinstance(sr, dict) and (sr.get("min") or sr.get("max")):
            currency = sr.get("currency", "USD")
            interval = sr.get("interval", "")
            s_min = sr.get("min")
            s_max = sr.get("max")
            if s_min and s_max:
                salary = f"{currency} {s_min:,} - {s_max:,} {interval}".strip()
            elif s_min:
                salary = f"{currency} {s_min:,}+ {interval}".strip()
        if not salary:
            salary = extract_salary_from_text(description)

        results.append(
            {
                "ats": "lever",
                "company_slug": slug,
                "job_id": str(job.get("id", "")),
                "title": job.get("text") or "",
                "department": department,
                "location": location,
                "employment_type": commitment,
                "published_at": iso_from_epoch_ms(job.get("createdAt")),
                "salary_range": salary,
                "url": job.get("hostedUrl") or job.get("applyUrl") or "",
                "description": description,
            }
        )
    return results, None


def fetch_ashby(slug: str) -> tuple[list[dict[str, Any]], str | None]:
    url = (
        f"https://api.ashbyhq.com/posting-api/job-board/{urllib.parse.quote(slug)}"
        "?includeCompensation=true"
    )
    data, status, err = http_get_json(url)
    if err or not isinstance(data, dict):
        return [], err or f"Unexpected Ashby payload (status={status})"

    jobs_raw = data.get("jobs", [])
    results: list[dict[str, Any]] = []
    for job in jobs_raw:
        dept_parts = [p for p in (job.get("department"), job.get("team")) if p]
        department = " / ".join(dict.fromkeys(dept_parts))
        location = job.get("location") or ""
        if not location and isinstance(job.get("address"), dict):
            postal = job["address"].get("postalAddress") or {}
            loc_parts = [
                postal.get("addressLocality"),
                postal.get("addressRegion"),
                postal.get("addressCountry"),
            ]
            location = ", ".join(p for p in loc_parts if p)

        description = (
            WHITESPACE_RE.sub(" ", str(job.get("descriptionPlain"))).strip()
            if job.get("descriptionPlain")
            else strip_html(job.get("descriptionHtml"))
        )

        # Native Ashby compensation summary or regex fallback
        salary = None
        comp = job.get("compensation")
        if isinstance(comp, dict):
            salary = (
                comp.get("scrapeableCompensationSalarySummary")
                or comp.get("compensationTierSummary")
            )
        if not salary:
            salary = extract_salary_from_text(description)

        results.append(
            {
                "ats": "ashby",
                "company_slug": slug,
                "job_id": str(job.get("id", "")),
                "title": job.get("title") or "",
                "department": department,
                "location": location,
                "employment_type": job.get("employmentType"),
                "published_at": job.get("publishedAt"),
                "salary_range": salary,
                "url": job.get("jobUrl") or job.get("applyUrl") or "",
                "description": description,
            }
        )
    return results, None


ATS_FETCHERS = {
    "greenhouse": fetch_greenhouse,
    "lever": fetch_lever,
    "ashby": fetch_ashby,
}


# ---------------------------------------------------------------------------
# Core Collection & Enrichment Pipeline
# ---------------------------------------------------------------------------
def run_pipeline(actor_input: dict[str, Any]) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    companies: list[str] = actor_input.get("companies") or []
    keywords: list[str] = [
        k.strip().lower() for k in (actor_input.get("keywords") or []) if str(k).strip()
    ]
    detect_tech_stack: bool = bool(actor_input.get("detect_tech_stack", True))
    max_jobs_per_company: int = int(actor_input.get("max_jobs_per_company", 50) or 0)

    scraped_at = dt.datetime.now(tz=dt.timezone.utc).isoformat()
    all_records: list[dict[str, Any]] = []
    company_stats: list[dict[str, Any]] = []

    for target in companies:
        parsed = parse_target(str(target))
        if not parsed:
            company_stats.append(
                {
                    "target": target,
                    "status": "skipped_invalid_format",
                    "fetched": 0,
                    "matched": 0,
                }
            )
            continue

        ats, slug = parsed
        logger.info("Fetching %s:%s ...", ats, slug)
        raw_jobs, err = ATS_FETCHERS[ats](slug)
        if err:
            logger.warning("Skipping %s:%s -> %s", ats, slug, err)
            company_stats.append(
                {
                    "target": target,
                    "ats": ats,
                    "company_slug": slug,
                    "status": "error_skipped",
                    "error": err,
                    "fetched": 0,
                    "matched": 0,
                }
            )
            continue

        matched_count = 0
        for raw in raw_jobs:
            title = raw["title"]
            department = raw["department"]
            location = raw["location"]
            description = raw["description"]

            if keywords:
                haystack = f"{title} {department} {location} {description}".lower()
                if not any(kw in haystack for kw in keywords):
                    continue

            intent_signals = detect_hiring_intent(title, department, description)
            tech_stack = (
                detect_tech_stack_tags(title, description) if detect_tech_stack else []
            )
            snippet = (
                description[:280].rstrip() + "..."
                if len(description) > 280
                else description
            )

            record = {
                "ats": raw["ats"],
                "company_slug": raw["company_slug"],
                "job_id": raw["job_id"],
                "title": title,
                "department": department,
                "location": location,
                "employment_type": raw["employment_type"],
                "published_at": raw["published_at"],
                "salary_range": raw["salary_range"],
                "hiring_intent_signals": intent_signals,
                "tech_stack": tech_stack,
                "url": raw["url"],
                "description_snippet": snippet,
                "scraped_at": scraped_at,
            }
            all_records.append(record)
            matched_count += 1

            if max_jobs_per_company > 0 and matched_count >= max_jobs_per_company:
                break

        logger.info(
            "Completed %s:%s -> fetched=%d, emitted=%d",
            ats,
            slug,
            len(raw_jobs),
            matched_count,
        )
        company_stats.append(
            {
                "target": target,
                "ats": ats,
                "company_slug": slug,
                "status": "ok",
                "fetched": len(raw_jobs),
                "matched": matched_count,
            }
        )

    # Aggregate summary metrics
    intent_counts: dict[str, int] = {}
    tech_counts: dict[str, int] = {}
    for rec in all_records:
        for sig in rec["hiring_intent_signals"]:
            intent_counts[sig] = intent_counts.get(sig, 0) + 1
        for tech in rec["tech_stack"]:
            tech_counts[tech] = tech_counts.get(tech, 0) + 1

    summary = {
        "scraped_at": scraped_at,
        "total_targets": len(companies),
        "total_jobs_emitted": len(all_records),
        "company_stats": company_stats,
        "intent_signal_counts": dict(
            sorted(intent_counts.items(), key=lambda x: x[1], reverse=True)
        ),
        "top_tech_stack": dict(
            sorted(tech_counts.items(), key=lambda x: x[1], reverse=True)[:20]
        ),
    }
    return all_records, summary


# ---------------------------------------------------------------------------
# Entrypoints (Apify Cloud + Local / Demo CLI)
# ---------------------------------------------------------------------------
DEMO_COMPANIES = [
    "greenhouse:stripe",
    "greenhouse:anthropic",
    "lever:palantir",
    "ashby:openai",
]


async def run_apify_actor() -> None:
    assert Actor is not None
    async with Actor:
        actor_input = await Actor.get_input() or {}
        if not actor_input.get("companies"):
            actor_input["companies"] = DEMO_COMPANIES

        records, summary = run_pipeline(actor_input)
        if records:
            await Actor.push_data(records)
        await Actor.set_value("SUMMARY", summary)
        logger.info(
            "Actor finished. Pushed %d jobs to Apify Dataset.",
            len(records),
        )


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Multi-ATS Hiring Intent & Tech Stack Monitor (Greenhouse, Lever, Ashby)"
    )
    parser.add_argument(
        "--demo",
        action="store_true",
        help="Run a live demo against real public ATS boards and save to output_demo/sample_jobs.json",
    )
    parser.add_argument(
        "--input",
        type=str,
        default=None,
        help="Path to a local JSON input file matching .actor/input_schema.json",
    )
    parser.add_argument(
        "--output",
        type=str,
        default=None,
        help="Path to write output JSON dataset (default: output_demo/sample_jobs.json in --demo mode)",
    )
    parser.add_argument(
        "--max-jobs",
        type=int,
        default=None,
        help="Override max_jobs_per_company",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv if argv is not None else sys.argv[1:])

    # Use Apify SDK runtime when running on Apify platform or when SDK is installed and no CLI flags override
    is_apify_env = os.environ.get("APIFY_IS_AT_HOME") == "1"
    if (is_apify_env or (HAS_APIFY_SDK and not args.demo and not args.input and not args.output)):
        asyncio.run(run_apify_actor())
        return 0

    # Local / Demo execution mode (pure stdlib)
    if args.input:
        with open(args.input, "r", encoding="utf-8") as f:
            actor_input = json.load(f)
    else:
        actor_input = {
            "companies": DEMO_COMPANIES,
            "keywords": [],
            "detect_tech_stack": True,
            "max_jobs_per_company": 15 if args.demo else 50,
        }

    if args.max_jobs is not None:
        actor_input["max_jobs_per_company"] = args.max_jobs

    records, summary = run_pipeline(actor_input)

    project_root = Path(__file__).resolve().parent.parent
    if args.output:
        output_path = Path(args.output)
    elif args.demo:
        output_path = project_root / "output_demo" / "sample_jobs.json"
    else:
        output_path = project_root / "storage" / "datasets" / "default" / "items.json"

    output_path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "summary": summary,
        "items": records,
    }
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)

    logger.info("Saved %d job records to %s", len(records), output_path)
    logger.info("Intent Signal Summary: %s", json.dumps(summary["intent_signal_counts"]))
    logger.info("Top Tech Stack: %s", json.dumps(summary["top_tech_stack"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
