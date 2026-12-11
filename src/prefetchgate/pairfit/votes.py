"""Weighted rank comparisons for each set of rows observed in one microbatch."""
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
    buckets = defaultdict(list)
    for row in rows:
        buckets[row['actual']].append((row['scores'][head], row['weight']))
    scores = ScoreWeights(score for bucket in buckets.values() for score, _ in bucket)
    earlier = concordant = discordant = score_ties = target_ties = 0
    for key in sorted(buckets):
        levels = buckets[key]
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


def groups_of(rows):
    grouped = defaultdict(list)
    for row in rows:
        if admissible(row):
            grouped[row['profile']].append(row)
    return grouped


def shard_votes(group):
    result = {profile: {head: Tally() for head in group['schema']['heads']}
              for profile in group['schema']['profiles']}
    counted = set()
    for _, receipt in sorted(group['arrivals'].items()):
        keys = [key for key in receipt['ids'] if key not in counted]
        counted.update(keys)
        for profile, rows in groups_of(group['rows'][key] for key in keys).items():
            for head in result[profile]:
                result[profile][head] += weighted_order(rows, head)
    return result
