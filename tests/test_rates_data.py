"""Invariants and headline prices of the real `src/ai_usage_cost/rates.json`.

Structural checks run over the raw JSON and through `RateTable.load`; the cost tests price real
`TokenUsage` through `price_event` with explicit token counts and the arithmetic in comments.
"""

from __future__ import annotations

import json
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import pytest

from ai_usage_cost.models import CostBreakdown, TokenUsage, UsageEvent
from ai_usage_cost.pricing import BUILTIN_PREFIXES, DEFAULT_RATES_PATH, RateTable, price_event

M = 1_000_000
RAW: dict[str, Any] = json.loads(DEFAULT_RATES_PATH.read_text("utf-8"))
ROWS: list[dict[str, Any]] = RAW["models"]
TABLE = RateTable.load()
FIXTURES = Path(__file__).parent / "fixtures"

# Rows whose vendor page states no context window (the page lists price only). Left unset
# rather than guessed; the dashboard then shows context occupancy as unavailable.
CONTEXT_WINDOW_UNSTATED = frozenset(
    {
        "glm-5.1",
        "glm-5",
        "glm-4.6",
        # OpenAI has no model page for the Rosalind rows
        "gpt-6-rosalind",
        "gpt-rosalind-research",
        "gpt-rosalind-discovery",
    }
)

# Rows with `verified: null`: the vendor no longer lists them on its pricing page, so the
# historical price kept from the previous table could not be re-read. Retired by Anthropic.
UNVERIFIED_ROWS = frozenset(
    {
        "claude-3-7-sonnet",
        "claude-3-5-sonnet",
        "claude-3-5-haiku",
        "claude-3-opus",
        "claude-3-haiku",
        # OpenAI shut these down; the pricing page no longer lists them (deprecations page).
        "gpt-5",
        "gpt-5-mini",
        "gpt-5-nano",
        "gpt-5-pro",
        "o3",
        "o3-pro",
        "o3-mini",
        "o4-mini",
        "gpt-4.1-nano",
        "gpt-5-codex",
        "gpt-5.1-codex",
        "gpt-5.1-codex-max",
        "gpt-5.1-codex-mini",
        "gpt-5.2-codex",
        # Google no longer lists these on its pricing page; requests route to a replacement.
        "gemini-3.7-flash",
        "gemini-3.5-flash",
        "gemini-2.5-pro",
        "gemini-2.5-flash",
    }
)

# v1 `match` keys that were re-keyed to the vendor's real id: key -> successor row.
REKEYED = {
    "grok-build": "grok-build-0.1",
    "mistral-medium-3.5": "mistral-medium-3-5",
    "mistral-large-3": "mistral-large-2512",
    "mistral-small-4": "mistral-small-2603",
    "codestral": "codestral-2508",
    "ministral-14b": "ministral-14b-2512",
    "ministral-8b": "ministral-8b-2512",
    "ministral-3b": "ministral-3b-2512",
    "amazon-nova-2-lite": "nova-2-lite",
    "amazon-nova-premier": "nova-premier",
    "amazon-nova-pro": "nova-pro",
    "amazon-nova-lite": "nova-lite",
    "amazon-nova-micro": "nova-micro",
}

CACHE_FIELDS = ("cache_read", "cache_write_5m", "cache_write_1h")
PRICE_FIELDS = ("input", "output", *CACHE_FIELDS)


def _price_sets(row: dict[str, Any]) -> list[tuple[str, dict[str, Any]]]:
    """Every PriceSet-shaped dict in a row (top level, variants, bands, peak, periods)."""
    found: list[tuple[str, dict[str, Any]]] = []

    def collect(path: str, block: dict[str, Any]) -> None:
        found.append((path, block))
        for tier, variant in (block.get("variants") or {}).items():
            found.append((f"{path}.variants.{tier}", variant))
        for band in block.get("bands") or []:
            collect(f"{path}.bands[{band['min_input_tokens']}]", band)
        if block.get("peak"):
            found.append((f"{path}.peak", block["peak"]))

    top = {k: v for k, v in row.items() if k != "periods"}
    collect(row["match"], top)
    for period in row.get("periods") or []:
        collect(f"{row['match']}.period[{period.get('from')}]", period)
    return found


def _when(text: str) -> datetime:
    return datetime.fromisoformat(text).replace(tzinfo=UTC)


def cost(
    model: str,
    when: str = "2026-10-01T12:00:00",
    tier: str = "standard",
    **tokens: int,
) -> CostBreakdown:
    event = UsageEvent(
        source="claude-code",
        client="claude-code",
        timestamp=_when(when),
        model=model,
        session_id="s1",
        tokens=TokenUsage(**tokens),
        tier=tier,
    )
    breakdown, state = price_event(event, TABLE)
    assert state == "priced"
    assert breakdown is not None
    return breakdown


# ---------------------------------------------------------------- structure


def test_the_shipped_table_loads_and_has_rows() -> None:
    table = RateTable.load()
    assert len(table.models) == len(ROWS) > 100


def test_every_row_provider_is_declared() -> None:
    declared = set(RAW["providers"])
    assert {row["provider"] for row in ROWS} <= declared
    assert RAW["providers"]["local"] == {"free": True}


def test_every_row_cites_a_vendor_url() -> None:
    for row in ROWS:
        assert str(row.get("source", "")).startswith("https://"), row["match"]


def test_every_row_has_a_valid_status() -> None:
    for row in ROWS:
        assert row.get("status") in {"ga", "preview", "retired"}, row["match"]


def test_verified_is_a_date_or_an_allow_listed_null() -> None:
    nulls = set()
    for row in ROWS:
        assert "verified" in row, row["match"]
        if row["verified"] is None:
            nulls.add(row["match"])
        else:
            date.fromisoformat(row["verified"])
    assert nulls == UNVERIFIED_ROWS
    for match in UNVERIFIED_ROWS:
        assert next(r for r in ROWS if r["match"] == match)["status"] == "retired"


def test_context_window_is_present_except_the_allow_list() -> None:
    missing = {row["match"] for row in ROWS if row.get("context_window") is None}
    assert missing == CONTEXT_WINDOW_UNSTATED


def test_as_of_is_the_oldest_verified_date() -> None:
    assert RAW["as_of"] == min(row["verified"] for row in ROWS if row["verified"])


def test_no_duplicate_match_keys_and_keys_are_lowercase() -> None:
    keys = [row["match"] for row in ROWS]
    assert len(keys) == len(set(keys))
    assert all(key == key.lower() for key in keys)


def test_unpriced_entries_do_not_duplicate_a_row() -> None:
    keys = {row["match"] for row in ROWS}
    unpriced = [entry["match"] for entry in RAW["unpriced_models"]]
    assert len(unpriced) == len(set(unpriced))
    assert not keys & set(unpriced)
    for entry in RAW["unpriced_models"]:
        assert entry["note"]
        assert entry.get("status") in {None, "watchlist", "no_list_price"}


def test_file_prefixes_do_not_repeat_the_builtins() -> None:
    builtin = {entry.prefix for entry in BUILTIN_PREFIXES}
    assert not {entry["prefix"] for entry in RAW["prefixes"]} & builtin


def test_every_v1_key_is_kept_or_explicitly_rekeyed() -> None:
    v1 = json.loads((FIXTURES / "rates_v1.json").read_text("utf-8"))
    keys = {row["match"] for row in ROWS}
    for row in v1["models"]:
        key = row["match"]
        if key in REKEYED:
            assert key not in keys
            assert REKEYED[key] in keys
        else:
            assert key in keys, f"v1 row {key} vanished"


def test_periods_are_ascending_and_do_not_overlap() -> None:
    for row in ROWS:
        previous_end: date | None = None
        for index, period in enumerate(row.get("periods") or []):
            start = date.fromisoformat(period["from"]) if period.get("from") else date.min
            end = date.fromisoformat(period["until"]) if period.get("until") else date.max
            assert start < end, row["match"]
            if index:
                assert previous_end is not None
                assert start >= previous_end, f"{row['match']} periods overlap or are unordered"
            previous_end = end


def test_periods_restate_every_field_the_row_has_for_that_window() -> None:
    # A period that omits cache prices, variants, bands or peak KEEPS the row's value, so a
    # stale current-day figure would leak into the old window. Each period must write the
    # field (an empty list/dict or null meaning "none/derived in this window").
    checked = 0
    for row in ROWS:
        for period in row.get("periods") or []:
            checked += 1
            for name in CACHE_FIELDS:
                if row.get(name) is not None:
                    assert name in period, f"{row['match']} period omits {name}"
            for name in ("variants", "bands"):
                if row.get(name):
                    assert name in period, f"{row['match']} period omits {name}"
            if row.get("peak"):
                assert "peak" in period, f"{row['match']} period omits peak"
    assert checked >= 7


def test_bands_are_strictly_ascending() -> None:
    for row in ROWS:
        blocks = [row, *(row.get("periods") or [])]
        for block in blocks:
            thresholds = [band["min_input_tokens"] for band in block.get("bands") or []]
            assert thresholds == sorted(set(thresholds)), row["match"]
            assert all(isinstance(t, int) and t > 0 for t in thresholds)


def test_peak_windows_are_valid() -> None:
    peaks = [
        (row["match"], peak) for row in ROWS for _, peak in _price_sets(row) if "weekdays" in peak
    ]
    assert peaks
    for match, peak in peaks:
        assert peak["weekdays"], match
        assert all(isinstance(day, int) and 0 <= day <= 6 for day in peak["weekdays"]), match
        assert peak["utc_hours"], match
        for start, end in peak["utc_hours"]:
            assert 0 <= start < end <= 24, match


def test_all_prices_are_non_negative_numbers() -> None:
    for row in ROWS:
        for path, block in _price_sets(row):
            for name in PRICE_FIELDS:
                value = block.get(name)
                if value is None:
                    continue
                assert isinstance(value, int | float), f"{path}.{name}"
                assert not isinstance(value, bool), f"{path}.{name}"
                assert value >= 0, f"{path}.{name}"


def test_cache_figures_are_numbers_or_null_never_strings() -> None:
    for row in ROWS:
        for path, block in _price_sets(row):
            for name in CACHE_FIELDS:
                if name in block:
                    value = block[name]
                    assert value is None or (
                        isinstance(value, int | float) and not isinstance(value, bool)
                    ), f"{path}.{name}={value!r}"


def test_variant_tiers_are_known() -> None:
    allowed = {"fast", "priority", "flex", "batch", "ultrafast"}
    for row in ROWS:
        for path, block in _price_sets(row):
            assert set(block.get("variants") or {}) <= allowed, path


# ---------------------------------------------------------------- resolve cases

CASES = json.loads((FIXTURES / "rates_resolve_cases.json").read_text("utf-8"))


def test_resolve_cases_cover_every_expected_kind() -> None:
    assert {case["expect_kind"] for case in CASES} == {"exact", "suffix", "estimated", "none"}
    ids = [case["id"] for case in CASES]
    assert len(ids) == len(set(ids))


@pytest.mark.parametrize("case", CASES, ids=[case["id"] for case in CASES])
def test_model_ids_resolve_to_the_expected_row_and_kind(case: dict[str, Any]) -> None:
    found = TABLE.match_of(case["id"])
    assert found.kind == case["expect_kind"]
    assert found.match == case["expect_match"]


# ---------------------------------------------------------------- hand-computed costs


def test_claude_opus_5_5_standard_and_fast() -> None:
    usage = {
        "uncached_input": M,
        "cache_read": M,
        "cache_write_5m": M,
        "cache_write_1h": M,
        "output": M,
    }
    # standard 4 + read 0.20 + 5m write 5.00 + 1h write 8.00 + output 20 = 37.20
    assert cost("claude-opus-5-5", **usage).total == pytest.approx(37.20)
    # fast 8/40, read 0.40, writes 10.00 and 16.00: 8 + 0.40 + 10 + 16 + 40 = 74.40
    assert cost("claude-opus-5-5", tier="fast", **usage).total == pytest.approx(74.40)


def test_claude_sonnet_5_5() -> None:
    # 2 + read 0.20 + 5m write 2.50 + 1h write 4.00 + output 10 = 18.70
    total = cost(
        "claude-sonnet-5-5",
        uncached_input=M,
        cache_read=M,
        cache_write_5m=M,
        cache_write_1h=M,
        output=M,
    ).total
    assert total == pytest.approx(18.70)


def test_claude_sonnet_5_5_cache_read_halved_on_2026_10_07() -> None:
    reads = {"uncached_input": 0, "cache_read": M, "output": 0}
    # Anthropic release notes 2026-10-07: cache reads went from $0.20 to $0.10 (0.05x input);
    # writes and every other price unchanged. The dated period keeps older history at $0.20.
    assert cost("claude-sonnet-5-5", "2026-10-06T23:00:00", **reads).total == pytest.approx(0.20)
    assert cost("claude-sonnet-5-5", "2026-10-07T00:00:00", **reads).total == pytest.approx(0.10)
    writes = {"cache_write_5m": M, "cache_write_1h": M}
    assert cost("claude-sonnet-5-5", "2026-10-06T23:00:00", **writes).total == pytest.approx(6.50)
    assert cost("claude-sonnet-5-5", "2026-10-07T00:00:00", **writes).total == pytest.approx(6.50)


def test_claude_fable_5_2_has_its_own_row() -> None:
    for model in ("claude-fable-5-2", "claude-mythos-5-2"):
        found = TABLE.lookup(model)
        assert found is not None and found.match_kind == "exact", model
        # 1M in x 8 + 1M out x 40 = 48.00 (not the Fable 5.1 price of 10 and 50)
        assert cost(model, "2026-12-01T12:00:00", uncached_input=M, output=M).total == (
            pytest.approx(48.00)
        )
        # cache read 0.20, 5m write 10, 1h write 16
        cached = cost(
            model,
            "2026-12-01T12:00:00",
            cache_read=M,
            cache_write_5m=M,
            cache_write_1h=M,
        )
        assert (cached.cache_read, cached.cache_write) == pytest.approx((0.20, 26.00))
        # fast 16 in / 80 out
        fast = cost(model, "2026-12-01T12:00:00", "fast", uncached_input=M, output=M)
        assert fast.total == pytest.approx(96.00)


@pytest.mark.parametrize(
    ("tokens", "expected"),
    [
        pytest.param({"uncached_input": 100_000}, (0.01, 0.0, 0.0, 0.01), id="100000-base"),
        pytest.param(
            {"uncached_input": 15_000, "cache_read": 90_000, "output": 1_000},
            (0.0075, 0.0045, 0.0025, 0.0145),
            id="105000-over",
        ),
    ],
)
def test_claude_haiku_5_5_band_threshold(
    tokens: dict[str, int], expected: tuple[float, float, float, float]
) -> None:
    # Base up to 100,000 prompt tokens: 0.10 in, 0.50 out, 0.01 read. Over it the WHOLE request
    # bills the band: 0.50 in, 2.50 out, 0.05 read (total input counts cache reads too).
    found = TABLE.lookup("claude-haiku-5-5")
    assert found is not None and found.match_kind == "exact"
    result = cost("claude-haiku-5-5", "2026-12-01T12:00:00", **tokens)
    assert (result.uncached_input, result.cache_read, result.output, result.total) == (
        pytest.approx(expected)
    )


def test_claude_haiku_5_5_batch_and_cache_writes_follow_the_page() -> None:
    writes = {"cache_write_5m": M, "cache_write_1h": M}
    # base (100,000 total input): 50,000 x 0.125 + 50,000 x 0.20 per M = 0.00625 + 0.01
    small = {"cache_write_5m": 50_000, "cache_write_1h": 50_000}
    assert cost("claude-haiku-5-5", "2026-12-01T12:00:00", **small).cache_write == (
        pytest.approx(0.01625)
    )
    # over 100,000 prompt tokens the page lists 0.625 and 1.00 per M
    over = cost("claude-haiku-5-5", "2026-12-01T12:00:00", uncached_input=100_001, **writes)
    assert over.cache_write == pytest.approx(0.625 + 1.00)
    # batch halves the base price: (50,000 x 0.10 + 50,000 x 0.50) per M x 0.5 = 0.015
    base = cost(
        "claude-haiku-5-5",
        "2026-12-01T12:00:00",
        "batch",
        uncached_input=50_000,
        output=50_000,
    )
    assert base.total == pytest.approx(0.015)
    # and the band: (200,000 x 0.50 + 100,000 x 2.50) per M x 0.5 = 0.175
    banded = cost(
        "claude-haiku-5-5",
        "2026-12-01T12:00:00",
        "batch",
        uncached_input=200_000,
        output=100_000,
    )
    assert banded.total == pytest.approx(0.175)


def test_claude_sonnet_4_5_is_retired_on_2026_11_30() -> None:
    row = next(r for r in ROWS if r["match"] == "claude-sonnet-4-5")
    assert row["status"] == "retired"
    assert row["retired"] == "2026-11-30"
    # retired rows keep pricing history
    assert cost("claude-sonnet-4-5", "2026-06-01T12:00:00", uncached_input=M).total == (
        pytest.approx(3.0)
    )


def test_anthropic_rows_cite_platform_claude_com() -> None:
    anthropic = [row for row in ROWS if row["provider"] == "anthropic"]
    assert len(anthropic) >= 20
    for row in anthropic:
        host = row["source"].split("/")[2]
        assert host == "platform.claude.com", (row["match"], row["source"])


def test_gpt_6_sol_short_context_versus_the_long_context_band() -> None:
    # short (input_total 200,000 <= 272,000): 0.1M x 2 + 0.1M x 0.20 + 0.01M x 10
    #   = 0.20 + 0.02 + 0.10 = 0.32
    short = cost("gpt-6-sol", uncached_input=100_000, cache_read=100_000, output=10_000)
    assert short.total == pytest.approx(0.32)
    # 300,000 input > 272,000: the WHOLE request bills the band, 4 in / 15 out:
    #   0.3M x 4 + 0.01M x 15 = 1.20 + 0.15 = 1.35 (marginal billing would give 0.6 + ... )
    long = cost("gpt-6-sol", uncached_input=300_000, output=10_000)
    assert long.total == pytest.approx(1.35)
    # the threshold itself: 272,000 is short (2 x 0.272 = 0.544), 272,001 is long
    # (4 x 0.272001 = 1.088004)
    assert cost("gpt-6-sol", uncached_input=272_000).total == pytest.approx(0.544)
    assert cost("gpt-6-sol", uncached_input=272_001).total == pytest.approx(1.088004)


def test_gpt_5_6_sol_before_and_after_the_2026_08_21_cut() -> None:
    # 50K + 50K + 50K = 150,000 input (short context), 100K output.
    usage = {
        "uncached_input": 50_000,
        "cache_read": 50_000,
        "cache_write_5m": 50_000,
        "output": 100_000,
    }
    # before the cut (period 5/30, read 0.50, 5m write derived 1.25 x 5 = 6.25):
    #   0.05 x 5 + 0.05 x 0.50 + 0.05 x 6.25 + 0.1 x 30 = 0.25 + 0.025 + 0.3125 + 3.0 = 3.5875
    before = cost("gpt-5.6-sol", when="2026-08-20T23:59:59", **usage)
    assert before.total == pytest.approx(3.5875)
    # from 2026-08-21 (4/20, read 0.40, write 5.00):
    #   0.05 x 4 + 0.05 x 0.40 + 0.05 x 5 + 0.1 x 20 = 0.2 + 0.02 + 0.25 + 2.0 = 2.47
    after = cost("gpt-5.6-sol", when="2026-08-21T00:00:00", **usage)
    assert after.total == pytest.approx(2.47)
    # pre-cut tier and long-context tables were never published: no >272K band in the window
    # (300,000 x 5 = 1.50, not the current 8/M long rate) and a flex event falls back to standard
    long = cost("gpt-5.6-sol", when="2026-08-20T12:00:00", uncached_input=300_000)
    assert long.total == pytest.approx(1.5)
    # (the flex tier was never published then: the request gets no price at all)
    flex_event = UsageEvent(
        source="claude-code",
        client="claude-code",
        timestamp=_when("2026-08-20T12:00:00"),
        model="gpt-5.6-sol",
        session_id="s1",
        tokens=TokenUsage(uncached_input=100_000),
        tier="flex",
    )
    assert price_event(flex_event, TABLE) == (None, "tier_unpriced")
    # the `gpt-5.6` alias follows Sol
    assert cost("gpt-5.6", when="2026-08-20T12:00:00", **usage).total == pytest.approx(3.5875)


def test_gpt_6_astra_ultrafast() -> None:
    usage = {
        "uncached_input": 50_000,
        "cache_read": 50_000,
        "cache_write_5m": 50_000,
        "output": 10_000,
    }
    # input_total 150,000 (short context). Standard 10/1.00/12.50/50:
    #   0.05 x 10 + 0.05 x 1 + 0.05 x 12.5 + 0.01 x 50 = 0.5 + 0.05 + 0.625 + 0.5 = 1.675
    assert cost("gpt-6-astra", **usage).total == pytest.approx(1.675)
    # ultrafast 60/6/75/300: 0.05 x 60 + 0.05 x 6 + 0.05 x 75 + 0.01 x 300
    #   = 3 + 0.3 + 3.75 + 3 = 10.05
    assert cost("gpt-6-astra", tier="ultrafast", **usage).total == pytest.approx(10.05)


# ------------------------------------- OpenAI, read from developers.openai.com on 2026-12-12
# Prices per 1M tokens, short context (up to 272,000 input tokens), as printed on the pricing page:
# (input, output, cached input, 30m write, 12h write). The page prints the 12h write for the
# flagship rows and every specialized row as 2x the 30m write; None = the page lists no write.
OPENAI_STANDARD: dict[str, tuple[float, float, float, float | None, float | None]] = {
    "gpt-6.3-astra": (8, 40, 0.4, 10, 20),
    "gpt-6.2-astra": (8, 40, 0.4, 10, 20),
    "gpt-6.2-sol": (2, 10, 0.1, 2.5, 5),
    "gpt-6.1-terra": (1, 5, 0.05, 1.25, 2.5),
    "gpt-6-luna": (0.1, 0.5, 0.01, 0.125, 0.25),
    "gpt-6-astra": (10, 50, 1, 12.5, 25),
    "gpt-6.1-sol": (2, 10, 0.1, 2.5, 5),
    "gpt-6-sol": (2, 10, 0.2, 2.5, 5),
    "gpt-5.6-terra": (2, 12, 0.2, 2.5, 5),
    "gpt-5.6-luna": (0.2, 1.2, 0.02, 0.25, 0.5),
    "gpt-6-cyber": (20, 100, 2, 25, 50),
    "gpt-5.6-cyber": (12.5, 75, 1.25, 15.625, 31.25),
    "gpt-6-rosalind": (10, 50, 1, 12.5, 25),
    "gpt-rosalind-research": (5, 25, 0.5, None, None),
    "gpt-rosalind-discovery": (5, 25, 0.5, None, None),
    "gpt-6.2-astra-law": (8, 40, 0.4, 10, 20),
    "gpt-6-astra-law": (10, 50, 1, None, None),
    "gpt-6.3-astra-healthcare": (8, 40, 0.4, 10, 20),
    "gpt-6.2-astra-healthcare": (8, 40, 0.4, 10, 20),
    "gpt-6.2-sol-healthcare": (2, 10, 0.1, 2.5, 5),
    "gpt-6-astra-healthcare": (10, 50, 1, None, None),
    "gpt-6.1-sol-healthcare": (2, 10, 0.1, None, None),
    "gpt-6.1-terra-healthcare": (1, 5, 0.05, 1.25, 2.5),
    "gpt-6-luna-healthcare": (0.1, 0.5, 0.01, 0.125, 0.25),
}
# Fast mode (the page renamed Priority processing on 2026-07-30): input, output, cached input.
OPENAI_FAST: dict[str, tuple[float, float, float]] = {
    "gpt-6.3-astra": (16, 80, 0.8),
    "gpt-6.2-astra": (16, 80, 0.8),
    "gpt-6.2-sol": (4, 20, 0.2),
    "gpt-6.1-terra": (2, 10, 0.1),
    "gpt-6-luna": (0.2, 1, 0.02),
    "gpt-6-astra": (20, 100, 2),
    "gpt-6.1-sol": (4, 20, 0.2),
    "gpt-6-sol": (4, 20, 0.4),
    "gpt-5.6-terra": (4, 24, 0.4),
    "gpt-5.6-luna": (0.4, 2.4, 0.04),
    "gpt-6.3-astra-healthcare": (16, 80, 0.8),
    "gpt-6.2-astra-healthcare": (16, 80, 0.8),
    "gpt-6.2-sol-healthcare": (4, 20, 0.2),
    "gpt-6-astra-healthcare": (20, 100, 2),
    "gpt-6.1-sol-healthcare": (4, 20, 0.2),
    "gpt-6.1-terra-healthcare": (2, 10, 0.1),
    "gpt-6-luna-healthcare": (0.2, 1, 0.02),
}
# Batch halves every Standard price on the page; Flex is not offered on these three rows.
OPENAI_BATCH_ONLY = ("gpt-6.3-astra", "gpt-6.2-astra", "gpt-6.2-sol")
# Long context (over 272,000 input tokens): the page prints these for the specialized rows;
# the flagship rows follow the same rule, 2x input, cached input and writes and 1.5x output.
OPENAI_LONG_PRINTED: dict[str, tuple[float, float, float]] = {
    "gpt-6-cyber": (40, 150, 4),
    "gpt-6-rosalind": (20, 75, 2),
    "gpt-6.2-astra-law": (16, 60, 0.8),
    "gpt-6-astra-law": (20, 75, 2),
    "gpt-6.3-astra-healthcare": (16, 60, 0.8),
    "gpt-6.2-astra-healthcare": (16, 60, 0.8),
    "gpt-6.2-sol-healthcare": (4, 15, 0.2),
    "gpt-6-astra-healthcare": (20, 75, 2),
    "gpt-6.1-sol-healthcare": (4, 15, 0.2),
    "gpt-6.1-terra-healthcare": (2, 7.5, 0.1),
    "gpt-6-luna-healthcare": (0.2, 0.75, 0.02),
}
OPENAI_LONG_BY_RULE = (
    "gpt-6.3-astra",
    "gpt-6.2-astra",
    "gpt-6.2-sol",
    "gpt-6.1-terra",
    "gpt-6-luna",
)
# Shut down on the date OpenAI's deprecations page gives; the row keeps its price history.
OPENAI_RETIRED: dict[str, tuple[str, float]] = {
    "gpt-5": ("2026-12-11", 1.25),
    "gpt-5-mini": ("2026-12-11", 0.25),
    "gpt-5-nano": ("2026-12-11", 0.05),
    "gpt-5-pro": ("2026-12-11", 15),
    "o3": ("2026-12-11", 2),
    "o3-pro": ("2026-12-11", 20),
    "o3-mini": ("2026-10-23", 1.1),
    "o4-mini": ("2026-10-23", 1.1),
    "gpt-4.1-nano": ("2026-10-23", 0.1),
    "gpt-5-codex": ("2026-07-23", 1.25),
    "gpt-5.1-codex": ("2026-07-23", 1.25),
    "gpt-5.1-codex-max": ("2026-07-23", 1.25),
    "gpt-5.1-codex-mini": ("2026-07-23", 0.25),
    "gpt-5.2-codex": ("2026-07-23", 1.75),
}
OPENAI_READ_ON = "2026-12-12"
PAGE_DAY = "2026-12-12T12:00:00"


def _per_million(model: str, tier: str, field: str, when: str = PAGE_DAY) -> float:
    """USD per 1M tokens of one token kind, priced as a 100,000 token request (short context)."""
    tokens = 100_000
    return cost(model, when, tier, **{field: tokens}).total * M / tokens


@pytest.mark.parametrize("model", sorted(OPENAI_STANDARD))
def test_openai_standard_prices_match_the_page(model: str) -> None:
    found = TABLE.lookup(model)
    assert found is not None and found.match_kind == "exact", model
    price_in, price_out, cached, write_30m, write_12h = OPENAI_STANDARD[model]
    assert _per_million(model, "standard", "uncached_input") == pytest.approx(price_in)
    assert _per_million(model, "standard", "output") == pytest.approx(price_out)
    assert _per_million(model, "standard", "cache_read") == pytest.approx(cached)
    if write_30m is not None:
        assert _per_million(model, "standard", "cache_write_5m") == pytest.approx(write_30m)
        assert _per_million(model, "standard", "cache_write_1h") == pytest.approx(write_12h)


@pytest.mark.parametrize("model", sorted(OPENAI_FAST))
def test_openai_fast_prices_match_the_page(model: str) -> None:
    price_in, price_out, cached = OPENAI_FAST[model]
    # Codex logs write the request tier `priority`; the page renamed it Fast: both price alike.
    for tier in ("fast", "priority"):
        assert _per_million(model, tier, "uncached_input") == pytest.approx(price_in), tier
        assert _per_million(model, tier, "output") == pytest.approx(price_out), tier
        assert _per_million(model, tier, "cache_read") == pytest.approx(cached), tier


@pytest.mark.parametrize("model", sorted(OPENAI_STANDARD))
def test_openai_batch_halves_every_standard_price(model: str) -> None:
    standard = OPENAI_STANDARD[model]
    assert _per_million(model, "batch", "uncached_input") == pytest.approx(standard[0] / 2)
    assert _per_million(model, "batch", "output") == pytest.approx(standard[1] / 2)
    assert _per_million(model, "batch", "cache_read") == pytest.approx(standard[2] / 2)


@pytest.mark.parametrize("model", ["gpt-5.6-sol", "gpt-6.1-terra", "gpt-6-luna", "gpt-6-sol"])
def test_openai_flex_rows_charge_the_batch_price(model: str) -> None:
    standard = TABLE.lookup(model)
    assert standard is not None
    flex_in = _per_million(model, "flex", "uncached_input")
    assert flex_in == pytest.approx(_per_million(model, "batch", "uncached_input"))


@pytest.mark.parametrize("model", OPENAI_BATCH_ONLY)
def test_openai_batch_only_rows_have_no_flex_price(model: str) -> None:
    event = UsageEvent(
        source="codex",
        client="codex",
        timestamp=_when(PAGE_DAY),
        model=model,
        session_id="s1",
        tokens=TokenUsage(uncached_input=1000),
        tier="flex",
    )
    assert price_event(event, TABLE) == (None, "tier_unpriced")


def test_gpt_6_2_sol_long_context_band() -> None:
    # 272,000 input tokens is short (2 per M); 272,001 bills the WHOLE request at the band:
    # 2x input, 1.5x output, 2x cached input and cache writes.
    assert cost("gpt-6.2-sol", PAGE_DAY, uncached_input=272_000).total == pytest.approx(0.544)
    assert cost("gpt-6.2-sol", PAGE_DAY, uncached_input=272_001).total == pytest.approx(1.088004)
    # one request, input_total 300,000: 0.2M x 4 + 0.1M read x 0.20 + 0.01M out x 15
    long = cost("gpt-6.2-sol", PAGE_DAY, uncached_input=200_000, cache_read=100_000, output=10_000)
    assert long.total == pytest.approx(0.2 * 4 + 0.1 * 0.2 + 0.01 * 15)
    write = cost("gpt-6.2-sol", PAGE_DAY, cache_write_5m=150_000, cache_write_1h=150_000)
    assert write.total == pytest.approx(0.15 * 5 + 0.15 * 10)


@pytest.mark.parametrize("model", OPENAI_LONG_BY_RULE)
def test_openai_flagship_long_context_follows_the_two_and_one_and_a_half_rule(model: str) -> None:
    price_in, price_out, cached, _, _ = OPENAI_STANDARD[model]
    long_in = cost(model, PAGE_DAY, uncached_input=272_001).total * M / 272_001
    assert long_in == pytest.approx(2 * price_in)
    both = cost(model, PAGE_DAY, uncached_input=272_001, output=100_000)
    assert (both.total - both.uncached_input) * M / 100_000 == pytest.approx(1.5 * price_out)
    read = cost(model, PAGE_DAY, cache_read=272_001).total * M / 272_001
    assert read == pytest.approx(2 * cached)


@pytest.mark.parametrize("model", sorted(OPENAI_LONG_PRINTED))
def test_openai_specialized_long_context_prices_match_the_page(model: str) -> None:
    long_in, long_out, long_cached = OPENAI_LONG_PRINTED[model]
    assert cost(model, PAGE_DAY, uncached_input=272_001).total * M / 272_001 == (
        pytest.approx(long_in)
    )
    both = cost(model, PAGE_DAY, uncached_input=272_001, output=100_000)
    assert (both.total - both.uncached_input) * M / 100_000 == pytest.approx(long_out)
    assert cost(model, PAGE_DAY, cache_read=272_001).total * M / 272_001 == (
        pytest.approx(long_cached)
    )


def test_gpt_5_6_sol_promotion_ends_2026_11_30() -> None:
    usage = {
        "uncached_input": 50_000,
        "cache_read": 50_000,
        "cache_write_5m": 50_000,
        "output": 100_000,
    }
    # to 2026-11-30 inclusive: 4 in, 0.40 read, 5 write, 20 out
    #   0.05 x 4 + 0.05 x 0.40 + 0.05 x 5 + 0.1 x 20 = 0.2 + 0.02 + 0.25 + 2.0 = 2.47
    assert cost("gpt-5.6-sol", "2026-11-20T12:00:00", **usage).total == pytest.approx(2.47)
    assert cost("gpt-5.6-sol", "2026-11-30T23:59:59", **usage).total == pytest.approx(2.47)
    # from 2026-12-01: 5 in, 0.50 read, 6.25 write, 30 out
    #   0.05 x 5 + 0.05 x 0.5 + 0.05 x 6.25 + 0.1 x 30 = 0.25 + 0.025 + 0.3125 + 3.0 = 3.5875
    assert cost("gpt-5.6-sol", "2026-12-01T00:00:00", **usage).total == pytest.approx(3.5875)
    assert cost("gpt-5.6-sol", "2026-12-05T12:00:00", **usage).total == pytest.approx(3.5875)
    # the promotional window kept its tiers and its long context band
    assert cost("gpt-5.6-sol", "2026-11-20T12:00:00", uncached_input=300_000).total == (
        pytest.approx(2.4)
    )
    assert cost("gpt-5.6-sol", "2026-12-05T12:00:00", uncached_input=300_000).total == (
        pytest.approx(3.0)
    )
    # Fast mode from 2026-12-01 is 10 in / 60 out, batch 2.5 / 15
    assert _per_million("gpt-5.6-sol", "fast", "output", "2026-12-05T12:00:00") == (
        pytest.approx(60)
    )
    assert _per_million("gpt-5.6-sol", "batch", "output", "2026-12-05T12:00:00") == (
        pytest.approx(15)
    )
    # the `gpt-5.6` alias follows Sol
    assert cost("gpt-5.6", "2026-12-05T12:00:00", **usage).total == pytest.approx(3.5875)


@pytest.mark.parametrize("model", sorted(OPENAI_RETIRED))
def test_gpt_5_is_retired_and_still_prices_its_history(model: str) -> None:
    shut_down, price_in = OPENAI_RETIRED[model]
    row = next(r for r in ROWS if r["match"] == model)
    assert row["status"] == "retired", model
    assert row["retired"] == shut_down, model
    # a request dated before the shutdown is still priced from the row
    found = TABLE.lookup(model)
    assert found is not None and found.match_kind == "exact"
    assert _per_million(model, "standard", "uncached_input", "2026-06-01T12:00:00") == (
        pytest.approx(price_in)
    )


def test_openai_rows_cite_developers_openai_com() -> None:
    openai = [row for row in ROWS if row["provider"] == "openai"]
    assert len(openai) >= 40
    for row in openai:
        assert row["source"].split("/")[2] == "developers.openai.com", (row["match"], row["source"])


def test_openai_rows_are_verified_the_day_they_were_read() -> None:
    for row in (r for r in ROWS if r["provider"] == "openai"):
        if row["status"] == "retired":
            # off the pricing page: the old price is kept, nothing to re-read
            assert row["verified"] is None, row["match"]
        else:
            assert row["verified"] == OPENAI_READ_ON, row["match"]


@pytest.mark.parametrize("model", ["gemini-3.8-flash", "gemini-3.6-flash"])
def test_gemini_3_8_flash_introductory_price_ends_after_2026_12_31(model: str) -> None:
    usage = {"uncached_input": M, "cache_read": M, "output": M}
    # intro 0.75 + read 0.075 + out 3.75 = 4.575
    intro = cost(model, when="2026-12-31T23:59:59", **usage)
    assert intro.total == pytest.approx(4.575)
    # from 2027-01-01: 1.50 + 0.15 + 7.50 = 9.15
    later = cost(model, when="2027-01-01T00:00:00", **usage)
    assert later.total == pytest.approx(9.15)
    # the tiers double with it: flex 0.375 -> 0.75 in, priority 1.35 -> 2.70 in
    for tier, before, after in (("flex", 0.375, 0.75), ("priority", 1.35, 2.70)):
        assert _per_million(model, tier, "uncached_input", "2026-12-31T12:00:00") == (
            pytest.approx(before)
        )
        assert _per_million(model, tier, "uncached_input", "2027-01-02T12:00:00") == (
            pytest.approx(after)
        )


# Gemini 4, read from ai.google.dev on 2026-12-12 (per 1M tokens): Standard, then Batch and Flex
# (the same price), then Priority; each as (input, output, cached input). No long context band.
GEMINI_4: dict[str, tuple[tuple[float, float, float], ...]] = {
    "gemini-4-carbon": ((4, 20, 0.2), (2, 10, 0.1), (7.2, 36, 0.36)),
    "gemini-4-neon": ((3, 15, 0.15), (1.5, 7.5, 0.075), (5.4, 27, 0.27)),
    "gemini-4-hydrogen": ((1.5, 7.5, 0.075), (0.75, 3.75, 0.0375), (2.7, 13.5, 0.135)),
    "gemini-4-argon": ((4, 20, 0.2), (2, 10, 0.1), (7.2, 36, 0.36)),
}


@pytest.mark.parametrize("model", sorted(GEMINI_4))
def test_gemini_4_rows_match_the_page(model: str) -> None:
    found = TABLE.lookup(model)
    assert found is not None and found.match_kind == "exact", model
    standard, batch, priority = GEMINI_4[model]
    for tier, prices in (
        ("standard", standard),
        ("batch", batch),
        ("flex", batch),
        ("priority", priority),
    ):
        price_in, price_out, cached = prices
        when = "2026-12-01T12:00:00"
        assert _per_million(model, tier, "uncached_input", when) == pytest.approx(price_in), tier
        assert _per_million(model, tier, "output", when) == pytest.approx(price_out), tier
        assert _per_million(model, tier, "cache_read", when) == pytest.approx(cached), tier
    # Gemini 4 has no long context band: 300,000 input tokens still bill the base price
    assert cost(model, "2026-12-01T12:00:00", uncached_input=300_000).total == (
        pytest.approx(0.3 * standard[0])
    )


def test_gemini_4_argon_is_retired_and_routes_to_carbon() -> None:
    row = next(r for r in ROWS if r["match"] == "gemini-4-argon")
    assert row["status"] == "retired"
    assert row["retired"] == "2026-12-15"
    # priced from its own row until the shutdown; the note names the replacement
    assert "gemini-4-carbon" in row["note"]
    assert cost("gemini-4-argon", "2026-12-01T12:00:00", uncached_input=M).total == (
        pytest.approx(4.0)
    )


def test_gemini_4_is_no_longer_an_unpriced_watchlist_entry() -> None:
    # the entry meant "no Gemini 4 id exists yet"; four ids now exist with their own rows
    assert "gemini-4" not in {entry["match"] for entry in RAW["unpriced_models"]}


def test_gemini_3_5_flash_lite_batch_cached_input_is_0_015() -> None:
    # the page prints $0.015 for Batch and $0.02 for Flex
    assert _per_million("gemini-3.5-flash-lite", "batch", "cache_read") == pytest.approx(0.015)
    assert _per_million("gemini-3.5-flash-lite", "flex", "cache_read") == pytest.approx(0.02)


@pytest.mark.parametrize(
    ("model", "replacement"),
    [
        ("gemini-3.7-flash", "gemini-3.8-flash"),
        ("gemini-3.5-flash", "gemini-3.6-flash"),
        ("gemini-2.5-pro", "gemini-3.8-flash"),
        ("gemini-2.5-flash", "gemini-3.5-flash-lite"),
    ],
)
def test_gemini_rows_off_the_pricing_page_name_where_requests_route(
    model: str, replacement: str
) -> None:
    row = next(r for r in ROWS if r["match"] == model)
    # the pricing page no longer lists the id; its history is still priced from the old row
    assert row["status"] == "retired"
    assert row["verified"] is None
    assert replacement in row["note"]
    assert cost(model, "2026-06-01T12:00:00", uncached_input=100_000).total > 0


def test_google_rows_cite_google_pages() -> None:
    google = [row for row in ROWS if row["provider"] == "google"]
    assert len(google) >= 18
    for row in google:
        host = row["source"].split("/")[2]
        assert host in {"ai.google.dev", "aistudio.google.com"}, (row["match"], row["source"])


def test_google_rows_are_verified_the_day_they_were_read() -> None:
    for row in (r for r in ROWS if r["provider"] == "google"):
        if row["verified"] is None:
            assert row["status"] == "retired", row["match"]
        else:
            assert row["verified"] == "2026-12-12", row["match"]


@pytest.mark.parametrize(
    ("when", "expected"),
    [
        # 1M uncached + 1M cache read + 1M output.
        # 2026-09-22 is a Tuesday. Peak (01-04, 06-10 UTC Mon-Fri): 1.32 + 0.044 + 3.96 = 5.324
        ("2026-09-22T02:00:00", 5.324),
        ("2026-09-22T06:00:00", 5.324),
        # off-peak: 0.66 + 0.022 + 1.98 = 2.662 (12:00; 04:00 and 10:00 are exclusive ends)
        ("2026-09-22T12:00:00", 2.662),
        ("2026-09-22T04:00:00", 2.662),
        ("2026-09-22T10:00:00", 2.662),
        # Saturday 02:00 UTC is off-peak
        ("2026-09-26T02:00:00", 2.662),
    ],
)
def test_deepseek_v4_pro_peak_and_off_peak(when: str, expected: float) -> None:
    total = cost("deepseek-v4-pro", when=when, uncached_input=M, cache_read=M, output=M).total
    assert total == pytest.approx(expected)


def test_grok_4_7_whole_request_band_at_200k() -> None:
    # 199,999 input + 100,000 output at 2/6: 0.199999 x 2 + 0.1 x 6 = 0.399998 + 0.6 = 0.999998
    below = cost("grok-4.7", uncached_input=199_999, output=100_000)
    assert below.total == pytest.approx(0.999998)
    # 200,000 input bills everything at 4/12: 0.2 x 4 + 0.1 x 12 = 0.8 + 1.2 = 2.0
    at = cost("grok-4.7", uncached_input=200_000, output=100_000)
    assert at.total == pytest.approx(2.0)


def test_kimi_k3_bills_one_hour_cache_writes() -> None:
    # 1M uncached x 3 + 1M 1h write x 6.00 = 9.00 (the 5m write is 3.00, read 0.30)
    assert cost("kimi-k3", uncached_input=M, cache_write_1h=M).total == pytest.approx(9.0)
    assert cost("kimi-k3", cache_write_5m=M).total == pytest.approx(3.0)
    assert cost("kimi-k3", cache_read=M).total == pytest.approx(0.3)


def test_muse_spark_standard_versus_contributor() -> None:
    usage = {"uncached_input": M, "cache_read": M, "output": M}
    # standard: 1.25 + 0.15 + 4.25 = 5.65; contributor: 0.10 + 0.002 + 0.20 = 0.302
    assert cost("muse-spark-1.3", **usage).total == pytest.approx(5.65)
    assert cost("muse-spark-1.3-contributor", **usage).total == pytest.approx(0.302)
    assert TABLE.match_of("muse-spark-1.3-contributor").match == "muse-spark-1.3-contributor"
    assert TABLE.match_of("muse-spark-1.3").match == "muse-spark-1.3"


def test_jev_output_is_free() -> None:
    # 1M input x 0.042 + 1M output x 0 = 0.042
    breakdown = cost("jev-1.13.0", uncached_input=M, output=M)
    assert breakdown.output == 0.0
    assert breakdown.total == pytest.approx(0.042)


@pytest.mark.parametrize(
    ("when", "state"),
    [("2026-11-20T12:00:00", "priced"), ("2026-12-02T12:00:00", "tier_unpriced")],
)
def test_opus_4_8_fast_is_priced_before_2026_11_30_and_unpriced_after(
    when: str, state: str
) -> None:
    """Anthropic removed fast mode for Opus 4.8 on 2026-11-30 (release notes, 2026-10-30
    deprecation and 2026-11-30 removal entries): a fast request after that day has no price."""
    event = UsageEvent(
        source="claude-code",
        client="claude-code",
        timestamp=_when(when),
        model="claude-opus-4-8",
        session_id="s1",
        tokens=TokenUsage(uncached_input=M),
        tier="fast",
    )
    breakdown, got = price_event(event, TABLE)
    assert got == state
    if state == "priced":
        assert breakdown is not None
        assert breakdown.uncached_input == pytest.approx(10.0)  # the fast variant, 10 per M
    else:
        assert breakdown is None
