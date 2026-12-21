#!/usr/bin/env python3
"""Reproduce the paper's statistics from the per-response A/P/R labels and,
optionally, compute agreement with a blinded second rater.

Usage (from the repository root, Python 3.8+, standard library only):
  python review/analyze_labels.py                 # check original labels
  python review/analyze_labels.py --second-rater  # also compute agreement
  python review/analyze_labels.py --assessment review/second_assessment_llm.csv
                                                  # statistics of a blinded assessment alone

Inputs:
  review/original_labels.csv     one row per issue and condition, label A, P or R
  review/second_rater_sheet.csv  blinded labels from the second rater
  review/blinding_key.csv        maps blinded item IDs to issue and condition
"""
import argparse, csv, math, sys
from collections import Counter
from pathlib import Path
from statistics import NormalDist

HERE = Path(__file__).resolve().parent
LABELS = ('A', 'P', 'R')

# Values reported in the manuscript (Tables 2 and 4, Section 4.1).
EXPECTED_TOTALS = {'C1': {'A': 19, 'P': 19, 'R': 12}, 'C2': {'A': 24, 'P': 18, 'R': 8}}
EXPECTED_DISCORDANCE = {'both': 17, 'C2_only': 7, 'C1_only': 2, 'neither': 24}
EXPECTED_RULE_A = {'S1066': (4, 3), 'S112': (3, 5), 'S1135': (0, 0), 'S1172': (0, 0),
                   'S1192': (1, 1), 'S125': (1, 1), 'S1854': (4, 4), 'S1871': (1, 2),
                   'S3358': (2, 2), 'S3776': (3, 6)}


def read(path):
    with open(path, newline='', encoding='utf-8-sig') as f:
        return list(csv.DictReader(f))


Z = NormalDist().inv_cdf(0.975)


def exact_mcnemar(b, c):
    n = b + c
    if n == 0:
        return 1.0
    k = min(b, c)
    tail = sum(math.comb(n, i) for i in range(k + 1)) / 2 ** n
    return min(1.0, 2 * tail)


def wilson(x, n):
    p = x / n
    centre = (p + Z * Z / (2 * n)) / (1 + Z * Z / n)
    half = Z * math.sqrt(p * (1 - p) / n + Z * Z / (4 * n * n)) / (1 + Z * Z / n)
    return centre - half, centre + half


def newcombe_paired(a, b, c, d):
    """95% CI for p(C2) - p(C1); a=both, b=C2 only, c=C1 only, d=neither."""
    n = a + b + c + d
    p1, p2 = (a + b) / n, (a + c) / n
    l1, u1 = wilson(a + b, n)
    l2, u2 = wilson(a + c, n)
    num = a * d - b * c
    if num > 0:
        num = max(num - n / 2, 0)
    den = math.sqrt((a + b) * (c + d) * (a + c) * (b + d))
    phi = num / den if den else 0
    diff = p1 - p2
    lo = diff - math.sqrt(max((p1 - l1) ** 2 - 2 * phi * (p1 - l1) * (u2 - p2) + (u2 - p2) ** 2, 0))
    hi = diff + math.sqrt(max((u1 - p1) ** 2 - 2 * phi * (u1 - p1) * (p2 - l2) + (p2 - l2) ** 2, 0))
    return diff, lo, hi


def kappa(pairs, weights=None):
    """Cohen's kappa; weights=None for unweighted, 'linear' for ordered A<P<R."""
    idx = {k: i for i, k in enumerate(LABELS)}
    n = len(pairs)
    w = lambda i, j: (0 if i == j else 1) if weights is None else abs(i - j) / (len(LABELS) - 1)
    obs = sum(w(idx[x], idx[y]) for x, y in pairs) / n
    m1, m2 = Counter(x for x, _ in pairs), Counter(y for _, y in pairs)
    exp = sum(m1[x] * m2[y] * w(idx[x], idx[y]) for x in LABELS for y in LABELS) / n / n
    return 1 - obs / exp if exp else float('nan')


def check_original(rows):
    ok = True
    labels = {}
    for r in rows:
        lab = r['label'].strip().upper()
        if lab not in LABELS:
            sys.exit(f"Missing or invalid label for issue {r['issue_id']} {r['condition']}: '{r['label']}'")
        labels[(int(r['issue_id']), r['condition'])] = (lab, r['rule'])
    if len(labels) != 100:
        sys.exit(f'Expected 100 labelled responses, found {len(labels)}')

    for cond in ('C1', 'C2'):
        got = Counter(v[0] for k, v in labels.items() if k[1] == cond)
        print(f"{cond}: A={got['A']} P={got['P']} R={got['R']}  (paper: {EXPECTED_TOTALS[cond]})")
        ok &= dict(got) == {k: v for k, v in EXPECTED_TOTALS[cond].items() if v}

    issues = sorted({k[0] for k in labels})
    a = sum(labels[(i, 'C1')][0] == 'A' and labels[(i, 'C2')][0] == 'A' for i in issues)
    b = sum(labels[(i, 'C1')][0] != 'A' and labels[(i, 'C2')][0] == 'A' for i in issues)
    c = sum(labels[(i, 'C1')][0] == 'A' and labels[(i, 'C2')][0] != 'A' for i in issues)
    d = len(issues) - a - b - c
    disc = {'both': a, 'C2_only': b, 'C1_only': c, 'neither': d}
    print('Discordance:', disc, '(paper:', EXPECTED_DISCORDANCE, ')')
    ok &= disc == EXPECTED_DISCORDANCE

    rule_a = {}
    for (i, cond), (lab, rule) in labels.items():
        rule_a.setdefault(rule, [0, 0])
        rule_a[rule][0 if cond == 'C1' else 1] += lab == 'A'
    rule_a = {k: tuple(v) for k, v in rule_a.items()}
    if rule_a != EXPECTED_RULE_A:
        print('Rule-level counts differ from Table 4:', rule_a)
        ok = False

    diff, lo, hi = newcombe_paired(a, b, c, d)
    p = exact_mcnemar(b, c)
    print(f'Paired difference {100*diff:.1f} pp (95% Newcombe CI {100*lo:.1f} to {100*hi:.1f}); '
          f'exact McNemar p = {p:.3f}; conditional OR = {b}/{c}')
    print('MATCHES THE MANUSCRIPT' if ok else 'DOES NOT MATCH THE MANUSCRIPT - check the labels')
    return labels


def agreement(labels):
    key = {r['item_id']: (int(r['issue_id']), r['condition']) for r in read(HERE / 'blinding_key.csv')}
    second = {}
    for r in read(HERE / 'second_rater_sheet.csv'):
        lab = r['label'].strip().upper()
        if lab not in LABELS:
            sys.exit(f"Missing or invalid second-rater label for {r['item_id']}: '{r['label']}'")
        second[key[r['item_id']]] = lab
    pairs = [(labels[k][0], second[k]) for k in labels]
    agree = sum(x == y for x, y in pairs) / len(pairs)
    k_u, k_w = kappa(pairs), kappa(pairs, 'linear')
    bin_pairs = [('A' if x == 'A' else 'P', 'A' if y == 'A' else 'P') for x, y in pairs]
    k_b = kappa(bin_pairs)
    print(f'Raw agreement {100*agree:.0f}%; Cohen kappa (A/P/R) {k_u:.2f}; '
          f'linear weighted kappa {k_w:.2f}; kappa (acceptable vs not) {k_b:.2f}')
    for cond in ('C1', 'C2'):
        acc = sum(second[k] == 'A' for k in second if k[1] == cond)
        print(f'Second rater: {cond} acceptable = {acc}/50')
    print('\nLaTeX sentence for Section 4.1:')
    print(f'A second rater, blind to the prompt condition, independently labelled all 100 '
          f'responses; agreement with the original labels was {100*agree:.0f}\\% '
          f'(Cohen\'s $\\kappa={k_u:.2f}$ for A/P/R and $\\kappa={k_b:.2f}$ for acceptable versus '
          f'non-acceptable).')


def blinded_assessment(path):
    """Statistics for one blinded assessment, unblinded with blinding_key.csv."""
    key = {r['item_id']: r for r in read(HERE / 'blinding_key.csv')}
    labels, rule = {}, {}
    for r in read(path):
        lab = r['label'].strip().upper()
        if lab not in LABELS:
            sys.exit(f"Missing or invalid label for {r['item_id']}: '{r['label']}'")
        k = key[r['item_id']]
        labels[(k['issue_id'], k['condition'])] = lab
        rule[k['issue_id']] = k['rule']
    if len(labels) != 100:
        sys.exit(f'Expected 100 labels, found {len(labels)}')
    for cond in ('C1', 'C2'):
        got = Counter(v for (i, c), v in labels.items() if c == cond)
        print(f"{cond}: A={got['A']} P={got['P']} R={got['R']}")
    issues = sorted(rule)
    a = sum(labels[(i, 'C1')] == 'A' and labels[(i, 'C2')] == 'A' for i in issues)
    b = sum(labels[(i, 'C1')] != 'A' and labels[(i, 'C2')] == 'A' for i in issues)
    c = sum(labels[(i, 'C1')] == 'A' and labels[(i, 'C2')] != 'A' for i in issues)
    d = len(issues) - a - b - c
    diff, lo, hi = newcombe_paired(a, b, c, d)
    print(f'Both {a}, C2 only {b}, C1 only {c}, neither {d}')
    print(f'Paired difference {100*diff:.1f} pp (95% Newcombe CI {100*lo:.1f} to {100*hi:.1f}); '
          f'exact McNemar p = {exact_mcnemar(b, c):.3f}')
    per_rule = {}
    for i in issues:
        n, c1, c2 = per_rule.get(rule[i], (0, 0, 0))
        per_rule[rule[i]] = (n + 1, c1 + (labels[(i, 'C1')] == 'A'), c2 + (labels[(i, 'C2')] == 'A'))
    print('Acceptable by rule (issues, C1, C2):', dict(sorted(per_rule.items())))
    identical = [r['issue_id'] for r in read(HERE.parent / 'metadata' / 'generation_results.csv')
                 if r.get('paired_identical_response') == 'YES' and r['condition'] == 'C1']
    same = sum(labels[(i, 'C1')] == labels[(i, 'C2')] for i in identical)
    print(f'Identical response pairs with identical labels: {same}/{len(identical)}')


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--second-rater', action='store_true')
    ap.add_argument('--assessment', help='blinded label file to analyse on its own')
    args = ap.parse_args()
    if args.assessment:
        blinded_assessment(Path(args.assessment))
        sys.exit(0)
    labels = check_original(read(HERE / 'original_labels.csv'))
    if args.second_rater:
        agreement(labels)
