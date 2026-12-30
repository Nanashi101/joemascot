"""Real academic papers from free, open catalogues. Joe lists them himself, so none are made up."""
import json
import urllib.parse

import web


def openalex(topic):
    query = urllib.parse.urlencode({"search": topic[:300], "per-page": 6,
                                    "select": "title,publication_year,doi,id,cited_by_count,authorships,primary_location,open_access"})
    found = []
    for w in json.loads(web.get(f"https://api.openalex.org/works?{query}", None, 12))["results"]:
        place = ((w.get("primary_location") or {}).get("source") or {}).get("display_name") or ""
        found.append({"title": w.get("title") or "Untitled", "year": w.get("publication_year"), "place": place,
                      "authors": [a["author"]["display_name"] for a in w.get("authorships") or []],
                      "cited": w.get("cited_by_count") or 0, "url": w.get("doi") or w["id"],
                      "free": (w.get("open_access") or {}).get("oa_url") or ""})
    return found


def crossref(topic):
    query = urllib.parse.urlencode({"query": topic[:300], "rows": 6})
    found = []
    for w in json.loads(web.get(f"https://api.crossref.org/works?{query}", None, 12))["message"]["items"]:
        found.append({"title": (w.get("title") or ["Untitled"])[0], "year": (w.get("issued") or {}).get("date-parts", [[None]])[0][0],
                      "place": (w.get("container-title") or [""])[0],
                      "authors": [f"{a.get('given', '')} {a.get('family') or a.get('name', '')}".strip() for a in w.get("author", [])],
                      "cited": w.get("is-referenced-by-count") or 0, "url": "https://doi.org/" + w["DOI"], "free": ""})
    return found


def search(topic):
    """Papers from OpenAlex, or from Crossref if that doesn't answer."""
    try:
        return openalex(topic) or crossref(topic)
    except (OSError, KeyError, ValueError, TypeError):
        return crossref(topic)


def describe(papers):
    lines = []
    for i, p in enumerate(papers, 1):
        authors = ", ".join(p["authors"][:3]) + (" and others" if len(p["authors"]) > 3 else "")
        lines.append(f"[{i}] {p['title']}\n{authors or 'No author given'}, {p['year'] or 'no date'}"
                     + (f". {p['place']}" if p["place"] else "") + f". Cited {p['cited']} times"
                     + (". Free to read" if p["free"] else ""))
    return "\n\n".join(lines)
