"""Optional: find missing LinkedIn profiles with Tavily."""
import logging
import os

import requests

from .models import Person

log = logging.getLogger(__name__)


def add_linkedin_urls(people: list[Person], company: str, limit: int = 5) -> None:
    key = os.getenv("TAVILY_API_KEY")
    if not key:
        return
    for person in [p for p in people if not p.linkedin_url][:limit]:
        try:
            response = requests.post(
                "https://api.tavily.com/search",
                headers={"Authorization": f"Bearer {key}"},
                json={"query": f'"{person.name}" {company} LinkedIn',
                      "include_domains": ["linkedin.com"], "max_results": 5},
                timeout=20,
            )
            response.raise_for_status()
            for hit in response.json().get("results", []):
                text = f"{hit.get('title', '')} {hit.get('content', '')}".lower()
                # Require a profile URL that mentions both the person and the company.
                if ("linkedin.com/in/" in hit["url"] and person.name.lower() in text
                        and company.lower() in text):
                    person.linkedin_url = hit["url"]
                    break
        except (requests.RequestException, ValueError, KeyError) as exc:
            log.warning("Search failed for %s: %s", person.name, exc)


def founder_context(company: str) -> tuple[str, set[str]]:
    """Return search snippets about the founders, plus the LinkedIn URLs among them."""
    key = os.getenv("TAVILY_API_KEY")
    if not key:
        return "", set()
    try:
        response = requests.post(
            "https://api.tavily.com/search",
            headers={"Authorization": f"Bearer {key}"},
            json={"query": f"{company} company founders CEO CTO LinkedIn", "max_results": 5},
            timeout=20,
        )
        response.raise_for_status()
        hits = response.json().get("results", [])
        text = "\n".join(f"{h['url']}: {h.get('title', '')}. {h.get('content', '')[:600]}" for h in hits)
        return text, {h["url"] for h in hits if "linkedin.com/in/" in h["url"]}
    except (requests.RequestException, ValueError, KeyError) as exc:
        log.warning("Founder search failed for %s: %s", company, exc)
        return "", set()
