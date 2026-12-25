"""CLI entry point: python main.py postman.com supabase.com vapi.ai"""
import argparse
import json
import logging
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()  # before importing modules that read the environment

from groq import Groq
from playwright.sync_api import sync_playwright

from lead_agent.crawler import crawl
from lead_agent.extractor import extract
from lead_agent.search import add_linkedin_urls, founder_context

DEFAULT_DOMAINS = ["postman.com", "supabase.com", "vapi.ai"]
log = logging.getLogger("lead_agent")


def process(browser, client: Groq, domain: str) -> dict:
    record: dict = {"domain": domain, "status": "failed"}
    try:
        result = crawl(browser, domain)
        record["errors"] = result.errors
        record["pages_crawled"] = list(result.pages)
        if not any(result.pages.values()):
            record["errors"].append("No content retrieved; LLM call skipped")
            return record
        snippets, profiles = founder_context(domain.split(".")[0])
        if snippets:
            result.pages["SEARCH RESULTS"] = snippets
            result.linkedin_urls |= profiles
        intel, usage = extract(client, domain, result)
        add_linkedin_urls(intel.leadership, domain.split(".")[0])
        record.update(status="success", data=intel.model_dump(), usage=usage)
        log.info("%s: %s in / %s out tokens, $%s", domain, usage["input_tokens"],
                 usage["output_tokens"], usage["estimated_cost_usd"])
    except Exception as exc:  # one domain must never stop the batch
        log.error("%s failed: %s", domain, exc)
        record.setdefault("errors", []).append(f"{type(exc).__name__}: {exc}")
    return record


def main() -> None:
    parser = argparse.ArgumentParser(description="Autonomous lead enrichment agent")
    parser.add_argument("domains", nargs="*", default=DEFAULT_DOMAINS)
    parser.add_argument("-o", "--output", default="output.json")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    if not os.getenv("GROQ_API_KEY"):
        sys.exit("GROQ_API_KEY is missing. Copy .env.example to .env and add it.")

    client = Groq(max_retries=5, timeout=60)  # SDK backs off on 429 and 5xx
    records = []
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        for domain in args.domains:
            records.append(process(browser, client, domain))
            Path(args.output).write_text(json.dumps(records, indent=2), encoding="utf-8")
        browser.close()
    log.info("Saved %s", args.output)


if __name__ == "__main__":
    main()
