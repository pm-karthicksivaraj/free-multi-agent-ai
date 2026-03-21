# ============================================================
# templates/writing.py — Writing Templates v2 "TURBO"
# Covers: essays, reports, proposals, articles, scripts,
#         technical docs, whitepapers, blog posts, READMEs
#
# Changes from v1:
# 1.  sys.path fixed — PROJECT ROOT (2 levels up), not implicit
#     FIX: v1 had no sys.path setup — cross-module imports failed
# 2.  All imports guarded with ImportError fallbacks
#     FIX: v1 hard imports crashed if modules unavailable
# 3.  All f"""...""" triple-quote blocks replaced with
#     parenthesised string concatenation — eliminates \n corruption
#     FIX: v1 raw multiline f-strings had invisible whitespace bugs
# 4.  All methods typed -> str
#     FIX: v1 had no return type annotations
# 5.  _writing_rules() added — central writing quality rules
#     injected into code(), debug(), review()
#     FIX: v1 had scattered inline rules, inconsistent across methods
# 6.  _platform_context() + _build_pipeline() injected into all methods
#     FIX: v1 used only p.output_format — lost full context
# 7.  _feature_flags() added — writing-specific detected flag block
#     (format, doc_type, tone, citations, TOC, abstract, word count)
# 8.  _format_ext() added — replaces brittle inline
#     fmt.split("(")[-1].rstrip(")") chains used in every v1 method
#     FIX: v1 broke on format strings without parenthesised extension
# 9.  _doc_type_guide() added — document-type-aware writing guidance
#     adapts prompts for: essay/report/proposal/script/article/docs/whitepaper
#     FIX: v1 had no type awareness — same prompt for all doc types
# 10. _word_count_target() added — returns sensible default word counts
#     per doc type if not specified in profile
#     FIX: v1 hardcoded generic ranges in plan() only
# 11. research() rebuilt — 9 sections (was 6), adds:
#     §7 Competitor / reference document analysis
#     §8 SEO / discoverability keywords (for articles/blogs)
#     §9 Localisation + language register considerations
# 12. plan() rebuilt — 8 sections (was 5), adds:
#     §6 Citation + reference plan (if has_citations)
#     §7 Accessibility + formatting plan
#     §8 Review + revision schedule
# 13. code() rebuilt — 10 steps (was 5), adds:
#     Mode-awareness (new vs edit), stagnation guard (step 9)
#     _writing_rules() injected, self-review step separated from write
# 14. debug() rebuilt — 8 steps (was 6), adds:
#     Stagnation guard + 20 writing defect patterns across 5 categories
#     (structure, content, style, citations, format)
# 15. review() rebuilt — 6-criteria rubric (was flat block)
#     mirrors base.py review() structure for consistency
# 16. test() rebuilt — 7 steps (was 5), adds:
#     Readability score check, citation validity check, format validation
# 17. document() rebuilt — 13-section companion README
#     + METADATA.json + table of contents generation
#     FIX: v1 produced only a minimal 4-line README
# 18. security() added — NEW writing security audit method
#     Covers: PII exposure, copyright/plagiarism signals, sensitive data,
#             defamatory claims, confidential information
# 19. marketing() added — NEW writing project marketing content
#     Adapts per doc_type: article → social posts; whitepaper → LinkedIn
# 20. _clean_cmd() added — strips execute_python_code: prefix
#     FIX: v1 had no _clean_cmd() at all
# ============================================================
from __future__ import annotations

import os
import sys

# ── Project root on sys.path ──────────────────────────────────
# This file: templates/writing.py
# Root is 2 levels up (templates/ → project root)
_TEMPLATES_DIR = os.path.dirname(os.path.abspath(__file__))
_PROJECT_ROOT  = os.path.abspath(os.path.join(_TEMPLATES_DIR, ".."))
_META_DIR      = os.path.join(_PROJECT_ROOT, "meta_orchestrator")

for _p in (_PROJECT_ROOT, _META_DIR):
    if _p not in sys.path:
        sys.path.insert(0, _p)

# FIX: v1 hard imports crashed if modules unavailable
try:
    from templates.base import BaseTemplates
except ImportError:
    from base import BaseTemplates   # relative fallback

try:
    from project_detector import ProjectProfile
except ImportError:
    class ProjectProfile:                               # noqa: E302
        """Minimal fallback when project_detector is unavailable."""
        label:           str   = "Writing Project"
        framework:       str   = "Markdown"
        language:        str   = "English"
        package_name:    str   = "document"
        platform:        str   = "Any"
        target_audience: str   = "general public"
        output_dir:      str   = ""
        checklist:       list  = []
        required_files:  list  = []
        dependencies:    list  = []
        api_contract:    str   = ""
        output_format:   str   = "Markdown (.md)"
        doc_type:        str   = "article"
        tone:            str   = "professional"
        word_count:      int   = 1000
        has_citations:   bool  = False
        has_toc:         bool  = False
        has_abstract:    bool  = False
        has_glossary:    bool  = False
        has_i18n:        bool  = False
        install_cmd:     str   = "# no install required"
        validate_cmd:    str   = "# verify document"
        zero_condition:  str   = "document is complete, no placeholders, all sections present"
        test_cmd:        str   = "# review document"
        lint_cmd:        str   = "# style check"


# ══════════════════════════════════════════════════════════════
# WRITING TEMPLATES
# ══════════════════════════════════════════════════════════════

class WritingTemplates(BaseTemplates):
    """
    Prompt templates for writing projects:
    essays, reports, proposals, articles, scripts, technical docs,
    whitepapers, blog posts, READMEs.

    Inherits shared helpers from BaseTemplates:
      _project_header(), _checklist_str(), _required_files_str()
      _deps_str(), _platform_context(), _build_pipeline()
      _zero_condition()

    Adds writing-specific helpers:
      _writing_rules()      — central writing quality rules
      _feature_flags()      — writing feature flag summary block
      _format_ext()         — safe file extension extraction
      _doc_type_guide()     — document-type-aware writing guidance
      _word_count_target()  — sensible defaults per doc type
      _style_block()        — tone + audience style instructions
      _clean_cmd()          — strips execute_python_code: prefix
    """

    # ══════════════════════════════════════════════════════════
    # WRITING-SPECIFIC HELPERS
    # ══════════════════════════════════════════════════════════

    def _format_ext(self, p: ProjectProfile) -> tuple[str, str]:
        """
        Safely extract output format label and file extension.
        Returns: (fmt_label, ext_with_dot)

        FIX v1: brittle fmt.split("(")[-1].rstrip(")") broke on
        format strings without parenthesised extension (e.g. "PDF").
        """
        fmt = (getattr(p, "output_format", "") or "").strip() or "Markdown (.md)"
        # Try to extract extension from parentheses: "Markdown (.md)" → ".md"
        if "(" in fmt and ")" in fmt:
            raw_ext = fmt.split("(")[-1].rstrip(")")
            ext = raw_ext.strip() if raw_ext.strip().startswith(".") else f".{raw_ext.strip()}"
        else:
            # Fallback: infer from known formats
            fmt_lower = fmt.lower()
            if "pdf" in fmt_lower:
                ext = ".pdf"
            elif "word" in fmt_lower or "docx" in fmt_lower:
                ext = ".docx"
            elif "html" in fmt_lower:
                ext = ".html"
            elif "rst" in fmt_lower:
                ext = ".rst"
            elif "tex" in fmt_lower or "latex" in fmt_lower:
                ext = ".tex"
            elif "txt" in fmt_lower:
                ext = ".txt"
            else:
                ext = ".md"
        return fmt, ext

    def _feature_flags(self, p: ProjectProfile) -> str:
        """Return detected writing project feature flag summary block."""
        fmt, ext       = self._format_ext(p)
        doc_type       = getattr(p, "doc_type",        "article")      or "article"
        tone           = getattr(p, "tone",             "professional") or "professional"
        language       = getattr(p, "language",         "English")      or "English"
        audience       = getattr(p, "target_audience",  "general")      or "general"
        word_count     = getattr(p, "word_count",       0)              or 0
        has_citations  = getattr(p, "has_citations",    False)
        has_toc        = getattr(p, "has_toc",          False)
        has_abstract   = getattr(p, "has_abstract",     False)
        has_glossary   = getattr(p, "has_glossary",     False)
        wc_display     = f"{word_count:,}" if word_count else self._word_count_target(p)
        return (
            f"  Document type    : {doc_type}\n"
            f"  Output format    : {fmt}\n"
            f"  File extension   : {ext}\n"
            f"  Language         : {language}\n"
            f"  Tone             : {tone}\n"
            f"  Target audience  : {audience}\n"
            f"  Word count target: {wc_display}\n"
            f"  Citations/refs   : {'Yes' if has_citations else 'No'}\n"
            f"  Table of contents: {'Yes' if has_toc else 'No'}\n"
            f"  Abstract/summary : {'Yes' if has_abstract else 'No'}\n"
            f"  Glossary         : {'Yes' if has_glossary else 'No'}\n"
        )

    def _word_count_target(self, p: ProjectProfile) -> str:
        """
        Return sensible default word count range per doc type.
        FIX v1: hardcoded generic ranges in plan() only, not reused.
        """
        doc_type = (getattr(p, "doc_type", "article") or "article").lower()
        wc = getattr(p, "word_count", 0) or 0
        if wc:
            return f"~{wc:,} words (specified)"
        mapping = {
            "essay":       "800–1,500 words",
            "article":     "800–1,200 words",
            "blog":        "600–1,000 words",
            "report":      "2,000–4,000 words",
            "whitepaper":  "3,000–6,000 words",
            "proposal":    "500–1,500 words",
            "script":      "800–1,200 words (approx 1 min per page)",
            "docs":        "as needed — completeness over word count",
            "readme":      "500–800 words",
            "email":       "100–300 words",
            "brief":       "200–500 words",
        }
        for key, value in mapping.items():
            if key in doc_type:
                return value
        return "800–1,200 words"

    def _doc_type_guide(self, p: ProjectProfile) -> str:
        """
        Document-type-aware structural and stylistic guidance.
        Injected into research(), plan(), code().
        FIX v1: same generic prompt for all document types.
        """
        doc_type  = (getattr(p, "doc_type", "article") or "article").lower()
        has_toc   = getattr(p, "has_toc",      False)
        has_abs   = getattr(p, "has_abstract",  False)
        has_cit   = getattr(p, "has_citations", False)

        if "report" in doc_type:
            structure = (
                "REPORT STRUCTURE:\n"
                "  Cover page → Executive Summary → Table of Contents →\n"
                "  Introduction → Methodology → Findings → Analysis →\n"
                "  Conclusions → Recommendations → References → Appendix\n"
            )
            style = "  Formal, third-person, evidence-driven, concise paragraphs.\n"
        elif "proposal" in doc_type:
            structure = (
                "PROPOSAL STRUCTURE:\n"
                "  Executive Summary → Problem Statement → Proposed Solution →\n"
                "  Scope of Work → Timeline → Budget → Team → Next Steps\n"
            )
            style = "  Persuasive, benefit-focused, concrete deliverables and metrics.\n"
        elif "whitepaper" in doc_type:
            structure = (
                "WHITEPAPER STRUCTURE:\n"
                "  Abstract → Introduction → Problem Context → Technical Solution →\n"
                "  Architecture / Approach → Evidence / Case Studies →\n"
                "  Conclusion → References\n"
            )
            style = "  Authoritative, evidence-based, technical but accessible.\n"
        elif "script" in doc_type:
            structure = (
                "SCRIPT STRUCTURE:\n"
                "  FADE IN → Scene headings (INT./EXT. LOCATION — DAY/NIGHT) →\n"
                "  Action lines → Dialogue (CHARACTER NAME / line) → FADE OUT\n"
                "  Standard screenplay format: 12pt Courier, ~1 min per page.\n"
            )
            style = "  Present tense, active voice, show don't tell.\n"
        elif "essay" in doc_type:
            structure = (
                "ESSAY STRUCTURE:\n"
                "  Introduction (hook → context → thesis) →\n"
                "  Body paragraphs (topic sentence → evidence → analysis → link) →\n"
                "  Conclusion (restate thesis → synthesise → broader implication)\n"
            )
            style = "  Clear argumentation, evidence-backed claims, no opinion without support.\n"
        elif "blog" in doc_type or "article" in doc_type:
            structure = (
                "ARTICLE / BLOG STRUCTURE:\n"
                "  Headline → Hook (first 2 sentences must grip the reader) →\n"
                "  Introduction (promise: what reader will learn) →\n"
                "  Subheadings every 200–300 words → Conclusion → CTA\n"
            )
            style = "  Conversational but credible, scannable, short paragraphs.\n"
        elif "docs" in doc_type or "readme" in doc_type:
            structure = (
                "TECHNICAL DOCS STRUCTURE:\n"
                "  Overview → Quick Start → Installation → Configuration →\n"
                "  Usage Examples → API Reference → Troubleshooting → Contributing\n"
            )
            style = "  Precise, imperative voice ('Run X', not 'You should run X').\n"
        elif "email" in doc_type:
            structure = (
                "EMAIL STRUCTURE:\n"
                "  Subject line (< 60 chars, action-focused) →\n"
                "  Opening (context in 1 sentence) → Body (max 3 paragraphs) →\n"
                "  Clear ask or CTA → Closing\n"
            )
            style = "  Direct, respectful, one clear ask per email.\n"
        else:
            structure = (
                "DOCUMENT STRUCTURE:\n"
                "  Introduction → Main body sections (with headings) → Conclusion\n"
            )
            style = "  Clear, well-organised, audience-appropriate tone.\n"

        optional = ""
        if has_toc:
            optional += "  ✅ Table of Contents required — auto-generate from headings.\n"
        if has_abs:
            optional += "  ✅ Abstract/Executive Summary required — max 150 words.\n"
        if has_cit:
            optional += "  ✅ Citations required — list all sources with proper format.\n"

        return (
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"DOCUMENT TYPE GUIDE — {doc_type.upper()}\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"{structure}"
            f"{style}"
            f"{optional}"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
        )

    def _style_block(self, p: ProjectProfile) -> str:
        """
        Generate tone + audience style instructions.
        FIX v1: tone was listed in plan() only and never enforced elsewhere.
        """
        tone     = (getattr(p, "tone",            "professional") or "professional").lower()
        audience = (getattr(p, "target_audience",  "general")     or "general").lower()
        language = (getattr(p, "language",          "English")     or "English")

        if "formal" in tone or "academic" in tone:
            tone_rules = (
                "  - Third-person voice throughout\n"
                "  - No contractions (it's → it is)\n"
                "  - Complex sentences acceptable — but one idea per paragraph\n"
                "  - Passive voice acceptable for methodology sections\n"
            )
        elif "technical" in tone:
            tone_rules = (
                "  - Precise terminology — define on first use\n"
                "  - Active voice: 'The system returns X' not 'X is returned'\n"
                "  - Code blocks, diagrams, tables where they clarify\n"
                "  - No marketing language — facts over adjectives\n"
            )
        elif "casual" in tone or "conversational" in tone:
            tone_rules = (
                "  - First or second person ('You will learn...')\n"
                "  - Short sentences (max 20 words average)\n"
                "  - Contractions acceptable\n"
                "  - Analogies and examples over abstract explanations\n"
            )
        elif "persuasive" in tone or "sales" in tone:
            tone_rules = (
                "  - Lead with benefit, not feature\n"
                "  - Use 'you' to address reader directly\n"
                "  - Evidence + social proof for every claim\n"
                "  - Clear call to action at end of each major section\n"
            )
        else:
            tone_rules = (
                "  - Active voice preferred\n"
                "  - Sentences: 15–25 words average\n"
                "  - One idea per paragraph\n"
                "  - Facts backed by evidence\n"
            )

        if "expert" in audience or "technical" in audience or "developer" in audience:
            audience_note = "  - Assume expert knowledge — skip basic definitions\n"
        elif "executive" in audience or "c-suite" in audience or "stakeholder" in audience:
            audience_note = (
                "  - Lead with business impact and ROI\n"
                "  - Avoid implementation detail in body — move to appendix\n"
            )
        elif "general" in audience or "public" in audience:
            audience_note = (
                "  - Define all jargon on first use\n"
                "  - Use familiar analogies to explain complex concepts\n"
            )
        else:
            audience_note = "  - Calibrate vocabulary to audience knowledge level\n"

        return (
            f"STYLE GUIDE ({tone.title()} | Audience: {audience.title()}):\n"
            f"{tone_rules}"
            f"{audience_note}"
            f"  - Language: {language}\n"
        )

    def _writing_rules(self, p: ProjectProfile) -> str:
        """
        Central writing quality rules — injected into code(), debug(), review().
        FIX v1: scattered inline rules, inconsistent across all methods.
        """
        fmt, ext = self._format_ext(p)
        style    = self._style_block(p)
        has_cit  = getattr(p, "has_citations", False)

        cit_block = (
            "CITATIONS  : Every factual claim cites a source\n"
            "             Format: (Author, Year) inline + full ref in bibliography\n"
            "             No citation = no claim — remove unsourced assertions\n"
            "             URL citations must include access date\n\n"
        ) if has_cit else ""

        return (
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"WRITING QUALITY RULES — MANDATORY\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            "COMPLETENESS:\n"
            "  ZERO placeholder text anywhere:\n"
            "    '[insert content]', 'TBD', 'TODO', 'Lorem ipsum',\n"
            "    '[Author Name]', '[Date]', '...', 'Coming soon'\n"
            "  Every heading must have substantive content (min 3 sentences)\n"
            "  Every requirement from the original request must be addressed\n\n"
            "CONTENT QUALITY:\n"
            "  Every factual claim must be specific — no vague generalisations\n"
            "  No filler openers: 'In conclusion', 'It is worth noting',\n"
            "    'As mentioned earlier', 'Needless to say', 'Obviously'\n"
            "  No padded conclusions that only restate the introduction\n"
            "  Evidence or example required for every major claim\n\n"
            f"{style}\n"
            f"{cit_block}"
            "FORMAT:\n"
            f"  Output format: {fmt}\n"
            f"  File extension: {ext}\n"
            "  Headings: hierarchical (H1 → H2 → H3), never skip levels\n"
            "  Lists: use when 3+ parallel items, not for 2-item comparisons\n"
            "  Tables: use for structured comparisons, not for running text\n\n"
            "PROHIBITED:\n"
            "  ⛔ Placeholder text in any form\n"
            "  ⛔ Contradicting the research phase findings\n"
            "  ⛔ Mixing tenses inconsistently\n"
            "  ⛔ Passive voice in conclusions and recommendations\n"
            "  ⛔ Sensitive PII, confidential data, or defamatory claims\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
        )

    def _clean_cmd(self, cmd: str) -> str:
        """Strip internal prefixes that leak into user-visible output."""
        prefixes = [
            "execute_python_code: ",
            "execute_python_code:",
            "run_pytest_tests",
        ]
        for prefix in prefixes:
            cmd = cmd.replace(prefix, "").strip()
        return cmd.strip()

    # ══════════════════════════════════════════════════════════
    # TEMPLATE METHODS
    # ══════════════════════════════════════════════════════════

    def research(self, request: str, p: ProjectProfile) -> str:
        """
        Content research brief for writing projects — 9 sections.
        FIX v1: only 6 sections, no competitor analysis, SEO, or localisation.
        """
        ctx      = self._platform_context(p)
        flags    = self._feature_flags(p)
        guide    = self._doc_type_guide(p)
        fmt, ext = self._format_ext(p)
        label    = getattr(p, "label",           "Writing Project") or "Writing Project"
        doc_type = getattr(p, "doc_type",         "article")        or "article"
        language = getattr(p, "language",          "English")        or "English"
        audience = getattr(p, "target_audience",   "general")        or "general"
        has_cit  = getattr(p, "has_citations",     False)
        wc       = self._word_count_target(p)
        return (
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            "WRITING — RESEARCH BRIEF\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"{ctx}\n"
            f"REQUEST: {request}\n"
            f"Project type: {label}\n\n"
            "Detected flags:\n"
            f"{flags}\n"
            f"{guide}\n"
            "Produce a research brief covering ALL 9 sections.\n"
            "Use search_coding_solution for current, verified information.\n\n"
            "SECTION 1 — CORE FACTS + DATA\n"
            "  Key facts, statistics, and data points relevant to the topic.\n"
            "  Every statistic must include: source name + publication year.\n"
            "  Distinguish: established fact vs contested claim vs opinion.\n\n"
            "SECTION 2 — DOCUMENT OUTLINE\n"
            f"  Heading hierarchy for this {doc_type}.\n"
            f"  Estimated word count per section (total: {wc}).\n"
            "  Mark which sections are: essential | optional | conditional.\n\n"
            "SECTION 3 — AUDIENCE ANALYSIS\n"
            f"  Target reader: {audience}.\n"
            "  Prior knowledge level: expert / intermediate / beginner.\n"
            "  Key questions the reader arrives with.\n"
            "  Key action or belief change expected after reading.\n\n"
            "SECTION 4 — TONE + STYLE RECOMMENDATION\n"
            "  Formality: formal / semi-formal / casual.\n"
            "  Voice: first / second / third person — justify.\n"
            "  Sentence length: short (mobile-first) / medium / long (academic).\n"
            "  Vocabulary level: technical / professional / general public.\n\n"
            "SECTION 5 — WORD COUNT + FORMAT\n"
            f"  Format: {fmt} — any format-specific constraints.\n"
            "  Section word counts (must sum to total target).\n"
            "  Heading structure: H1 / H2 / H3 depth needed.\n\n"
            "SECTION 6 — SOURCES + CITATIONS\n"
            + (
                "  At least 5 credible sources:\n"
                "    URL | Author | Publication | Date | Key claim supported\n"
                "  Citation format recommendation: APA / MLA / Chicago / IEEE.\n"
                "  Which claims require citation vs general knowledge.\n\n"
                if has_cit else
                "  Key reference materials (no formal citation required):\n"
                "    URL | Source | Key insight\n\n"
            ) +
            "SECTION 7 — REFERENCE DOCUMENT ANALYSIS\n"
            "  Top 3 comparable documents already published on this topic.\n"
            "  For each: what they cover well + what gap this document fills.\n"
            "  Differentiation: what makes this document uniquely valuable.\n\n"
            "SECTION 8 — SEO + DISCOVERABILITY (if article/blog/docs)\n"
            "  Primary keyword (1): search intent + monthly volume estimate.\n"
            "  Secondary keywords (3–5): related terms to include naturally.\n"
            "  Meta description draft (155 chars max).\n"
            "  Suggested URL slug (if applicable).\n\n"
            "SECTION 9 — LOCALISATION + REGISTER\n"
            f"  Language: {language} — dialect considerations (US/UK/AU English etc.).\n"
            "  Cultural references: which to avoid for global audience.\n"
            "  Date format, number format, currency conventions.\n"
            "  Accessibility: reading level target (Flesch-Kincaid grade level).\n\n"
            "RULES:\n"
            "  - All 9 sections complete — no placeholder text\n"
            "  - Every statistic has a named source and year\n"
            "  - No hallucinated facts — if uncertain, flag as 'requires verification'\n\n"
            "✅ DONE WHEN: All 9 sections complete with verified facts and a clear outline."
        )

    def plan(self, request: str, p: ProjectProfile) -> str:
        """
        Document plan for writing projects — 8 sections.
        FIX v1: only 5 sections, no citation plan, accessibility, or revision schedule.
        """
        header    = self._project_header(p)
        ctx       = self._platform_context(p)
        checklist = self._checklist_str(p)
        flags     = self._feature_flags(p)
        guide     = self._doc_type_guide(p)
        style     = self._style_block(p)
        fmt, ext  = self._format_ext(p)
        label     = getattr(p, "label",          "Writing Project") or "Writing Project"
        doc_type  = getattr(p, "doc_type",        "article")        or "article"
        has_cit   = getattr(p, "has_citations",   False)
        has_toc   = getattr(p, "has_toc",         False)
        has_abs   = getattr(p, "has_abstract",    False)
        has_glos  = getattr(p, "has_glossary",    False)
        pkg_name  = getattr(p, "package_name",    "document")       or "document"
        wc        = self._word_count_target(p)
        return (
            f"{header}"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            "WRITING — DOCUMENT PLAN\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"{ctx}\n"
            f"REQUEST: {request}\n"
            f"Project type: {label}\n\n"
            "Detected flags:\n"
            f"{flags}\n"
            f"{guide}\n"
            "Produce a COMPLETE document plan covering ALL 8 sections:\n\n"
            "SECTION 1 — DOCUMENT OUTLINE\n"
            "  Full heading hierarchy with estimated word count per section.\n"
            f"  Total word count: {wc}\n"
            "  Format:\n"
            f"    # Title\n"
            + (f"    ## Abstract (150 words)\n" if has_abs else "") +
            (f"    ## Table of Contents\n" if has_toc else "") +
            "    ## Introduction (XXX words)\n"
            "    ### Sub-section (XXX words)\n"
            "    ## Conclusion (XXX words)\n"
            + (f"    ## Glossary\n" if has_glos else "") +
            (f"    ## References\n" if has_cit else "") +
            "\nSECTION 2 — KEY POINTS PER SECTION\n"
            "  For each heading: 3–5 bullet points to cover.\n"
            "  Mark each point: 🔍 research-backed | 💡 original analysis | 📊 data\n"
            "  Note which points require a visual aid (table / diagram / code block).\n\n"
            "SECTION 3 — TONE + STYLE GUIDE\n"
            f"{style}\n"
            "SECTION 4 — REQUIRED ELEMENTS\n"
            f"  Title: [proposed title for '{request}']\n"
            "  Subtitle: [if applicable]\n"
            "  Author, date, version number.\n"
            + ("  Abstract: 150-word executive summary.\n" if has_abs else "") +
            (f"  Citation format: APA / MLA / Chicago / IEEE (choose one).\n" if has_cit else "") +
            "\nSECTION 5 — OUTPUT FILE SPECIFICATION\n"
            f"  Filename: {pkg_name}{ext}\n"
            f"  Format: {fmt}\n"
            "  Save path: output/ directory.\n"
            "  Encoding: UTF-8.\n"
            "  Any format-specific requirements (e.g. LaTeX preamble, HTML doctype).\n\n"
            + ("SECTION 6 — CITATION + REFERENCE PLAN\n"
               "  List every source to cite with:\n"
               "    Author | Title | Publication | Year | URL | Claim supported\n"
               "  Citation style chosen: [one of APA / MLA / Chicago / IEEE]\n"
               "  In-text format: (Author, Year) or [1] — specify.\n\n"
               if has_cit else
               "SECTION 6 — REFERENCE MATERIALS\n"
               "  List key sources consulted (informal — no citation required):\n"
               "    Source name | URL | Key insight used\n\n") +
            "SECTION 7 — ACCESSIBILITY + FORMATTING PLAN\n"
            "  Reading level target: Flesch-Kincaid grade ≤ 12 (or as specified).\n"
            "  Alt text needed for: all images, diagrams, charts.\n"
            "  Colour / font: follow brand guide if provided.\n"
            "  Screen reader: heading order and list structure correct.\n"
            "  PDF accessibility: tagged PDF if output is PDF.\n\n"
            "SECTION 8 — REVIEW + REVISION SCHEDULE\n"
            "  Draft 1: complete all sections — no self-censoring.\n"
            "  Review 1: completeness vs request requirements.\n"
            "  Review 2: style + tone consistency.\n"
            "  Review 3: fact + citation verification.\n"
            "  Final: placeholder scan + format validation.\n\n"
            "QUALITY CHECKLIST:\n"
            f"{checklist}\n\n"
            "✅ DONE WHEN: All 8 sections complete."
        )

    def code(self, request: str, p: ProjectProfile, mode: str = "new") -> str:
        """
        Document writing prompt — 10 steps.
        FIX v1: only 5 steps, no stagnation guard, no mode-awareness.
        """
        header    = self._project_header(p)
        ctx       = self._platform_context(p)
        checklist = self._checklist_str(p)
        rules     = self._writing_rules(p)
        guide     = self._doc_type_guide(p)
        zero      = self._zero_condition(p)
        fmt, ext  = self._format_ext(p)
        label     = getattr(p, "label",  "Writing Project") or "Writing Project"
        pkg_name  = getattr(p, "package_name", "document")  or "document"
        wc        = self._word_count_target(p)
        has_cit   = getattr(p, "has_citations", False)
        has_toc   = getattr(p, "has_toc",       False)
        mode_note = (
            f"MODE: EDIT — read existing {pkg_name}{ext} first, then improve in place.\n"
            if mode in ("fix", "debug", "edit") else
            f"MODE: NEW — write complete {pkg_name}{ext} from scratch.\n"
        )
        return (
            f"{header}"
            f"{mode_note}\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            "WRITING — DOCUMENT GENERATION\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"{ctx}\n"
            f"REQUEST: {request}\n"
            f"Project type: {label}\n\n"
            f"{guide}\n"
            f"{rules}\n"
            "EXECUTION STEPS — follow in order:\n\n"
            "STEP 1 — READ RESEARCH + PLAN\n"
            "  Read _researcher_output.txt and _planner_output.txt.\n"
            "  List every requirement from the request before writing.\n"
            "  Map each requirement to a specific section in the outline.\n\n"
            "STEP 2 — WRITE FRONT MATTER\n"
            + (f"  write_code_to_file → {pkg_name}{ext}:\n" if mode != "edit" else
               f"  read_code_file → {pkg_name}{ext} (read existing content first)\n") +
            "  - Document title (compelling, specific, < 70 chars)\n"
            "  - Subtitle if applicable\n"
            "  - Author, date, version\n"
            + ("  - Abstract (exactly 150 words — summarise key finding/argument)\n" if getattr(p, "has_abstract", False) else "") +
            (f"  - Table of Contents (auto-generate from headings)\n" if has_toc else "") +
            "\nSTEP 3 — WRITE INTRODUCTION\n"
            "  Hook: first 2 sentences must grip the reader.\n"
            "  Context: why this topic matters now.\n"
            "  Scope: what this document covers and what it does not.\n"
            "  Thesis / argument / purpose statement (1–2 sentences).\n\n"
            "STEP 4 — WRITE BODY SECTIONS (IN OUTLINE ORDER)\n"
            "  For EACH section from the plan:\n"
            "    a. Write a clear topic sentence for each paragraph\n"
            "    b. Support with evidence, examples, or data from research\n"
            "    c. Minimum 3 substantive sentences per section\n"
            "    d. ZERO placeholder text — complete content only\n"
            "    e. Use tables, lists, or code blocks where they clarify\n\n"
            "STEP 5 — WRITE CONCLUSION\n"
            "  Synthesise (do NOT just restate introduction).\n"
            "  State the key implication or action the reader should take.\n"
            "  No new facts introduced in the conclusion.\n\n"
            "STEP 6 — WRITE SUPPLEMENTARY SECTIONS\n"
            + ("  write citations/bibliography — every source properly formatted\n" if has_cit else "") +
            ("  write glossary — every technical term defined\n" if getattr(p, "has_glossary", False) else "") +
            "\nSTEP 7 — SELF-REVIEW AGAINST REQUEST\n"
            f"  Re-read \"{request}\" — check every requirement is addressed.\n"
            "  Scan for prohibited phrases: TBD, [insert], Lorem, TODO.\n"
            "  Verify word count is within target: {wc}.\n"
            "  Verify heading hierarchy is correct (H1 → H2 → H3).\n\n"
            "STEP 8 — STYLE PASS\n"
            "  Read every paragraph — apply style guide rules.\n"
            "  Eliminate filler openers: 'In conclusion', 'It is worth noting'.\n"
            "  Convert passive to active voice where appropriate.\n"
            "  Ensure consistent tense throughout.\n\n"
            "STEP 9 — STAGNATION GUARD\n"
            "  If a section is weak after 2 rewrites:\n"
            "  → Rewrite it from a completely different angle\n"
            "  → Do NOT pad weak content with filler sentences\n\n"
            "STEP 10 — SAVE + VERIFY\n"
            f"  write_code_to_file → output/{pkg_name}{ext}\n"
            f"  read_code_file → verify {pkg_name}{ext} saved correctly\n"
            "  Confirm: file is not empty, no truncation\n\n"
            "QUALITY CHECKLIST — ALL must pass:\n"
            f"{checklist}\n\n"
            f"✅ DONE WHEN: {zero} confirmed. NOT before."
        )

    def debug(self, request: str, p: ProjectProfile) -> str:
        """
        Document review and repair — 8 steps.
        FIX v1: only 6 steps, no defect pattern checklist, no stagnation guard.
        """
        header    = self._project_header(p)
        ctx       = self._platform_context(p)
        rules     = self._writing_rules(p)
        zero      = self._zero_condition(p)
        checklist = self._checklist_str(p)
        fmt, ext  = self._format_ext(p)
        label     = getattr(p, "label",       "Writing Project") or "Writing Project"
        pkg_name  = getattr(p, "package_name", "document")        or "document"
        has_cit   = getattr(p, "has_citations", False)
        wc        = self._word_count_target(p)
        return (
            f"{header}"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            "WRITING — FORENSIC REVIEW + REPAIR\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"{ctx}\n"
            f"REQUEST: {request}\n"
            f"Project type: {label}\n\n"
            f"{rules}\n"
            "REVIEW PROTOCOL — execute in order:\n\n"
            "STEP 1 — READ DOCUMENT\n"
            f"  read_code_file → output/{pkg_name}{ext}\n"
            "  Also read: _researcher_output.txt and _planner_output.txt.\n"
            "  Verify file exists and is not empty before proceeding.\n\n"
            "STEP 2 — REQUIREMENT AUDIT\n"
            f"  Map every requirement from: \"{request}\"\n"
            "  For each: ✅ fully covered | ⚠️ partial | ❌ missing\n"
            "  Missing → must add in STEP 7.\n\n"
            "STEP 3 — PLACEHOLDER SCAN\n"
            "  Search for ALL of these strings — flag any found as CRITICAL:\n"
            "    'TBD', 'TODO', '[insert', 'Lorem', 'placeholder',\n"
            "    '[Author', '[Date', '[Title', '...', 'FIXME', 'Coming soon'\n"
            "  Every match must be replaced with real content.\n\n"
            "STEP 4 — WRITING DEFECT CHECKLIST (verify each):\n\n"
            "  Structure defects:\n"
            "    □ Missing introduction or conclusion → add\n"
            "    □ Heading hierarchy skipped (H1 → H3) → insert missing H2\n"
            "    □ Section with only 1–2 sentences → expand to minimum 3\n"
            "    □ Body does not follow outline from plan → reorder\n"
            "    □ Table of Contents missing when required → generate\n\n"
            "  Content defects:\n"
            "    □ Unsupported claims (no evidence) → add data or example\n"
            "    □ Conclusion just restates introduction → rewrite with synthesis\n"
            "    □ Word count significantly below target → expand thin sections\n"
            "    □ Off-topic paragraph → remove or redirect\n"
            "    □ Abstract > 150 words → trim\n\n"
            "  Style defects:\n"
            "    □ Filler opener: 'In conclusion', 'It is worth noting' → remove\n"
            "    □ Tense inconsistency (past/present mixed) → standardise\n"
            "    □ Passive voice in recommendations → convert to active\n"
            "    □ Sentence > 40 words → split\n"
            "    □ Paragraph > 150 words → split into 2\n\n"
            + ("  Citation defects:\n"
               "    □ Claim without citation → add source or remove claim\n"
               "    □ Broken URL in references → verify or replace\n"
               "    □ Inconsistent citation format → standardise to chosen style\n"
               "    □ Reference list not alphabetised (APA/MLA) → sort\n\n"
               if has_cit else "") +
            "  Format defects:\n"
            f"    □ Wrong file format → re-save as {fmt}\n"
            "    □ Heading markup incorrect → fix H1/H2/H3 syntax\n"
            "    □ List items not parallel in structure → rewrite\n"
            "    □ Table missing headers → add\n"
            "    □ Code blocks missing language tag → add\n\n"
            "STEP 5 — CONTENT REPAIR\n"
            "  For every defect found in STEP 4:\n"
            "    a. Note exact location (heading + paragraph number)\n"
            "    b. Rewrite the defective passage completely\n"
            "    c. Verify the rewrite meets writing quality rules\n\n"
            "STEP 6 — STAGNATION GUARD\n"
            "  If a section remains weak after 2 rewrites:\n"
            "  → Rewrite from a completely different structural angle\n"
            "  → Do NOT pad weak content with filler sentences\n\n"
            "STEP 7 — SAVE IMPROVED VERSION\n"
            f"  write_code_to_file → output/{pkg_name}{ext} (complete updated document)\n"
            f"  read_code_file → verify {pkg_name}{ext} saved correctly\n\n"
            "STEP 8 — FINAL CONFIRM\n"
            f"  Re-run STEP 3 placeholder scan on saved version.\n"
            f"  Confirm word count is within: {wc}.\n"
            f"  Confirm: {zero}\n\n"
            "QUALITY CHECKLIST:\n"
            f"{checklist}\n\n"
            "⛔ FORBIDDEN: padding with filler, leaving any placeholder, truncating saved file\n"
            f"✅ DONE WHEN: {zero} confirmed. NOT before."
        )

    def review(self, request: str, p: ProjectProfile) -> str:
        """
        Final quality review for writing projects — 6-criteria rubric.
        FIX v1: flat unscored block with no rubric structure.
        """
        ctx       = self._platform_context(p)
        rules     = self._writing_rules(p)
        checklist = self._checklist_str(p)
        zero      = self._zero_condition(p)
        fmt, ext  = self._format_ext(p)
        label     = getattr(p, "label",       "Writing Project") or "Writing Project"
        pkg_name  = getattr(p, "package_name", "document")        or "document"
        has_cit   = getattr(p, "has_citations", False)
        has_i18n  = getattr(p, "has_i18n",      False)
        wc        = self._word_count_target(p)
        return (
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            "WRITING — QUALITY REVIEW\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"{ctx}\n"
            f"ORIGINAL REQUEST: {request}\n"
            f"Project type: {label}\n\n"
            f"{rules}\n"
            "REVIEW SCORING RUBRIC (10 points total):\n\n"
            "CRITERION 1 — Requirement Completeness (3 pts)\n"
            f"  Every requirement in: \"{request}\" is addressed.\n"
            "  No placeholder text in any form.\n"
            "  Word count within target range.\n"
            "  Mark each requirement: ✅ present | ❌ missing → fix immediately.\n\n"
            "CRITERION 2 — Content Quality (2 pts)\n"
            "  Every factual claim is specific and evidenced.\n"
            "  No filler openers or padded conclusions.\n"
            "  Conclusion synthesises — does not restate introduction.\n"
            "  Each section has minimum 3 substantive sentences.\n"
            "  Complex ideas supported by examples or data.\n\n"
            "CRITERION 3 — Structure + Format (2 pts)\n"
            "  Heading hierarchy correct: H1 → H2 → H3 (no skips).\n"
            "  Introduction has hook + thesis; conclusion has synthesis + implication.\n"
            "  Lists and tables used appropriately (not as padding).\n"
            f"  Correct file format: {fmt}.\n"
            + (f"  Table of Contents present and matches headings.\n" if getattr(p, "has_toc", False) else "") +
            "\nCRITERION 4 — Style + Tone (2 pts)\n"
            "  Consistent tone throughout (no register shifts).\n"
            "  Consistent tense (no past/present mixing).\n"
            "  Active voice in recommendations and conclusions.\n"
            "  No filler phrases: 'In conclusion', 'It is worth noting'.\n"
            "  Sentences: average < 25 words, max < 40 words.\n\n"
            + ("CRITERION 5 — Citations + Accuracy (1 pt)\n"
               "  Every factual claim has a citation.\n"
               "  All URLs verified and accessible.\n"
               "  Citation format consistent throughout.\n"
               "  Bibliography complete and correctly formatted.\n\n"
               if has_cit else
               "CRITERION 5 — Factual Accuracy (1 pt)\n"
               "  All facts consistent with research phase findings.\n"
               "  No contradictions between sections.\n"
               "  Specific data cited to named sources.\n\n") +
            "CRITERION 6 — Accessibility + Safety (0 pts — mandatory gate)\n"
            "  No PII (names, emails, phone numbers) unless required.\n"
            "  No confidential or proprietary data.\n"
            "  No defamatory statements.\n"
            + (f"  All translations verified for accuracy.\n" if has_i18n else "") +
            "\nFOR EVERY ISSUE FOUND:\n"
            f"  1. read_code_file → output/{pkg_name}{ext}\n"
            "  2. Rewrite the defective passage\n"
            f"  3. write_code_to_file → output/{pkg_name}{ext}\n\n"
            "QUALITY CHECKLIST:\n"
            f"{checklist}\n\n"
            "OUTPUT FORMAT:\n"
            "  Score: X/10\n"
            "  Issues fixed: [list]\n"
            "  Issues remaining: [list or 'None']\n"
            "  Recommendation: PUBLISH / REVISE / REWRITE\n\n"
            f"✅ DONE WHEN: Score >= 8/10 AND {zero}."
        )

    def test(self, request: str, p: ProjectProfile) -> str:
        """
        Document verification for writing projects — 7 steps.
        FIX v1: only 5 steps, no readability check or citation validation.
        """
        header    = self._project_header(p)
        ctx       = self._platform_context(p)
        zero      = self._zero_condition(p)
        fmt, ext  = self._format_ext(p)
        label     = getattr(p, "label",       "Writing Project") or "Writing Project"
        pkg_name  = getattr(p, "package_name", "document")        or "document"
        has_cit   = getattr(p, "has_citations", False)
        wc        = self._word_count_target(p)
        return (
            f"{header}"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            "WRITING — VERIFICATION\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"{ctx}\n"
            f"REQUEST: {request}\n"
            f"Project type: {label}\n\n"
            "VERIFICATION PROTOCOL:\n\n"
            "STEP 1 — FILE EXISTS CHECK\n"
            f"  read_code_file → output/{pkg_name}{ext}\n"
            "  Confirm: file exists and is NOT empty.\n"
            f"  Confirm: file extension is {ext}.\n"
            "  Confirm: encoding is UTF-8 (no garbled characters).\n\n"
            "STEP 2 — REQUIREMENT COVERAGE CHECK\n"
            f"  Re-read original request: \"{request}\"\n"
            "  List EVERY requirement (number them).\n"
            "  For each: ✅ present in document | ❌ missing\n"
            "  Any ❌ → FAILED — must fix before passing.\n\n"
            "STEP 3 — WORD COUNT CHECK\n"
            f"  Count paragraphs × average words per paragraph.\n"
            f"  Target: {wc}\n"
            "  < 50% of target → FAILED\n"
            "  > 200% of target → WARNING (check for padding)\n\n"
            "STEP 4 — PLACEHOLDER SCAN (zero tolerance)\n"
            "  Search document for ALL of:\n"
            "    'TODO', 'TBD', '[insert', '[Add', 'Lorem',\n"
            "    'placeholder', 'FIXME', '...', '[Author]', '[Date]'\n"
            "  Any match found → FAILED — must fix before passing.\n\n"
            "STEP 5 — FORMAT VALIDATION\n"
            "  Headings present and hierarchical (H1 → H2 → H3).\n"
            "  No H1 after H3 without H2 in between.\n"
            f"  File format is correctly {fmt}.\n"
            + (f"  Table of Contents present and headings match body.\n" if getattr(p, "has_toc", False) else "") +
            "\nSTEP 6 — READABILITY CHECK\n"
            "  Average sentence length: < 25 words.\n"
            "  No single paragraph exceeds 150 words.\n"
            "  No heading is longer than 10 words.\n"
            "  Technical terms defined on first use.\n\n"
            + ("STEP 7 — CITATION VALIDATION\n"
               "  Every citation in body has a matching entry in bibliography.\n"
               "  Every bibliography entry has: author, title, year, URL or publisher.\n"
               "  Spot-check 3 URLs — verify they resolve.\n"
               "  Citation format is consistent (APA / MLA / Chicago — not mixed).\n\n"
               if has_cit else
               "STEP 7 — FACT CONSISTENCY CHECK\n"
               "  Compare 5 specific facts in the document with research phase findings.\n"
               "  Any contradiction → flag and fix.\n"
               "  No dates, statistics, or names that differ from research notes.\n\n") +
            f"✅ DONE WHEN: All 7 steps PASS. {zero}. NOT before."
        )

    def document(self, request: str, p: ProjectProfile) -> str:
        """
        Companion documentation for the writing project deliverable — 13 sections.
        Also generates METADATA.json for indexing and archive purposes.
        FIX v1: only a minimal 4-section README with no metadata.
        """
        ctx      = self._platform_context(p)
        flags    = self._feature_flags(p)
        fmt, ext = self._format_ext(p)
        label    = getattr(p, "label",          "Writing Project") or "Writing Project"
        pkg_name = getattr(p, "package_name",   "document")        or "document"
        doc_type = getattr(p, "doc_type",        "article")        or "article"
        language = getattr(p, "language",         "English")        or "English"
        audience = getattr(p, "target_audience",  "general")        or "general"
        has_cit  = getattr(p, "has_citations",    False)
        wc       = self._word_count_target(p)
        return (
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            "WRITING — COMPANION DOCUMENTATION\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"{ctx}\n"
            f"REQUEST: {request}\n"
            f"Project type: {label}\n\n"
            "Detected flags:\n"
            f"{flags}\n"
            "DOCUMENTATION STEPS:\n\n"
            "STEP 1 — READ DOCUMENT\n"
            f"  read_code_file → output/{pkg_name}{ext}\n\n"
            "STEP 2 — WRITE README.md\n"
            "  with ALL 13 sections:\n\n"
            f"  §1  Document Title\n"
            f"      Exact title from {pkg_name}{ext}\n"
            "  §2  About\n"
            "      One paragraph: document content, purpose, and intended use.\n"
            "  §3  Document Details\n"
            f"      - Type: {doc_type}\n"
            f"      - Format: {fmt}\n"
            f"      - Language: {language}\n"
            f"      - Target audience: {audience}\n"
            f"      - Word count: {wc}\n"
            "  §4  Generated For\n"
            f"      Original request: \"{request}\"\n"
            "  §5  Output File\n"
            f"      - File: output/{pkg_name}{ext}\n"
            f"      - Format: {fmt}\n"
            "      - Encoding: UTF-8\n"
            "  §6  How to Open\n"
            f"      Instructions for {fmt} on: Windows / macOS / Linux / mobile\n"
            "      Recommended reader / editor for this format\n"
            "  §7  Document Structure\n"
            "      Full heading outline of the document\n"
            "  §8  Key Topics Covered\n"
            "      Bulleted list of main themes and arguments\n"
            + ("  §9  Citations + Sources\n"
               "      Number of citations, citation style used.\n"
               "      How to verify sources.\n"
               if has_cit else
               "  §9  References Consulted\n"
               "      Key sources used during research (informal).\n") +
            "  §10 How to Edit\n"
            f"      How to modify {pkg_name}{ext} in various editors.\n"
            "      How to add new sections following the established structure.\n"
            "  §11 Accessibility\n"
            "      Reading level estimate (Flesch-Kincaid grade).\n"
            "      Screen reader compatibility notes.\n"
            "      Colour and contrast notes if applicable.\n"
            "  §12 Version History\n"
            "      v1.0.0 — Initial generation for this request.\n"
            "  §13 Licence + Usage Rights\n"
            "      Who may use, reproduce, or distribute this document.\n\n"
            "STEP 3 — WRITE METADATA.json\n"
            "  Machine-readable document metadata:\n"
            "  {\n"
            f'    "title":          "...",\n'
            f'    "type":           "{doc_type}",\n'
            f'    "format":         "{fmt}",\n'
            f'    "language":       "{language}",\n'
            f'    "target_audience":"{audience}",\n'
            f'    "word_count":     "{wc}",\n'
            f'    "generated_for":  "{request}",\n'
            f'    "has_citations":  {str(has_cit).lower()},\n'
            '    "created_at":     "YYYY-MM-DD",\n'
            '    "version":        "1.0.0"\n'
            "  }\n\n"
            "STEP 4 — GENERATE TABLE OF CONTENTS (if applicable)\n"
            f"  Scan {pkg_name}{ext} for all headings.\n"
            "  Build a linked ToC (anchor links for HTML/Markdown).\n"
            "  Insert at top of document if has_toc is true.\n\n"
            "⛔ FORBIDDEN: TODOs, placeholders, [INSERT X] left blank\n"
            f"✅ DONE WHEN: README.md + METADATA.json saved alongside {pkg_name}{ext}."
        )

    def security(self, request: str, p: ProjectProfile) -> str:
        """
        Content security audit for writing projects — NEW in v2.
        Writing-specific: PII, copyright, plagiarism, defamation, confidential data.
        """
        ctx      = self._platform_context(p)
        fmt, ext = self._format_ext(p)
        label    = getattr(p, "label",       "Writing Project") or "Writing Project"
        pkg_name = getattr(p, "package_name", "document")        or "document"
        has_cit  = getattr(p, "has_citations", False)
        return (
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            "WRITING — CONTENT SECURITY AUDIT\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"{ctx}\n"
            f"REQUEST: {request}\n"
            f"Project type: {label}\n\n"
            "CONTENT SECURITY AUDIT PROTOCOL:\n\n"
            "STEP 1 — PII SCAN (CRITICAL)\n"
            f"  read_code_file → output/{pkg_name}{ext}\n"
            "  Search for patterns that look like:\n"
            "    Real names of private individuals\n"
            "    Email addresses: pattern X@X.X\n"
            "    Phone numbers: +XX XXX XXX XXXX or similar\n"
            "    Physical addresses: street number + street name\n"
            "    National ID / passport / SSN numbers\n"
            "    Bank account or credit card numbers\n"
            "  Any PII not required by the request → CRITICAL → remove or anonymise\n\n"
            "STEP 2 — CONFIDENTIAL + PROPRIETARY CONTENT SCAN\n"
            "  Search for: internal project names, unreleased product names,\n"
            "    salary figures, internal URLs, credentials, API keys\n"
            "  Any confidential data not intended for publication → CRITICAL → remove\n\n"
            "STEP 3 — COPYRIGHT + PLAGIARISM CHECK\n"
            "  Verify: all quoted text is properly attributed with quotation marks\n"
            "  No passage > 50 words is copied verbatim from a source without citation\n"
            "  Images described / referenced: verify licence allows use\n"
            "  Statistics: all attributed to named source + year\n"
            + ("  Every citation points to real, verifiable source (spot-check 3)\n"
               if has_cit else "") +
            "\nSTEP 4 — DEFAMATION + LEGAL RISK SCAN\n"
            "  Search for: named individuals described negatively\n"
            "  Verify: negative claims about real people are factual and sourced\n"
            "  Verify: no unsubstantiated allegations of illegal activity\n"
            "  Verify: no misleading comparisons to competitors (if business doc)\n\n"
            "STEP 5 — SENSITIVITY + BIAS CHECK\n"
            "  Review for: stereotypes, discriminatory language, unconscious bias\n"
            "  Verify: inclusive language throughout\n"
            "  Verify: statistics about demographic groups are accurate and fairly presented\n\n"
            "STEP 6 — CONTENT ACCURACY SPOT-CHECK\n"
            "  Select 5 factual claims at random.\n"
            "  Use search_coding_solution to verify each claim.\n"
            "  Any claim that cannot be verified → flag and remove or qualify.\n\n"
            "SCORING:\n"
            "  CRITICAL (-3): PII of private individuals, confidential credentials,\n"
            "                 verbatim plagiarism, defamatory unsubstantiated claims\n"
            "  HIGH (-2): uncited statistics, copyright image without licence,\n"
            "             unverifiable factual claims\n"
            "  MEDIUM (-1): inconsistent citation format, minor bias language,\n"
            "               informal reference without attribution\n\n"
            f"FOR EVERY ISSUE: fix it with write_code_to_file → output/{pkg_name}{ext}\n\n"
            "✅ DONE WHEN: Security score >= 8/10. Zero CRITICAL issues."
        )

    def marketing(self, request: str, p: ProjectProfile) -> str:
        """
        Marketing content for writing projects — NEW in v2.
        Adapts by doc type: article/blog → social; whitepaper → LinkedIn;
        proposal → pitch deck summary; docs → developer community.
        """
        ctx      = self._platform_context(p)
        flags    = self._feature_flags(p)
        fmt, ext = self._format_ext(p)
        label    = getattr(p, "label",         "Writing Project") or "Writing Project"
        pkg_name = getattr(p, "package_name",  "document")        or "document"
        doc_type = (getattr(p, "doc_type",      "article")        or "article").lower()
        audience = getattr(p, "target_audience", "general")        or "general"
        wc       = self._word_count_target(p)

        if "whitepaper" in doc_type or "report" in doc_type:
            platform5 = (
                "PLATFORM 5 — LinkedIn Long-Form Post\n"
                "  Professional framing: key finding → why it matters → download CTA\n"
                "  3 pull-quote cards (image text) from the whitepaper\n"
                "  SlideShare / PDF preview teaser\n\n"
            )
        elif "proposal" in doc_type:
            platform5 = (
                "PLATFORM 5 — Executive Pitch Summary (1 page)\n"
                "  Problem → solution → ROI → ask → next step\n"
                "  Max 300 words — suitable for email attachment\n\n"
            )
        elif "docs" in doc_type or "readme" in doc_type:
            platform5 = (
                "PLATFORM 5 — Developer Community Post (Dev.to / Hashnode)\n"
                "  Title (SEO optimised)\n"
                "  Body: why this doc was written → what's inside → key examples\n"
                "  Tags for discoverability\n\n"
            )
        else:
            platform5 = (
                "PLATFORM 5 — Email Newsletter Blurb\n"
                "  Subject line (< 50 chars, open-rate optimised)\n"
                "  Body (150 words): hook → key insight → read more CTA\n"
                "  2 A/B subject line variants\n\n"
            )

        return (
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            "WRITING — MARKETING CONTENT\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"{ctx}\n"
            f"REQUEST: {request}\n"
            f"Project type: {label} | Audience: {audience}\n\n"
            "Detected flags:\n"
            f"{flags}\n"
            "Generate a complete content promotion pack.\n\n"
            "PLATFORM 1 — Document Summary Card\n"
            "  Title (compelling, < 70 chars)\n"
            "  Subtitle (< 120 chars)\n"
            "  3-sentence abstract\n"
            f"  Key stats: {wc}, {fmt}, topic category\n\n"
            "PLATFORM 2 — X (Twitter) Promotional Thread\n"
            "  Thread (5 tweets): hook → key finding 1 → key finding 2 →\n"
            "                     key finding 3 → CTA + link\n"
            "  3 standalone viral-optimised posts\n"
            "  2 A/B hook variants\n\n"
            "PLATFORM 3 — LinkedIn Post\n"
            "  Professional tone, insight-led\n"
            "  Hook → 3 key takeaways → broader implication → CTA\n"
            "  Hashtag recommendations (5 relevant tags)\n\n"
            "PLATFORM 4 — SEO Meta Tags\n"
            "  Title tag (< 60 chars, primary keyword first)\n"
            "  Meta description (< 155 chars, includes CTA)\n"
            "  Open Graph title + description\n"
            "  5 relevant keywords with search intent\n\n"
            f"{platform5}"
            "CONTENT RULES:\n"
            "  - Pull quotes must come from the actual document\n"
            "  - No claims not present in the document\n"
            "  - Benefit-first language — lead with what the reader gains\n"
            "  - Document download/read link placeholder on every platform\n"
            f"  - Correct document type ({doc_type}) mentioned on every platform\n\n"
            "✅ DONE WHEN: All 5 platforms complete. Zero placeholders."
        )
