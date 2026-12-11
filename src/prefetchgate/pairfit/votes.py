"""Exact weighted pair comparisons over all eligible identities of one profile.

Identities are calibrated once per run and may arrive through any number of
collector shards.  Pair support therefore spans the whole profile, never a
single shard: the weighted counts must not depend on how the same rows were
partitioned, reordered, overlapped or truncated.
"""
from collections import defaultdict

from ..samples.service import admissible
from .contracts import Tally


class ScoreWeights:
    """Indexed integer-weight sums by compressed score coordinate."""
    def __init__(self, scores):
        self.ids = {score: index for index, score in enumerate(sorted(set(scores)), 1)}
        self.fenwick = [0] * (len(self.ids) + 1)

    def add(self, value, weight):
        cursor = self.ids[value]
        while cursor < len(self.fenwick):
            self.fenwick[cursor] += weight
            cursor += cursor & -cursor

    def sum_at(self, cursor):
        total = 0
        while cursor:
            total += self.fenwick[cursor]
            cursor -= cursor & -cursor
        return total

    def left_equal(self, value):
        cursor = self.ids[value]
        left = self.sum_at(cursor - 1)
        return left, self.sum_at(cursor) - left


def weighted_order(rows, head):
    """Compare every eligible pair once, weighted by the product of row weights.

    Rows are visited by ascending observed benefit so that the index only ever
    holds strictly lower-benefit rows.  Candidate score ties between different
    benefits earn half credit; benefit ties never vote on order.
    """
    buckets = defaultdict(list)
    for row in rows:
        buckets[row['actual']].append((row['scores'][head], row['weight']))
    scores = ScoreWeights(score for bucket in buckets.values() for score, _ in bucket)
    earlier = concordant = discordant = score_ties = target_ties = 0
    for benefit in sorted(buckets):
        levels = buckets[benefit]
        represented = 0
        for score, weight in levels:
            left, equal = scores.left_equal(score)
            concordant += weight * left
            discordant += weight * (earlier - left - equal)
            score_ties += weight * equal
            target_ties += represented * weight
            represented += weight
        for score, weight in levels:
            scores.add(score, weight)
        earlier += represented
    return Tally(concordant, discordant, score_ties, target_ties)


def eligible(rows):
    return [row for row in rows if admissible(row)]


def profile_votes(group, profile):
    """One tally per head for a profile using the deduplicated identity store."""
    rows = eligible(row for row in group['rows'].values() if row['profile'] == profile)
    return {head: weighted_order(rows, head) for head in group['schema']['heads']}


def shard_votes(group):
    """Aggregate across every collector while keeping each profile separate."""
    return {profile: profile_votes(group, profile) for profile in group['schema']['profiles']}
