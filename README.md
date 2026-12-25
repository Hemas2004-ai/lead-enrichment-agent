# Lead Enrichment Agent

Takes company domains, crawls their public pages and writes structured intelligence to JSON.

## Setup (Python 3.10+)
    python -m venv .venv
    source .venv/bin/activate        # Windows: .venv\Scripts\activate
    pip install -r requirements.txt
    playwright install chromium
    cp .env.example .env             # Windows: copy .env.example .env

Add your `GROQ_API_KEY` to `.env`. `TAVILY_API_KEY` is optional.

## Run
    python main.py                               # the three test domains
    python main.py example.org -o result.json    # your own

## How it works
1. `crawler.py`: Playwright renders the homepage and up to 4 relevant subpages.
2. Scripts, styles, SVGs and navigation are stripped; pages become markdown, capped at 3,000 characters (6,000 for about, team and company pages).
3. `extractor.py`: Groq strict JSON Schema output, validated with Pydantic.
4. `search.py`: optional Tavily lookup for founders and missing LinkedIn URLs.

## Resilience and accuracy
- HTTP errors, timeouts and bot-check pages are recorded per URL.
- Each domain is isolated, and results are saved after each one.
- Emails come from page source, not the model. LinkedIn URLs from the model are kept only if found on the site.
- Token usage and estimated cost are logged per domain.

## Limitations
- The confidence score measures which fields were filled, not whether they are correct.
- Long pages are truncated to save tokens.
- Search matches need a manual check.
- Obfuscated emails are not decoded.
