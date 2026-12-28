"""Compare the gateway's standard text rates with official provider documentation."""

import os
import re
from decimal import Decimal
from pathlib import Path
from urllib.request import Request, urlopen

from app.services.accounting.pricing import (
    MODEL_PRICES,
    NANODOLLARS_PER_USD,
    PRICE_VERSION,
)
from app.services.chat.routing import MODEL_ROUTES

type Tiers[Rate] = tuple[tuple[int | None, dict[str, Rate]], ...]

_NUMBER = r"[0-9]+(?:\.[0-9]+)?"
_NANODOLLARS_TO_USD_PER_MILLION = Decimal(1_000_000) / NANODOLLARS_PER_USD


def _match(pattern: str, document: str, label: str) -> re.Match[str]:
    """Require one unambiguous match so layout changes surface for review."""
    matches = list(re.finditer(pattern, document))
    if len(matches) != 1:
        raise ValueError(f"Expected one match for {label}. Found {len(matches)}.")
    return matches[0]


def _section(document: str, heading: str, label: str) -> str:
    """Scope extraction to one second-level Markdown section."""
    return _match(rf"(?ms)^## {heading}[ \t]*\n(.*?)(?=^## |\Z)", document, label)[1]


def _openai(document: str) -> Tiers[Decimal]:
    """Read Luna's standard text rates and documented long-context multipliers."""
    _match(r"(?m)^Model ID: \x60gpt-6-luna\x60$", document, "GPT-6 Luna ID")
    pricing = _section(document, "Pricing", "OpenAI pricing section")
    labels = {
        "input_tokens": "Input",
        "cached_input_tokens": "Cached input",
        "cache_write_30m_tokens": "Cache writes",
        "output_tokens": "Output",
    }
    standard = {
        category: Decimal(
            _match(
                rf"(?m)^\| {label} \| \$({_NUMBER}) \| 1M tokens \|[ \t]*$",
                pricing,
                label,
            )[1]
        )
        for category, label in labels.items()
    }
    standard["reasoning_tokens"] = standard["output_tokens"]
    long_context = _match(
        rf"Prompts with more than ([\d,]+)(K?) input tokens are priced at "
        rf"({_NUMBER})x input and cache rates and ({_NUMBER})x output for the full request\.",
        pricing,
        "GPT-6 Luna long-context tier",
    )
    threshold = int(long_context[1].replace(",", "")) * (
        1_000 if long_context[2] else 1
    )
    input_multiplier, output_multiplier = map(Decimal, long_context.groups()[2:])
    long_rates = {
        category: rate
        * (
            output_multiplier
            if category in {"output_tokens", "reasoning_tokens"}
            else input_multiplier
        )
        for category, rate in standard.items()
    }
    return (threshold, standard), (None, long_rates)


def _anthropic(document: str) -> Tiers[Decimal]:
    """Read both Haiku tiers from Anthropic's standard USD-per-MTok table."""
    pricing = _section(document, "Model pricing", "Anthropic model pricing section")
    _match(
        r"(?m)^\| Model \| Base input tokens \| 5m cache writes \| 1h cache writes "
        r"\| Cache hits and refreshes \| Output tokens \|[ \t]*$",
        pricing,
        "Anthropic pricing columns",
    )
    if len(re.findall(r"(?m)^\| Claude Haiku 5\.5\b", pricing)) != 2:
        raise ValueError("Expected two Haiku pricing tiers.")
    lower = _haiku_row(pricing, "up to")
    upper = _haiku_row(pricing, "over")
    if lower[0] != upper[0]:
        raise ValueError("Haiku tier boundaries do not agree.")
    return lower, (None, upper[1])


def _haiku_row(pricing: str, boundary: str) -> tuple[int, dict[str, Decimal]]:
    """Read a labeled Haiku row in the verified column order."""
    keys = (
        "input_tokens",
        "cache_write_5m_tokens",
        "cache_write_1h_tokens",
        "cached_input_tokens",
        "output_tokens",
    )
    price_cells = rf" \$({_NUMBER}) / MTok \|" * len(keys)
    row = _match(
        rf"(?m)^\| Claude Haiku 5\.5 \(for prompts {boundary} ([\d,]+) tokens\) "
        rf"\|{price_cells}[ \t]*$",
        pricing,
        f"Haiku {boundary} tier",
    )
    rates = dict(zip(keys, map(Decimal, row.groups()[1:]), strict=True))
    return int(row[1].replace(",", "")), rates


def _gemini(document: str) -> Tiers[Decimal]:
    """Read Hydrogen's paid Standard tab."""
    pricing = _section(
        document,
        r'[^\n]+[ \t]+(?:\{#gemini-4-hydrogen\}|\{% id="gemini-4-hydrogen" %\})',
        "Gemini 4 Hydrogen pricing section",
    )
    standard = _match(
        r'(?ms)(?:^\{% tab title="Standard" %\}(.*?)\{% /tab %\}|'
        r"^Standard[ \t]*\n\s*(<table>.*?</table>))",
        pricing,
        "Gemini Standard tab",
    )
    standard = standard[1] or standard[2]
    _match(r"Paid Tier, per 1M tokens in USD\b", standard, "Gemini pricing unit")
    input_rate = _gemini_rate(standard, "Input price")
    output_rate = _gemini_rate(standard, "Output price (including thinking tokens)")
    rates = {
        "input_tokens": input_rate,
        "cached_input_tokens": _gemini_rate(standard, "Context caching price"),
        "output_tokens": output_rate,
        "reasoning_tokens": output_rate,
        "tool_input_tokens": input_rate,
    }
    return ((None, rates),)


def _gemini_rate(standard: str, label: str) -> Decimal:
    """Read the paid column as a single rate for the named category."""
    if standard.startswith("<table>"):
        return _gemini_table_rate(standard, label)
    return Decimal(
        _match(
            rf"(?m)^[ \t]*\* {re.escape(label)}[ \t]*\n"
            rf"[ \t]*\* [^\n]+\n[ \t]*\* \$({_NUMBER})[ \t]*\n"
            r"(?:[ \t]*Implicit caching only \(explicit caching is not supported\)\.[ \t]*\n)?"
            r"(?:[ \t]*\n)*[ \t]*---[ \t]*$",
            standard,
            label,
        )[1]
    )


def _gemini_table_rate(standard: str, label: str) -> Decimal:
    """Require the documented column order and a single paid rate in an HTML row."""
    header = _match(r"(?s)<thead>(.*?)</thead>", standard, "Gemini table header")[1]
    columns = re.findall(r"(?s)<th>\s*(.*?)\s*</th>", header)
    if [" ".join(column.split()) for column in columns] != [
        "Feature",
        "Free Tier",
        "Paid Tier, per 1M tokens in USD",
    ]:
        raise ValueError("Gemini pricing columns changed.")
    row = _match(
        rf"(?s)<tr>\s*<t[hd]>\s*{re.escape(label)}\s*</t[hd]>\s*"
        r"<t[hd]>[^<]*</t[hd]>\s*<t[hd]>(.*?)</t[hd]>\s*</tr>",
        standard,
        label,
    )[1]
    rate = _match(
        rf"\s*\$({_NUMBER})\s*"
        r"(?:Implicit caching only \(explicit caching is not supported\)\.\s*)?",
        row,
        f"{label} paid rate",
    )
    if rate[0] != row:
        raise ValueError(f"Unrecognized additional pricing for {label}.")
    return Decimal(rate[1])


_SOURCES = {
    ("openai", "gpt-6-luna"): (
        "https://developers.openai.com/api/docs/models/gpt-6-luna.md",
        _openai,
    ),
    ("anthropic", "claude-haiku-5-5"): (
        "https://platform.claude.com/docs/en/about-claude/pricing.md",
        _anthropic,
    ),
    ("gemini", "gemini-4-hydrogen"): (
        "https://aistudio.google.com/docs/pricing.md",
        _gemini,
    ),
}


def _fetch(url: str) -> str:
    """Fetch public documentation with a finite timeout and size limit."""
    request = Request(url, headers={"User-Agent": "ai-gateway-model-price-audit/1"})
    limit = 2_000_000
    with urlopen(request, timeout=20) as response:
        content = response.read(limit + 1)
    if len(content) > limit:
        raise ValueError("Pricing document exceeds the size limit.")
    return content.decode("utf-8")


def _compare_tier(index: int, stored, published) -> list[str]:
    """Describe boundary or rate differences in the provider's published units."""
    checked_ceiling, checked_rates = stored
    new_ceiling, new_rates = published
    differences = []
    if checked_ceiling != new_ceiling:
        differences.append(
            f"Tier {index} input ceiling: {checked_ceiling} → {new_ceiling} tokens."
        )
    for category in sorted(checked_rates.keys() | new_rates.keys()):
        value = checked_rates.get(category)
        previous = None if value is None else value * _NANODOLLARS_TO_USD_PER_MILLION
        current = new_rates.get(category)
        if previous != current:
            differences.append(
                f"Tier {index} {category}: {previous} → {current} USD per million tokens."
            )
    return differences


def _compare(stored: Tiers[int], published: Tiers[Decimal]) -> list[str]:
    """Compare equivalent tiers without guessing if their count changes."""
    if len(stored) != len(published):
        return [f"Number of tiers: {len(stored)} → {len(published)}."]
    return [
        difference
        for index, tiers in enumerate(zip(stored, published, strict=True), 1)
        for difference in _compare_tier(index, *tiers)
    ]


def _audit_model(key: tuple[str, str]) -> tuple[str, list[str]]:
    """Classify drift separately from a page or model we cannot verify."""
    if key not in _SOURCES or key not in MODEL_PRICES:
        return "Unverified", ["Missing an audit source or a local price entry."]
    url, parse = _SOURCES[key]
    try:
        changes = _compare(MODEL_PRICES[key], parse(_fetch(url)))
    except (OSError, ValueError) as exc:
        return "Unverified", [str(exc)]
    return ("Price differences", changes) if changes else ("Rates match", [])


def main() -> int:
    """Print a Markdown audit and flag any findings in the workflow result."""
    report = ["# Model price audit", "", f"Local price version {PRICE_VERSION}.", ""]
    clean = True
    for key in sorted(MODEL_PRICES.keys() | set(MODEL_ROUTES.values())):
        status, details = _audit_model(key)
        clean &= status == "Rates match"
        source = f" · [Official source]({_SOURCES[key][0]})" if key in _SOURCES else ""
        report.append(f"- **{'/'.join(key)}** · {status}{source}")
        report.extend(f"  - {detail}" for detail in details)
    markdown = "\n".join(report) + "\n"
    print(markdown, end="")
    if summary := os.getenv("GITHUB_STEP_SUMMARY"):
        with Path(summary).open("a", encoding="utf-8") as output:
            output.write(markdown)
    return 0 if clean else 1


if __name__ == "__main__":
    raise SystemExit(main())
