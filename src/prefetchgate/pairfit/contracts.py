"""Pair-count summaries retain exact weighted support and each tie class."""
from dataclasses import dataclass
from fractions import Fraction

from ..wire import Rejected, items, name, number, shape


@dataclass(frozen=True)
class Tally:
    concordant: int = 0
    discordant: int = 0
    score_ties: int = 0
    target_ties: int = 0

    def __add__(self, other):
        return Tally(self.concordant + other.concordant, self.discordant + other.discordant,
                     self.score_ties + other.score_ties, self.target_ties + other.target_ties)

    @property
    def comparable(self):
        return self.concordant + self.discordant + self.score_ties

    def view(self):
        accuracy = Fraction(2 * self.concordant + self.score_ties, 2 * self.comparable) if self.comparable else None
        return dict(concordant=self.concordant, discordant=self.discordant,
                    score_ties=self.score_ties, target_ties=self.target_ties, comparable=self.comparable,
                    support=self.comparable,
                    agreement=[accuracy.numerator, accuracy.denominator] if accuracy is not None else None,
                    score=[accuracy.numerator, accuracy.denominator] if accuracy is not None else None)


def fit_request(body):
    shape(body, ['run'], ['min_support', 'min_bps', 'min_agreement'])
    if 'min_agreement' in body and 'min_bps' in body:
        raise Rejected('ambiguous-accuracy-limit')
    return {'run': name(body['run'], 'run'),
            'min_support': number(body.get('min_support', 1), 'min_support', 1, 10**30),
            'min_bps': number(body.get('min_bps', 0), 'min_bps', maximum=10_000),
            **({'min_agreement': agreement_limit(body['min_agreement'])} if 'min_agreement' in body else {})}


def read_key(body):
    shape(body, ['run', 'card'])
    return name(body['run'], 'run'), name(body['card'], 'card')


def threshold(metric, limits):
    ratio = metric['agreement']
    return (metric['comparable'] >= limits['min_support'] and ratio is not None
            and Fraction(*ratio) >= floor(limits))


def support_gap(metric, limits):
    supported = metric['comparable']
    ratio = metric['agreement']
    gap = max(0, limits['min_support'] - supported)
    if ratio is None:
        return {'support_gap': gap, 'score_gap': None, 'eligible': False}
    difference = floor(limits) - Fraction(*ratio)
    distance = max(Fraction(0), difference)
    return {'support_gap': gap, 'score_gap': [distance.numerator, distance.denominator],
            'eligible': threshold(metric, limits)}


def agreement_limit(value):
    if len(items(value, 'min_agreement', 2)) != 2:
        raise Rejected('accuracy-limit-needs-pair')
    numerator = number(value[0], 'limit_numerator')
    denominator = number(value[1], 'limit_denominator', 1)
    if numerator > denominator:
        raise Rejected('accuracy-limit-above-one')
    reduced = Fraction(numerator, denominator)
    return [reduced.numerator, reduced.denominator]


def floor(limits):
    if 'min_agreement' in limits:
        return Fraction(*limits['min_agreement'])
    return Fraction(limits['min_bps'], 10_000)
