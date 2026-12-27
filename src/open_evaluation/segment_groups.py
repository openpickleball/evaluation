# SPDX-License-Identifier: AGPL-3.0-or-later
"""The match types, clubs and rating bands of a candidate's report (METHOD.md section 10).

This says which matches are in each, and which of them, and of their bins, can be shown. A
segment has a rank or a plain name here, and never the code of a club.

A number of the report is a mean with its count, so it gives a sum over its matches. The sums
are of five quantities that say nothing of each other: the squared errors of the locked release,
those of the candidate, who won, and the chances that each of the two gave. For each quantity
the rows below hold the factor of every match in every published sum. A new sum is shown only
when it gives nothing away of 1 to 19 matches together with all the rows before it.

The ends of a date interval are numbers too. On at most 3 dates (intervals.SINGLE_DATES) they are
the means of single dates, because d dates are all the same one in d to the power of -d of the
resamples, and that is more than the 2.5% of each tail. So a set on so few dates also brings a
row for each date, for every mean that has a date interval.

The experience groups and the comparison with no burn-in add no row here. The group with 5 or
more earlier matches is the common set of the baseline table. The other groups have no scored
match, and no segment, bin or month divides them. The comparison with no burn-in is shown only
when each of their parts has 20 matches or more (information._no_burn_in).
"""

from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field, fields, replace
from datetime import date
from typing import Literal

from open_engine import Match, MatchType, Player, RatingEngine, ledger_order

from .cycle_data import MIN_MATCHES, CycleData
from .engine_run import Prediction
from .few_sums import Factors, gives_a_few
from .intervals import SINGLE_DATES
from .kept_answer import kept
from .metrics import bin_index
from .withheld import CANDIDATE, DEFAULTS, shown_kinds, shown_systems

BANDS = ("below 3.0", "3.0 to 3.5", "3.5 to 4.0", "4.0 to 4.5", "4.5 and above")
_EDGES = (3.0, 3.5, 4.0, 4.5)
OTHER_CLUBS, NO_CLUB = "other clubs", "no club"
CLUB_MATCHES, CLUB_PLAYERS = 50, 20

FEW = f"fewer than {MIN_MATCHES}"
SMALL_POOL = f"fewer than {CLUB_MATCHES} matches or {CLUB_PLAYERS} players"
WITHHELD = "withheld"

type Kind = Literal["match_type", "club", "rating_band"]


@dataclass(frozen=True)
class SegmentBin:
    """The matches of a segment in one bin of the locked release's win probability."""

    index: int
    matches: tuple[Match, ...]
    hidden: str | None = None


@dataclass(frozen=True)
class Segment:
    """One match type, club or rating band, and why it has no numbers, or None."""

    kind: Kind
    name: str
    matches: tuple[Match, ...]
    bins: tuple[SegmentBin, ...]
    hidden: str | None = None


@dataclass(frozen=True)
class Rows:
    """The published sums of each quantity, by the factors of the matches in them."""

    locked_errors: list[Factors] = field(default_factory=list)
    candidate_errors: list[Factors] = field(default_factory=list)
    results: list[Factors] = field(default_factory=list)
    locked_chances: list[Factors] = field(default_factory=list)
    candidate_chances: list[Factors] = field(default_factory=list)

    def add(self, new: Mapping[str, Sequence[Factors]]) -> bool:
        """Add all these rows to their quantities, or none if one gives a few matches away."""
        for name, rows in new.items():
            given = [*getattr(self, name)]
            for row in rows:
                if gives_a_few(row, given, wins=name == "results"):
                    return False
                given.append(row)
        for name, rows in new.items():
            getattr(self, name).extend(rows)
        return True

    def copy(self) -> "Rows":
        return Rows(**{one.name: [*getattr(self, one.name)] for one in fields(self)})


@dataclass(frozen=True)
class Segments:
    """The segments in the order of the report, and the rows of all that is shown with them.

    both says that they are of the matches that both sides predicted. Otherwise the candidate
    gets counts only, and they are of all scored matches and have only the locked release.
    """

    both: bool
    segments: tuple[Segment, ...]
    rows: Rows


@kept
def segments_of(data: CycleData) -> Segments:
    """The segments of the cycle. Who won a match changes nothing in them."""
    predicted = shown_systems(data).get(CANDIDATE)
    both = predicted is not None
    matches = [one for one in data.scored if predicted is None or one.match_id in predicted]
    rows = published_rows(data)
    reasons: dict[tuple[str, str], str | None] = {}
    found = [*_match_types(matches), *_clubs(data, matches), *_bands(data, matches)]
    # Clubs stand in the order of their rank, with the pooled ones last.
    order = [
        *_largest_first(one for one in found if one.kind == "match_type"),
        *(one for one in found if one.kind == "club"),
        *_largest_first(one for one in found if one.kind == "rating_band"),
    ]
    for one in order:
        if one.matches and one.hidden is None:
            shown = rows.add(_line_rows(data, one.matches, both))
            reasons[one.kind, one.name] = None if shown else WITHHELD
    segments = [
        _with_bins(replace(one, hidden=reasons.get((one.kind, one.name), one.hidden)), data)
        for one in found
    ]
    return Segments(both, tuple(_with_shown_bins(data, segments, rows, both)), rows)


def published_rows(data: CycleData) -> Rows:
    """The rows of the tables that every report has, of the locked release and the candidate.

    The table of the baselines is on what the defaults predicted too, or on all scored matches
    when those get counts only. Without that, no table has the locked release on all of them.
    """
    scored = data.scored
    systems = shown_systems(data)
    sets = [[one for one in scored if one.match_id in systems.get(DEFAULTS, {one.match_id})]]
    if CANDIDATE in systems:
        sets.append([one for one in scored if one.match_id in systems[CANDIDATE]])
    sets += [
        [match for match in scored if match.match_type is kind] for kind in shown_kinds(scored)
    ]
    bins = [members for _, members in _in_bins(scored, data.locked)]
    compared = [match for match in scored if match.match_id in systems.get(CANDIDATE, ())]
    return Rows(
        locked_errors=[row for one in sets for row in with_dates(one, ones(one))],
        candidate_errors=with_dates(compared, ones(compared)) if compared else [],
        results=[
            *(row for one in bins for row in with_dates(one, ones(one))),
            *(row for one in sets for row in with_dates(one, favourites(one, data.locked))),
        ],
        # The mean chance of a bin has no interval.
        locked_chances=[_unknown_chances(one, data) for one in bins],
    )


def with_dates(matches: Iterable[Match], row: Factors) -> list[Factors]:
    """The row of a mean over these matches, and those of the single dates that its ends give.

    The dates are those of all the matches of the mean, also of those without a factor.
    """
    dates: defaultdict[date, dict[str, int]] = defaultdict(dict)
    for match in matches:
        dates[match.played_on][match.match_id] = row.get(match.match_id, 0)
    return [row, *(dates.values() if 1 < len(dates) <= SINGLE_DATES else ())]


def favourites(matches: Iterable[Match], predictions: Mapping[str, Prediction]) -> Factors:
    """The factors of the results in a count of the wins of the favourites.

    It is 1 when team A is the favourite and -1 when team B is. An even call always counts half,
    so it says nothing of the result.
    """
    chances = {match.match_id: predictions[match.match_id].win_probability for match in matches}
    return {name: 1 if chance > 0.5 else -1 for name, chance in chances.items() if chance != 0.5}


def ratings_before(data: CycleData) -> dict[str, float]:
    """The mean rating of the four players just before each match, as the locked release has it."""
    return {
        name: sum(ratings) / len(ratings) for name, ratings in player_ratings_before(data).items()
    }


@kept
def player_ratings_before(data: CycleData) -> dict[str, tuple[float, ...]]:
    """The rating of each player just before each match, those of team A first.

    They are the locked release's. A new player has the default rating of its settings.
    """
    engine = RatingEngine(data.cfg)
    found = {}
    for match in sorted(data.ledger, key=ledger_order):
        players = match.team_a + match.team_b
        for player in players:
            if player not in engine.players:
                engine.add_player(Player(id=player))
        found[match.match_id] = tuple(
            engine.state(player, match.rating_format).rating for player in players
        )
        engine.record(match)
    return found


def band_of(rating: float) -> str:
    """The band of a mean rating. Each lower edge is inside its band."""
    return BANDS[sum(edge <= rating for edge in _EDGES)]


def ones(matches: Iterable[Match]) -> Factors:
    return {match.match_id: 1 for match in matches}


def _largest_first(segments: Iterable[Segment]) -> list[Segment]:
    return sorted(segments, key=lambda one: -len(one.matches))


def _match_types(matches: Sequence[Match]) -> list[Segment]:
    groups = {kind.value: [] for kind in MatchType}
    for match in matches:
        groups[match.match_type.value].append(match)
    return [_segment("match_type", name, members) for name, members in groups.items()]


def _bands(data: CycleData, matches: Sequence[Match]) -> list[Segment]:
    ratings = ratings_before(data)
    groups: dict[str, list[Match]] = {band: [] for band in BANDS}
    for match in matches:
        groups[band_of(ratings[match.match_id])].append(match)
    return [_segment("rating_band", name, members) for name, members in groups.items()]


def _clubs(data: CycleData, matches: Sequence[Match]) -> list[Segment]:
    """The clubs by rank, then all others together, then the matches without a club.

    A club counts with all its scored matches here, also those that the tables leave out.
    """
    club_of = {record.match.match_id: record.club for record in data.records}
    scored: defaultdict[str, list[Match]] = defaultdict(list)
    for match in data.scored:
        if club := club_of[match.match_id]:
            scored[club].append(match)
    large = [club for club, members in scored.items() if _is_large(members)]
    large.sort(key=lambda club: (-len(scored[club]), club))
    name_of = {club: f"Club {rank}" for rank, club in enumerate(large, start=1)}
    groups: dict[str, list[Match]] = {name: [] for name in name_of.values()}
    pooled: dict[str, list[Match]] = {OTHER_CLUBS: [], NO_CLUB: []}
    for match in matches:
        club = club_of[match.match_id]
        if club in name_of:
            groups[name_of[club]].append(match)
        else:
            pooled[OTHER_CLUBS if club else NO_CLUB].append(match)
    return [
        *(_segment("club", name, members) for name, members in groups.items()),
        *(
            Segment(
                "club",
                name,
                tuple(members),
                (),
                SMALL_POOL if members and not _is_large(members) else None,
            )
            for name, members in pooled.items()
        ),
    ]


def _is_large(matches: Sequence[Match]) -> bool:
    players = {player for match in matches for player in match.team_a + match.team_b}
    return len(matches) >= CLUB_MATCHES and len(players) >= CLUB_PLAYERS


def _segment(kind: Kind, name: str, matches: Sequence[Match]) -> Segment:
    return Segment(kind, name, tuple(matches), (), FEW if 0 < len(matches) < MIN_MATCHES else None)


def _line_rows(
    data: CycleData, matches: Sequence[Match], both: bool
) -> dict[str, Sequence[Factors]]:
    """The rows of the line for all matches of a segment, and of its Brier scores."""
    signs = with_dates(matches, favourites(matches, data.locked))
    errors = with_dates(matches, ones(matches))
    rows = {"locked_errors": errors, "results": signs, "locked_chances": signs}
    if both:
        rows |= {"candidate_errors": errors, "candidate_chances": signs}
    return rows


def _unknown_chances(matches: Iterable[Match], data: CycleData) -> Factors:
    """The factors of the locked chances in the mean of a bin.

    A chance of exactly 0.5 has none. It is known, so a sum of which only such matches are left
    says nothing new about any of them.
    """
    return {name: 1 for name in favourites(matches, data.locked)}


def _bin_rows(
    data: CycleData, matches: Sequence[Match], both: bool
) -> dict[str, Sequence[Factors]]:
    """The rows of a bin. Only the share that team A won has an interval."""
    row = ones(matches)
    rows = {
        "results": with_dates(matches, row),
        "locked_chances": [_unknown_chances(matches, data)],
    }
    return rows | ({"candidate_chances": [row]} if both else {})


def _in_bins(
    matches: Iterable[Match], predictions: Mapping[str, Prediction]
) -> list[tuple[int, list[Match]]]:
    members: defaultdict[int, list[Match]] = defaultdict(list)
    for match in matches:
        members[bin_index(predictions[match.match_id].win_probability)].append(match)
    return sorted(members.items())


def _with_bins(segment: Segment, data: CycleData) -> Segment:
    """The segment with its bins, of which none is shown yet. A small one is a count already."""
    bins = [
        SegmentBin(index, tuple(members), FEW if len(members) < MIN_MATCHES else segment.hidden)
        for index, members in _in_bins(segment.matches, data.locked)
    ]
    return replace(segment, bins=tuple(bins))


def _with_shown_bins(
    data: CycleData, segments: Sequence[Segment], rows: Rows, both: bool
) -> list[Segment]:
    """The segments with the bins that give nothing away, the largest first."""
    open_bins = [
        (place, position, one)
        for place, segment in enumerate(segments)
        for position, one in enumerate(segment.bins)
        if one.hidden is None
    ]
    open_bins.sort(key=lambda found: (-len(found[2].matches), *found[:2]))
    withheld = {
        (place, position)
        for place, position, one in open_bins
        if not rows.add(_bin_rows(data, one.matches, both))
    }
    return [
        replace(
            segment,
            bins=tuple(
                replace(one, hidden=WITHHELD) if (place, position) in withheld else one
                for position, one in enumerate(segment.bins)
            ),
        )
        for place, segment in enumerate(segments)
    ]
