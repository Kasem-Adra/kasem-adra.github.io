#!/usr/bin/env python3
"""Validate the generated public site: HTML metadata, crawlability, links and structured data."""

from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit
import hashlib
import json
from pypdf import PdfReader
import re
import sys
import xml.etree.ElementTree as ET

ROOT = Path("dist")
ORIGIN = "https://kasemadra.com"
HOST = "kasemadra.com"
LANGS = ("en", "ar", "fr")
ROUTES = (
    "/",
    "/about/",
    "/projects/",
    "/projects/local-assistant/",
    "/publications/",
    "/publications/aco-llm/",
    "/publications/aco-llm-results/",
    "/blog/",
    "/blog/checking-work/",
    "/blog/local-ai-agent-reliability/",
    "/archive/",
)
ERRORS = []


def fail(message):
    ERRORS.append(message)


class PageAudit(HTMLParser):
    def __init__(self, source):
        super().__init__(convert_charrefs=True)
        self.source = source
        self.html_attrs = {}
        self.meta = {}
        self.canonicals = []
        self.alternates = {}
        self.images = []
        self.local_refs = []
        self.jsonld = []
        self._jsonld_buffer = None
        self._title_depth = 0
        self.title_text = []
        self.heading_levels = []

    def handle_starttag(self, tag, attrs):
        names = [name for name, _ in attrs if name]
        duplicates = sorted({name for name in names if names.count(name) > 1})
        if duplicates:
            fail(f"{self.source}: duplicate HTML attributes on <{tag}>: {duplicates}")

        values = dict(attrs)
        if tag == "html":
            self.html_attrs = values

        if re.fullmatch(r"h[1-6]", tag):
            self.heading_levels.append(int(tag[1]))

        if tag == "title":
            self._title_depth += 1

        if tag == "meta":
            key = values.get("name") or values.get("property")
            if key:
                self.meta.setdefault(key.lower(), []).append(values.get("content"))

        if tag == "link":
            rel = set((values.get("rel") or "").lower().split())
            href = values.get("href")
            if "canonical" in rel:
                self.canonicals.append(href)
            if "alternate" in rel and values.get("hreflang"):
                lang = values["hreflang"].lower()
                if lang in self.alternates:
                    fail(f"{self.source}: duplicate hreflang={lang}")
                self.alternates[lang] = href
            if href:
                self.local_refs.append(href)

        if tag == "a" and values.get("href"):
            self.local_refs.append(values["href"])

        if tag in ("img", "source") and values.get("src"):
            self.local_refs.append(values["src"])

        if tag == "img":
            self.images.append(values)
            if "alt" not in values or not (values.get("alt") or "").strip():
                fail(f"{self.source}: image is missing meaningful alt text")

        if tag == "script":
            if values.get("src"):
                self.local_refs.append(values["src"])
            if (values.get("type") or "").lower() == "application/ld+json":
                self._jsonld_buffer = []

    def handle_endtag(self, tag):
        if tag == "title" and self._title_depth:
            self._title_depth -= 1
        if tag == "script" and self._jsonld_buffer is not None:
            raw = "".join(self._jsonld_buffer).strip()
            try:
                self.jsonld.append(json.loads(raw))
            except json.JSONDecodeError as exc:
                fail(f"{self.source}: invalid JSON-LD: {exc}")
            self._jsonld_buffer = None

    def handle_data(self, data):
        if self._title_depth:
            self.title_text.append(data)
        if self._jsonld_buffer is not None:
            self._jsonld_buffer.append(data)


def parse_page(path):
    source = path.read_text(encoding="utf-8")
    parser = PageAudit(path.as_posix())
    try:
        parser.feed(source)
        parser.close()
    except Exception as exc:
        fail(f"{path}: HTML parser failed: {exc}")
    return source, parser


def page_path(lang, route):
    return ROOT / lang / route.strip("/") / "index.html" if route != "/" else ROOT / lang / "index.html"


def flatten_schemas(parser):
    nodes = []
    for value in parser.jsonld:
        if isinstance(value, dict) and isinstance(value.get("@graph"), list):
            nodes.extend(value["@graph"])
        elif isinstance(value, dict):
            nodes.append(value)
    return nodes


def check_local_reference(reference, source):
    if not reference:
        return
    parts = urlsplit(reference)
    if parts.scheme and parts.scheme not in ("http", "https"):
        return
    if parts.netloc and parts.netloc.lower() not in (HOST, "www." + HOST):
        return
    if not parts.path:
        return
    path = unquote(parts.path)
    if not path.startswith("/"):
        return
    target = ROOT / path.lstrip("/")
    if path.endswith("/") or target.is_dir() or (not target.exists() and not target.suffix):
        target = target / "index.html"
    if not target.is_file():
        fail(f"{source}: broken local URL {reference} (expected {target})")


def check_common_metadata(path, parser):
    source = path.as_posix()
    if len(parser.canonicals) != 1 or not parser.canonicals[0]:
        fail(f"{source}: expected exactly one canonical link")

    robots = parser.meta.get("robots", [])
    if len(robots) != 1 or robots[0] != "index,follow":
        fail(f"{source}: public page must have one robots=index,follow directive")

    descriptions = parser.meta.get("description", [])
    if len(descriptions) != 1 or not (descriptions[0] or "").strip():
        fail(f"{source}: missing or duplicate meta description")

    og_images = parser.meta.get("og:image", [])
    if len(og_images) != 1 or not og_images[0]:
        fail(f"{source}: expected exactly one Open Graph image")
    elif "<" in og_images[0] or ">" in og_images[0]:
        fail(f"{source}: malformed og:image content attribute: {og_images[0]}")

    twitter_cards = parser.meta.get("twitter:card", [])
    if len(twitter_cards) != 1 or twitter_cards[0] != "summary_large_image":
        fail(f"{source}: expected one valid Twitter summary_large_image card")

    required_social = (
        "og:title", "og:description", "og:url", "og:type", "og:locale",
        "og:image:alt", "twitter:title", "twitter:description",
        "twitter:image", "twitter:image:alt",
    )
    for key in required_social:
        values = parser.meta.get(key, [])
        if len(values) != 1 or not (values[0] or "").strip():
            fail(f"{source}: expected exactly one non-empty {key} metadata value")

    if parser.meta.get("og:url") != parser.canonicals:
        fail(f"{source}: og:url must match the canonical URL")
    if parser.meta.get("twitter:title") != parser.meta.get("og:title"):
        fail(f"{source}: Twitter and Open Graph titles must match")
    if parser.meta.get("twitter:description") != parser.meta.get("og:description"):
        fail(f"{source}: Twitter and Open Graph descriptions must match")
    if parser.meta.get("twitter:image") != parser.meta.get("og:image"):
        fail(f"{source}: Twitter and Open Graph images must match")

    if not parser.title_text or not "".join(parser.title_text).strip():
        fail(f"{source}: missing page title")

    if not parser.jsonld:
        fail(f"{source}: missing JSON-LD structured data")

    for reference in parser.local_refs:
        check_local_reference(reference, source)

    for key in ("og:image", "twitter:image"):
        for reference in parser.meta.get(key, []):
            check_local_reference(reference, source)


def check_localized_page(lang, route):
    path = page_path(lang, route)
    if not path.is_file():
        fail(f"Missing localized page: {path}")
        return None

    source, parser = parse_page(path)
    check_common_metadata(path, parser)

    for previous, current in zip(parser.heading_levels, parser.heading_levels[1:]):
        if current > previous + 1:
            fail(f"{path}: heading hierarchy skips from H{previous} to H{current}")
            break

    if route == "/about/":
        writing_section = re.search(r'<section\b[^>]*id="writing-profile"[^>]*>(.*?)</section>', source, flags=re.S)
        if (
            not writing_section
            or f'href="/{lang}/blog/local-ai-agent-reliability/"' not in writing_section.group(1)
            or f'href="/{lang}/blog/"' not in writing_section.group(1)
        ):
            fail(f"{path}: biography writing section must link to the featured article and writing index")

    title_text = "".join(parser.title_text).strip()
    title_limits = {
        ("en", "/publications/aco-llm/"): 60,
        ("fr", "/about/"): 60,
        ("fr", "/blog/local-ai-agent-reliability/"): 60,
        ("fr", "/publications/aco-llm-results/"): 60,
    }
    limit = title_limits.get((lang, route))
    if limit and len(title_text) > limit:
        fail(f"{path}: title is {len(title_text)} characters; expected at most {limit}: {title_text}")

    expected_canonical = ORIGIN + f"/{lang}" + route
    if parser.canonicals != [expected_canonical]:
        fail(f"{path}: canonical should be {expected_canonical}, got {parser.canonicals}")

    expected_alternates = {
        other: ORIGIN + f"/{other}" + route for other in LANGS
    }
    expected_alternates["x-default"] = ORIGIN + "/"
    if parser.alternates != expected_alternates:
        fail(f"{path}: incorrect hreflang set: {parser.alternates}")

    html_lang = (parser.html_attrs.get("lang") or "").lower()
    if html_lang != lang:
        fail(f"{path}: html lang should be {lang}, got {html_lang!r}")
    direction = parser.html_attrs.get("dir")
    if lang == "ar" and direction != "rtl":
        fail(f"{path}: Arabic document must use dir=rtl")
    if lang != "ar" and direction not in (None, "ltr"):
        fail(f"{path}: non-Arabic document must use left-to-right direction")

    if re.search(r'<meta\s+name=["\']robots["\']\s+content=["\'][^"\']*noindex', source, re.I):
        fail(f"{path}: indexable page contains noindex")

    # Every localized page must use the same six-item primary navigation.
    header_match = re.search(r"<header\b.*?</header>", source, flags=re.I | re.S)
    if header_match is None:
        fail(f"{path}: missing site header")
    else:
        header = header_match.group(0)
        nav_match = re.search(r"<nav\b[^>]*>(.*?)</nav>", header, flags=re.I | re.S)
        if nav_match is None:
            fail(f"{path}: missing primary navigation")
        else:
            nav_links = re.findall(r'<a\b[^>]*href="([^"]+)"[^>]*>', nav_match.group(1), flags=re.I | re.S)
            expected_nav = [
                f"/{lang}/",
                f"/{lang}/projects/",
                f"/{lang}/publications/",
                f"/{lang}/blog/",
                f"/{lang}/about/",
                f"/{lang}/archive/",
            ]
            nav_hrefs = nav_links
            if nav_hrefs != expected_nav:
                fail(f"{path}: primary navigation should contain all six links in order; found {nav_hrefs}")
            expected_labels = {
                "en": ["Home", "Projects", "Research", "Blog", "About", "Research archive"],
                "ar": ["الرئيسية", "المشاريع", "الأبحاث", "المدونة", "عني", "الأرشيف البحثي"],
                "fr": ["Accueil", "Projets", "Recherche", "Blog", "À propos", "Archives de recherche"],
            }[lang]
            nav_labels = [
                re.sub(r"<[^>]+>", "", label).strip()
                for label in re.findall(r'<a\b[^>]*href="[^"]+"[^>]*>(.*?)</a>', nav_match.group(1), flags=re.I | re.S)
            ]
            if nav_labels != expected_labels:
                fail(f"{path}: primary navigation labels are inconsistent: {nav_labels}")
            active_hrefs = re.findall(r'<a\b(?=[^>]*aria-current="page")[^>]*href="([^"]+)"', nav_match.group(1), flags=re.I | re.S)
            expected_active = (
                f"/{lang}/" if route == "/" else
                f"/{lang}/projects/" if route.startswith("/projects/") else
                f"/{lang}/publications/" if route.startswith("/publications/") else
                f"/{lang}/blog/" if route.startswith("/blog/") else
                f"/{lang}/about/" if route == "/about/" else
                f"/{lang}/archive/" if route == "/archive/" else None
            )
            if active_hrefs != ([expected_active] if expected_active else []):
                fail(f"{path}: incorrect active navigation item; expected {expected_active}, found {active_hrefs}")

        controls_match = re.search(r'<div class="header-controls">(.*?)</div></header>', header, flags=re.I | re.S)
        if controls_match is None:
            fail(f"{path}: missing header controls")
        else:
            controls = controls_match.group(1)
            for other in LANGS:
                if f'href="/{other}{route}"' not in controls:
                    fail(f"{path}: missing {other.upper()} language switcher")
            if 'class="theme-toggle"' not in controls:
                fail(f"{path}: missing theme toggle control")
        if '<script defer src="/theme.js"></script>' not in source:
            fail(f"{path}: theme controller must be deferred to avoid blocking HTML parsing")

    expected_og_type = (
        "profile" if route == "/about/" else
        "article" if (route.startswith("/blog/") and route != "/blog/") or route in (
            "/publications/aco-llm/", "/publications/aco-llm-results/"
        ) else
        "website"
    )
    if parser.meta.get("og:type") != [expected_og_type]:
        fail(f"{path}: expected og:type={expected_og_type}")

    nodes = flatten_schemas(parser)
    breadcrumb = next((node for node in nodes if node.get("@type") == "BreadcrumbList"), None)
    if breadcrumb is None or not breadcrumb.get("itemListElement"):
        fail(f"{path}: missing BreadcrumbList structured data")
    elif [item.get("position") for item in breadcrumb["itemListElement"]] != list(range(1, len(breadcrumb["itemListElement"]) + 1)):
        fail(f"{path}: BreadcrumbList positions are not sequential")

    return source, parser


def main():
    if not ROOT.is_dir():
        fail("dist/ does not exist; run python3 build.py with SITE_PUBLIC=1 first")
        return

    # Audit every emitted HTML page, including root-level English aliases.
    html_files = sorted(ROOT.rglob("*.html"))
    if not html_files:
        fail("No HTML pages were generated")
    for path in html_files:
        _, parser = parse_page(path)
        check_common_metadata(path, parser)
        robots = parser.meta.get("robots", [])
        if len(robots) != 1 or robots[0] != "index,follow":
            fail(f"{path}: expected one explicit robots=index,follow directive")

    # All three language versions must have the complete, connected route set.
    for lang in LANGS:
        localized = sorted((ROOT / lang).rglob("index.html"))
        if len(localized) != len(ROUTES):
            fail(f"{lang}: expected {len(ROUTES)} localized pages, found {len(localized)}")
        for route in ROUTES:
            check_localized_page(lang, route)

    # Google Scholar: each English abstract must point to a PDF in the same directory.
    scholar_records = (
        (
            "/publications/aco-llm/",
            "Adaptive Cognitive Orchestration for Resource-Constrained Local Language Models (ACO-LLM): A Contract-Driven Research Protocol with Formal Guarantees and Reference Implementation",
            "2026/11/24",
            "10.5281/zenodo.24488951",
            "/en/publications/aco-llm/aco-llm-v1.7.pdf",
        ),
        (
            "/publications/aco-llm-results/",
            "Adaptive Cognitive Orchestration for Local Language Models: A Held-Out Evaluation of Structural Verification and Repair",
            "2026/11/26",
            "10.5281/zenodo.24549236",
            "/en/publications/aco-llm-results/aco-llm-results.pdf",
        ),
    )
    for route, title, publication_date, doi, pdf_path in scholar_records:
        english_page = page_path("en", route)
        _, parser = parse_page(english_page)
        expected_metadata = {
            "citation_title": title,
            "citation_author": "Kasem Adra",
            "citation_publication_date": publication_date,
            "citation_doi": doi,
            "citation_pdf_url": ORIGIN + pdf_path,
        }
        for key, expected in expected_metadata.items():
            if parser.meta.get(key) != [expected]:
                fail(f"{english_page}: Google Scholar metadata {key} should be {expected!r}, found {parser.meta.get(key)}")
        pdf_file = ROOT / pdf_path.lstrip("/")
        if pdf_file.parent != english_page.parent:
            fail(f"{english_page}: citation PDF must be in the same directory as its abstract page")
        if not pdf_file.is_file():
            fail(f"{english_page}: citation PDF is missing: {pdf_file}")
        elif not pdf_file.read_bytes().startswith(b"%PDF-"):
            fail(f"{english_page}: citation PDF does not have a valid PDF header")
        elif doi == "10.5281/zenodo.24549236":
            try:
                reader = PdfReader(str(pdf_file))
                pdf_text = "\n".join(page.extract_text() or "" for page in reader.pages)
                required_pdf_text = (
                    "Abstract",
                    "20.83",
                    "18.23",
                    "23.44",
                    "363/384",
                    "1,192/1,344",
                    "References",
                    "10.5281/zenodo.24488951",
                )
                for term in required_pdf_text:
                    if term not in pdf_text:
                        fail(f"{english_page}: revised results PDF is missing required manuscript text {term!r}")
                if pdf_text.rfind("References") < pdf_text.rfind("Reproducibility and availability"):
                    fail(f"{english_page}: PDF References must appear after the manuscript body")
                if "[1]" not in pdf_text:
                    fail(f"{english_page}: PDF must include a numbered in-text citation to reference [1]")
            except Exception as exc:
                fail(f"{english_page}: could not extract revised results PDF text: {exc}")
        for lang in ("ar", "fr"):
            localized_page = page_path(lang, route)
            _, localized_parser = parse_page(localized_page)
            if any(key.startswith("citation_") for key in localized_parser.meta):
                fail(f"{localized_page}: translated page must not duplicate English Google Scholar citation metadata")
        alias_page = ROOT / route.strip("/") / "index.html"
        if alias_page.is_file():
            _, alias_parser = parse_page(alias_page)
            if any(key.startswith("citation_") for key in alias_parser.meta):
                fail(f"{alias_page}: English alias must not duplicate canonical Google Scholar citation metadata")


    # Mobile layout: articles and wide research tables must remain contained and scrollable.
    stylesheet = ROOT / "style.css"
    if not stylesheet.is_file():
        fail("Missing site stylesheet")
    else:
        css_source = stylesheet.read_text(encoding="utf-8")
        for selector in (".article-table", ".results-table"):
            if selector not in css_source:
                fail(f"Missing responsive table rule: {selector}")
        for required in (
            "overflow-x:auto",
            "overscroll-behavior-inline:contain",
            "-webkit-overflow-scrolling:touch",
            "@media(max-width:640px)",
            ".article-content pre",
            "overflow-wrap:anywhere",
        ):
            if required not in css_source:
                fail(f"Mobile layout stylesheet is missing {required!r}")

    # Collection pages must contain useful, language-specific introductions.
    for lang in ("en", "ar", "fr"):
        for route in ("/projects/", "/publications/", "/blog/"):
            collection_file = ROOT / lang / route.strip("/") / "index.html"
            if not collection_file.is_file():
                fail(f"Missing collection page: {collection_file}")
                continue
            collection_html = collection_file.read_text(encoding="utf-8")
            if 'class="collection-intro"' not in collection_html:
                fail(f"{collection_file}: missing substantive collection introduction")
            if collection_html.count('class="collection-intro"') != 1:
                fail(f"{collection_file}: collection introduction must appear exactly once")

    # Root language selector and its author/site entity graph.
    root_path = ROOT / "index.html"
    if root_path.is_file():
        _, root_parser = parse_page(root_path)
        check_common_metadata(root_path, root_parser)

        # The root language selector is also the primary branded search result.
        expected_root_title = "Kasem Adra | Language Selection"
        expected_root_description = (
            "Choose English, Arabic or French to explore Kasem Adra’s research "
            "publications, projects, biography and writing."
        )
        if "".join(root_parser.title_text).strip() != expected_root_title:
            fail(f"Root page title should be {expected_root_title!r}")
        for key, expected in (
            ("description", expected_root_description),
            ("og:title", expected_root_title),
            ("og:description", expected_root_description),
            ("twitter:title", expected_root_title),
            ("twitter:description", expected_root_description),
            ("twitter:image", ORIGIN + "/assets/kasem-adra-portrait.jpg"),
        ):
            if root_parser.meta.get(key) != [expected]:
                fail(f"Root page {key} metadata is inconsistent: {root_parser.meta.get(key)}")

        if root_parser.canonicals != [ORIGIN + "/"]:
            fail("Root language selector must canonicalize to https://kasemadra.com/")
        expected_root_alternates = {
            "en": ORIGIN + "/en/",
            "ar": ORIGIN + "/ar/",
            "fr": ORIGIN + "/fr/",
            "x-default": ORIGIN + "/",
        }
        if root_parser.alternates != expected_root_alternates:
            fail(f"Root language selector has incorrect hreflang links: {root_parser.alternates}")
        root_nodes = flatten_schemas(root_parser)
        website = next((x for x in root_nodes if x.get("@type") == "WebSite" and x.get("name") == "Kasem Adra"), None)
        if website is None:
            fail("Root page is missing the WebSite entity")
        elif website.get("description") != expected_root_description:
            fail("Root WebSite description does not match the search snippet")

        webpage = next((x for x in root_nodes if x.get("@type") == "WebPage" and x.get("@id") == ORIGIN + "/#webpage"), None)
        if webpage is None:
            fail("Root page is missing its connected WebPage entity")
        elif webpage.get("name") != expected_root_title or webpage.get("description") != expected_root_description:
            fail("Root WebPage name/description do not match the search metadata")

        person = next((x for x in root_nodes if x.get("@type") == "Person" and x.get("@id") == ORIGIN + "/#person"), None)
        if person is None:
            fail("Root page is missing the connected Person entity")
        else:
            same_as = person.get("sameAs", [])
            for identifier in (
                "https://orcid.org/0009-0004-7615-4978",
                "https://github.com/Kasem-Adra",
                "https://www.linkedin.com/in/kasem-adra/",
            ):
                if identifier not in same_as:
                    fail(f"Person entity is missing sameAs identifier: {identifier}")
            for identifier in (
                "https://qassem.net/",
                "https://x.com/QassemAdra",
                "https://www.facebook.com/Qassem",
                "https://www.instagram.com/qassemadra/",
                "https://www.threads.com/@qassemadra",
            ):
                if identifier in same_as:
                    fail(f"Person entity must not treat a company or personal social account as an author identity: {identifier}")
            if person.get("affiliation") is not None:
                fail("Personal Person entity must not declare a company affiliation")
            if any(node.get("@type") == "Organization" for node in root_nodes):
                fail("Personal website must not publish a QassemAi Organization entity")
            if "قاسم عدرا" not in person.get("alternateName", []):
                fail("Person entity is missing the Arabic alternate name")
            if "Qassem Adra" not in person.get("alternateName", []):
                fail("Person entity is missing the documented alternate Latin transliteration")
            if person.get("name") != "Kasem Adra":
                fail("Person entity must use Kasem Adra as the canonical name")
        for lang in LANGS:
            profile = page_path(lang, "/about/").read_text(encoding="utf-8")
            if "QassemAi" in profile or "qassem.net" in profile.lower():
                fail(f"{lang}: personal profile must not mention or link to the separate QASSEM company")
            for forbidden_link in (
                "https://qassem.net/",
                "https://x.com/QassemAdra",
                "https://www.facebook.com/Qassem",
                "https://www.instagram.com/qassemadra/",
                "https://www.threads.com/@qassemadra",
            ):
                if f"href=\"{forbidden_link}\"" in profile:
                    fail(f"{lang}: personal social account or separate company domain must not appear as a personal profile link: {forbidden_link}")
        if website is not None and website.get("alternateName") != ["قاسم عدرا"]:
            fail("WebSite entity must use the canonical site name and Arabic alternate name only")

    # Retired personal-design note must not be generated or linked anywhere.
    retired_route = "/blog/arabic-calligraphy/"
    for lang in LANGS:
        retired_page = ROOT / lang / "blog" / "arabic-calligraphy" / "index.html"
        if retired_page.exists():
            fail(f"{lang}: retired calligraphy article must not be generated")
    for html_path in ROOT.rglob("*.html"):
        html = html_path.read_text(encoding="utf-8")
        if retired_route in html:
            fail(f"{html_path}: retired calligraphy article is still linked")
    sitemap_file = ROOT / "sitemap.xml"
    if sitemap_file.exists() and retired_route in sitemap_file.read_text(encoding="utf-8"):
        fail("Sitemap must not contain the retired calligraphy article")

    # The personal site must remain independent of the separate QASSEM company brand.
    for html_path in ROOT.rglob("*.html"):
        html = html_path.read_text(encoding="utf-8")
        for forbidden in ("QassemAi", "Qassem projects", "https://qassem.net", "https://github.com/QassemAi", "#qassem-ai"):
            if forbidden.lower() in html.lower():
                fail(f"{html_path}: personal website contains forbidden company identity reference: {forbidden}")

    # Encyclopedic profile, research archive and featured article.
    membership_text = {
        "en": "Member of the National Association for Artificial Intelligence (ANIA) in France.",
        "ar": "عضو في الجمعية الوطنية للذكاء الاصطناعي (ANIA) في فرنسا.",
        "fr": "Membre de l’Association nationale de l’intelligence artificielle (ANIA) en France.",
    }
    for lang in LANGS:
        about = page_path(lang, "/about/").read_text(encoding="utf-8")
        if membership_text[lang] not in about:
            fail(f"{lang}: About page must use the approved concise ANIA membership wording")
        if "Early Onboarder" in about or "25/11/2026" in about:
            fail(f"{lang}: About page must not add a membership category or date")
        about_nodes = flatten_schemas(parse_page(page_path(lang, "/about/"))[1])
        profile_schema = next((x for x in about_nodes if x.get("@type") == "ProfilePage" and x.get("mainEntity", {}).get("@id") == ORIGIN + "/#person"), None)
        if profile_schema is None:
            fail(f"{lang}: missing connected ProfilePage schema")
        profile_person = next((x for x in about_nodes if x.get("@type") == "Person" and x.get("@id") == ORIGIN + "/#person"), None)
        if profile_person is None:
            fail(f"{lang}: ProfilePage graph is missing its referenced canonical Person entity")
        else:
            if profile_person.get("name") != "Kasem Adra":
                fail(f"{lang}: Person entity must use the canonical author name")
            for identifier in (
                "https://orcid.org/0009-0004-7615-4978",
                "https://github.com/Kasem-Adra",
                "https://www.linkedin.com/in/kasem-adra/",
            ):
                if identifier not in profile_person.get("sameAs", []):
                    fail(f"{lang}: Person entity in ProfilePage graph is missing sameAs identifier {identifier}")
            for identifier in (
                "https://qassem.net/",
                "https://x.com/QassemAdra",
                "https://www.facebook.com/Qassem",
                "https://www.instagram.com/qassemadra/",
                "https://www.threads.com/@qassemadra",
            ):
                if identifier in profile_person.get("sameAs", []):
                    fail(f"{lang}: Person entity must not include a personal social account or separate company domain in sameAs: {identifier}")
            if "https://github.com/QassemAi" in profile_person.get("sameAs", []):
                fail(f"{lang}: QassemAi organization must not be listed as a Person sameAs URL")
            if profile_person.get("affiliation") is not None:
                fail(f"{lang}: Person entity must not declare a company affiliation")
            if any(x.get("@type") == "Organization" for x in about_nodes):
                fail(f"{lang}: personal ProfilePage must not include a QassemAi Organization entity")
            if len(profile_person.get("subjectOf", [])) != 2:
                fail(f"{lang}: Person entity in ProfilePage graph must link both ACO-LLM scholarly records")
        for section_id in ("profile-facts", "biography", "research-profile", "projects-profile", "writing-profile", "identifiers"):
            if f'id="{section_id}"' not in about:
                fail(f"{lang}: missing encyclopedic profile section {section_id}")
        if f'href="/{lang}/blog/local-ai-agent-reliability/"' not in about:
            fail(f"{lang}: biography writing section is missing its featured article")
        featured_labels = {
            "en": "Can We Trust a Local AI Assistant?",
            "ar": "هل يمكن الوثوق بمساعد ذكاء اصطناعي محلي؟",
            "fr": "Peut-on faire confiance à un assistant IA local ?",
        }
        writing_headings = {"en": "Writing", "ar": "الكتابات", "fr": "Écrits"}
        writing_section = re.search(
            re.escape(f'<h2>{writing_headings[lang]}</h2>') + r"(.*?)(?=<h2\b|</section>)",
            about, flags=re.S
        )
        if not writing_section or featured_labels[lang] not in writing_section.group(1):
            fail(f"{lang}: biography writing section is empty or missing its featured article")
        if f'href="/{lang}/blog/"' not in about:
            fail(f"{lang}: biography writing section is missing the writing index")
        blog_path = page_path(lang, "/blog/")
        blog_parser = parse_page(blog_path)[1]
        blog_descriptions = blog_parser.meta.get("description", [])
        if len(blog_descriptions) != 1:
            fail(f"{lang}: writing index must have exactly one SEO description")
        elif any(term in blog_descriptions[0].lower() for term in ("calligraphy", "calligraphie", "design", "الخط العربي", "التصميم")):
            fail(f"{lang}: writing index SEO description refers to the retired calligraphy/design topic")
        if 'class="profile-toc"' not in about or 'class="profile-infobox"' not in about:
            fail(f"{lang}: missing profile table of contents or infobox")
        if 'href="/' + lang + '/archive/"' not in about:
            fail(f"{lang}: profile does not link to the research archive")
        if "baniyas-revolution-2010-2025" in about.lower():
            fail(f"{lang}: forbidden Baniyas chronology link found in profile")

        archive_path = page_path(lang, "/archive/")
        archive = archive_path.read_text(encoding="utf-8")
        archive_nodes = flatten_schemas(parse_page(archive_path)[1])
        if not any(x.get("@type") == "CollectionPage" for x in archive_nodes):
            fail(f"{lang}: research archive is missing CollectionPage schema")
        if "ACO-LLM" not in archive:
            fail(f"{lang}: research archive is missing ACO-LLM records")
        if "baniyas-revolution-2010-2025" in archive.lower():
            fail(f"{lang}: Baniyas chronology must not appear in the research archive")
        if (ROOT / lang / "archive" / "baniyas-revolution-2010-2025" / "index.html").exists():
            fail(f"{lang}: forbidden Baniyas historical archive page was generated")

        for route in ("/", "/projects/", "/publications/", "/blog/"):
            path = page_path(lang, route)
            html = path.read_text(encoding="utf-8")
            if f'href="/{lang}/archive/"' not in html:
                fail(f"{lang} {route}: research archive is not internally linked")

        note_path = page_path(lang, "/blog/checking-work/")
        note = note_path.read_text(encoding="utf-8")
        note_text = re.sub(r"<[^>]+>", " ", note)
        if len(note_text.split()) < 300:
            fail(f"{lang}: verification guide is too short to serve as a substantive article")
        note_nodes = flatten_schemas(parse_page(note_path)[1])
        note_schema = next((node for node in note_nodes if node.get("@type") == "BlogPosting"), None)
        if note_schema is None:
            fail(f"{lang}: verification guide is missing BlogPosting structured data")
        else:
            if note_schema.get("dateModified") != "2026-11-27":
                fail(f"{lang}: verification guide has an incorrect modification date")
            if len(note_schema.get("citation", [])) != 2:
                fail(f"{lang}: verification guide must cite the ACO-LLM protocol and results")

        project_page = page_path(lang, "/projects/local-assistant/").read_text(encoding="utf-8")
        for term in ("gemma4:12b-it-qat", "Whisper", "Edge TTS"):
            if term not in project_page:
                fail(f"{lang}: local assistant page is missing the documented component {term}")
        if not any(term in project_page.lower() for term in ("not be described as fully offline", "لا يصح وصف مسار الصوت بالكامل", "ne faut pas décrire l’ensemble du parcours vocal")):
            fail(f"{lang}: local assistant page must disclose the external speech-synthesis path")

        protocol_page = page_path(lang, "/publications/aco-llm/").read_text(encoding="utf-8")
        plain_language_labels = {
            "en": "In plain language", "ar": "بعبارة مبسطة", "fr": "En termes simples"
        }
        if plain_language_labels[lang] not in protocol_page:
            fail(f"{lang}: protocol page is missing a plain-language summary")

        results_page = page_path(lang, "/publications/aco-llm-results/").read_text(encoding="utf-8")
        results_summary_labels = {
            "en": "In plain terms", "ar": "بعبارة مبسطة", "fr": "En termes simples"
        }
        if results_summary_labels[lang] not in results_page:
            fail(f"{lang}: results page is missing a plain-language summary")
        abstract_labels = {"en": "Abstract", "ar": "الملخص", "fr": "Résumé"}
        abstract_openings = {
            "en": "We evaluated Adaptive Cognitive Orchestration",
            "ar": "قيّمنا منهجية Adaptive Cognitive Orchestration",
            "fr": "Nous avons évalué Adaptive Cognitive Orchestration",
        }
        if abstract_labels[lang] not in results_page or abstract_openings[lang] not in results_page:
            fail(f"{lang}: results page is missing the formal research abstract")
        rate_clarity = {
            "en": ("62.05%", "88.69%", "+26.64", "+20.83"),
            "ar": ("62.05%", "88.69%", "+26.64", "+20.83"),
            "fr": ("62,05 %", "88,69 %", "+26,64", "+20,83"),
        }[lang]
        if not all(value in results_page for value in rate_clarity):
            fail(f"{lang}: results page must explicitly distinguish raw pooled rates from the equal-task-weighted primary estimate")

        featured_path = page_path(lang, "/blog/local-ai-agent-reliability/")
        featured = featured_path.read_text(encoding="utf-8")
        article_titles = {
            "en": "Can We Trust a Local AI Assistant?",
            "ar": "هل يمكن الوثوق بمساعد ذكاء اصطناعي محلي؟",
            "fr": "Peut-on faire confiance à un assistant IA local ?",
        }
        if article_titles[lang] not in featured:
            fail(f"{lang}: missing localized featured article title")
        if "20.83" not in featured and "20,83" not in featured:
            fail(f"{lang}: missing primary evaluation estimate")
        if "8,064" not in featured and "8 064" not in featured:
            fail(f"{lang}: missing episode count")
        if not any(term in featured.lower() for term in ("not been peer reviewed", "غير محكّمة", "non évaluée par les pairs")):
            fail(f"{lang}: missing explicit preprint status")

        article_urls = (
            "https://doi.org/10.5281/zenodo.24488951",
            "https://doi.org/10.5281/zenodo.24549236",
            "https://deepmind.google/models/gemma/gemma-4/",
            "https://ollama.com/library/gemma4:12b-it-qat",
            "https://doi.org/10.6028/NIST.AI.600-1",
            "https://genai.owasp.org/resource/owasp-top-10-for-agentic-applications-for-2026/",
            "https://arxiv.org/abs/2210.03629",
            "https://arxiv.org/abs/2303.11366",
            "https://arxiv.org/abs/2308.03688",
            "https://arxiv.org/abs/2406.12045",
            "https://arxiv.org/abs/2406.13352",
        )
        for url in article_urls:
            if url not in featured:
                fail(f"{lang}: missing featured article reference {url}")

        article_nodes = flatten_schemas(parse_page(featured_path)[1])
        article_node = next((x for x in article_nodes if x.get("@type") == "BlogPosting"), None)
        if article_node is None:
            fail(f"{lang}: missing BlogPosting structured data")
        else:
            if len(article_node.get("citation", [])) != 11:
                fail(f"{lang}: expected 11 structured article citations")
            if article_node.get("datePublished") != "2026-11-27":
                fail(f"{lang}: incorrect article publication date")
            if article_node.get("image") != ORIGIN + "/assets/local-ai-agent-reliability-hero.webp":
                fail(f"{lang}: incorrect featured article structured image")

        if featured.count('property="og:image"') != 1:
            fail(f"{lang}: featured article must have exactly one Open Graph image")
        toc_ids = set(re.findall(r'href="#(section-[0-9]+)"', featured))
        heading_ids = set(re.findall(r'id="(section-[0-9]+)"', featured))
        if not toc_ids or toc_ids != heading_ids:
            fail(f"{lang}: broken featured article table of contents")
        if 'name="robots" content="noindex"' in featured:
            fail(f"{lang}: featured article is marked noindex")
        blog_index = page_path(lang, "/blog/").read_text(encoding="utf-8")
        if f'href="/{lang}/blog/local-ai-agent-reliability/"' not in blog_index:
            fail(f"{lang}: featured article is not linked from the blog index")
        for route in ("/publications/aco-llm/", "/publications/aco-llm-results/"):
            if "local-ai-agent-reliability" not in page_path(lang, route).read_text(encoding="utf-8"):
                fail(f"{lang} {route}: missing cross-link to the featured article")

    # The article hero must be the expected WebP asset, not a missing or corrupted image.
    hero = ROOT / "assets" / "local-ai-agent-reliability-hero.webp"
    if not hero.is_file():
        fail("Missing generated featured-article hero image")
    else:
        hero_bytes = hero.read_bytes()
        if hero_bytes[:4] != b"RIFF" or hero_bytes[8:12] != b"WEBP":
            fail("Featured-article hero is not a valid WebP")
        expected_hash = "02e985665e63a3988c01ddfbfb64f546134c958898962cd9a8d9462518e1929b"
        if hashlib.sha256(hero_bytes).hexdigest() != expected_hash:
            fail("Featured-article hero image hash mismatch")

    # Robots and XML sitemap must expose exactly the intended 34 canonical URLs.
    robots_path = ROOT / "robots.txt"
    if not robots_path.is_file():
        fail("Missing robots.txt")
    else:
        robots = robots_path.read_text(encoding="utf-8")
        if "User-agent: *" not in robots or "Allow: /" not in robots or f"Sitemap: {ORIGIN}/sitemap.xml" not in robots:
            fail("robots.txt must allow crawling and point to the XML sitemap")
        if "Disallow: /" in robots:
            fail("Public robots.txt must not disallow the entire site")

    sitemap_path = ROOT / "sitemap.xml"
    if not sitemap_path.is_file():
        fail("Missing sitemap.xml")
    else:
        ns = {
            "sm": "http://www.sitemaps.org/schemas/sitemap/0.9",
            "xhtml": "http://www.w3.org/1999/xhtml",
        }
        try:
            sitemap = ET.parse(sitemap_path).getroot()
            url_nodes = sitemap.findall("sm:url", ns)
            locs = [node.findtext("sm:loc", namespaces=ns) for node in url_nodes]
            expected_locs = {ORIGIN + "/"}
            expected_locs.update(ORIGIN + f"/{lang}" + route for lang in LANGS for route in ROUTES)
            if len(url_nodes) != 34 or set(locs) != expected_locs or len(set(locs)) != len(locs):
                fail(f"Sitemap must contain exactly the 34 intended URLs; found {len(url_nodes)}")
            for node in url_nodes:
                alternates = {
                    item.attrib.get("hreflang"): item.attrib.get("href")
                    for item in node.findall("xhtml:link", ns)
                }
                loc = node.findtext("sm:loc", namespaces=ns)
                route = "/" if loc == ORIGIN + "/" else next(
                    (candidate for candidate in ROUTES if any(loc == ORIGIN + f"/{lang}" + candidate for lang in LANGS)),
                    None,
                )
                expected = {lang: ORIGIN + f"/{lang}" + route for lang in LANGS} if route else {}
                expected["x-default"] = ORIGIN + "/"
                if alternates != expected:
                    fail(f"Sitemap hreflang alternates are incorrect for {loc}")
        except (ET.ParseError, OSError) as exc:
            fail(f"Could not parse sitemap.xml: {exc}")

    if ERRORS:
        print(f"FAIL: {len(ERRORS)} validation error(s)")
        for error in ERRORS:
            print(" - " + error)
        raise SystemExit(1)

    print(
        "PASS: generated HTML attributes, social metadata, robots directives, "
        "canonical URLs, hreflang, local links, JSON-LD, multilingual profile, "
        "research archive, featured article, hero image and 34-entry sitemap."
    )


if __name__ == "__main__":
    main()
