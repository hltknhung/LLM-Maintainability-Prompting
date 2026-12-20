#!/usr/bin/env python3
"""Batch SonarQube comparisons with ALL study rules enabled in an isolated profile.

Uses SONAR_TOKEN environment variable (never stores/logs the token). Creates separate
SonarQube projects per issue/condition and associates a named custom Java profile.
Treats missing baseline target warnings as NOT_REPRODUCED, never as a successful fix.
"""
from __future__ import annotations

import argparse
from collections import Counter
import base64
import csv
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

import validate_repairs as v

ROOT = Path(__file__).resolve().parent
BASE = ROOT / 'validation_groq_main_v1'
RECOVERY = BASE / 'recovery_v2'
OUTPUT = RECOVERY / 'sonar_results_v3'
DEFAULT_SONAR_GOAL = 'org.sonarsource.scanner.maven:sonar-maven-plugin:3.11.0.3922:sonar'


class SonarAPI:
    def __init__(self, host: str, token: str):
        self.host = host.rstrip('/')
        self.auth = 'Basic ' + base64.b64encode((token + ':').encode()).decode()

    def call(self, route: str, params: dict | None = None, *, post: bool = False) -> dict:
        data = urlencode(params or {}).encode() if post else None
        url = self.host + route + (('?' + urlencode(params)) if params and not post else '')
        request = Request(url, data=data, method='POST' if post else 'GET',
                          headers={'Authorization': self.auth,
                                   'Content-Type': 'application/x-www-form-urlencoded'})
        try:
            with urlopen(request, timeout=25) as res:
                body = res.read().decode('utf-8', errors='replace')
                return json.loads(body) if body.strip() else {}
        except HTTPError as exc:
            description = exc.read().decode('utf-8', errors='replace')[:350]
            raise RuntimeError(f'Sonar HTTP {exc.code} at {route}: {description}') from exc
        except URLError as exc:
            raise RuntimeError(f'Sonar unavailable at {self.host}: {exc.reason}') from exc

    def version(self) -> str:
        req = Request(self.host + '/api/server/version', headers={'Authorization': self.auth})
        try:
            with urlopen(req, timeout=25) as response:
                return response.read().decode('utf-8', errors='replace').strip()
        except Exception:
            return 'UNAVAILABLE'

    def create_and_assign(self, project_key: str, name: str, profile: str):
        try:
            self.call('/api/projects/create', {'project': project_key, 'name': name}, post=True)
        except RuntimeError as exc:
            found = self.call('/api/components/show', {'component': project_key}) if '400' in str(
                exc) else None
            if not found or found.get('component', {}).get('key') != project_key:
                raise
        profiles = self.call('/api/qualityprofiles/search', {'project': project_key}).get(
            'profiles', [])
        assigned = next((p for p in profiles if p.get('language') == 'java'), None)
        if not assigned or assigned.get('name') != profile:
            self.call('/api/qualityprofiles/add_project',
                      {'language': 'java', 'project': project_key, 'qualityProfile': profile},
                      post=True)
        profiles = self.call('/api/qualityprofiles/search', {'project': project_key}).get(
            'profiles', [])
        selected = [p for p in profiles if p.get('language') == 'java']
        if len(selected) != 1 or selected[0].get('name') != profile:
            raise RuntimeError(f'Java quality profile was not assigned to {project_key}')
        return selected[0]

    def is_rule_active(self, rule: str, profile_key: str) -> bool:
        normalized_rule = rule.replace('java:', '')
        detail = self.call('/api/rules/show', {'key': 'java:' + normalized_rule, 'actives': 'true'})
        return any(x.get('qProfile') == profile_key for x in detail.get('actives', []))

    def issues(self, project_key: str) -> list[dict]:
        findings = []
        page = 1
        while True:
            data = self.call('/api/issues/search', {'componentKeys': project_key,
                                                    'ps': 500, 'p': page, 'resolved': 'false'})
            items = data.get('issues', [])
            if not isinstance(items, list):
                raise RuntimeError('Unexpected Sonar issue response')
            findings.extend(items)
            total = data.get('paging', {}).get('total', data.get('total', 0))
            if len(findings) >= int(total):
                return findings
            if page >= 20 or not items:
                raise RuntimeError('Issue results truncated/failed pagination; not comparable')
            page += 1

    def wait_for_compute_engine(self, task_id: str, seconds: int = 240) -> str:
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            record = self.call('/api/ce/task', {'id': task_id}).get('task', {})
            status = record.get('status', 'UNKNOWN')
            if status in ('SUCCESS', 'FAILED', 'CANCELED'):
                return status
            time.sleep(3)
        return 'TIMEOUT'


def write_json(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + '.partial')
    tmp.write_text(json.dumps(value, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    tmp.replace(path)


def rows_to_csv(path: Path, rows: list[dict]) -> None:
    if not rows:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix('.csv.partial')
    with tmp.open('w', encoding='utf-8-sig', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), extrasaction='ignore')
        writer.writeheader()
        writer.writerows(rows)
    tmp.replace(path)


def local_file(work: Path, cond: str, source_path: str) -> Path:
    path = (work / cond / source_path).resolve()
    if not path.is_relative_to((work / cond).resolve()) or not path.is_file():
        raise ValueError('Cannot safely identify analyzed Java file')
    return path


def target_span(work: Path, case: dict, cond: str, source_path: str) -> tuple[int, int] | None:
    try:
        text = local_file(work, cond, source_path).read_text(encoding='utf-8')
        if cond == 'baseline':
            snippet = (ROOT / case['question_dir'] / 'original_code.java').read_text(
                encoding='utf-8')
        else:
            response = v.read_response(case, cond)
            plan = v.safe_response_plan(response, v.original_method_name(case['method_signature']))
            if plan.status != 'PATCHABLE':
                return None
            snippet = plan.replacement
        start, end = v.find_exact_code(text, snippet)
        return (text.count('\n', 0, start) + 1, text.count('\n', 0, end) + 1)
    except Exception:
        return None


def location(issue: dict) -> tuple[str, int]:
    component = issue.get('component', '')
    return component.split(':', 1)[-1].replace('\\', '/'), int(issue.get('line') or 0)


def matches_target(issue: dict, rule: str, relpath: str, span: tuple[int, int] | None) -> bool:
    normalized_rule = 'java:' + rule.replace('java:', '')
    if span is None or issue.get('rule') != normalized_rule:
        return False
    file, line = location(issue)
    return file == relpath.replace('\\', '/') and span[0] <= line <= span[1]


def issue_signature(issue: dict):
    path, _ = location(issue)
    return (path, issue.get('rule', ''), issue.get('message', ''), issue.get('hash', ''))


def compare_findings(baseline: list[dict], candidate: list[dict], case: dict,
                     path: str, base_span, candidate_span, rule_active: bool) -> dict:
    if not rule_active:
        return {'target_status': 'RULE_INACTIVE', 'target_before': None, 'target_after': None,
                'possibly_new_findings': None, 'new_issues': []}
    if base_span is None or candidate_span is None:
        return {'target_status': 'LOCATION_UNCERTAIN', 'target_before': None, 'target_after': None,
                'possibly_new_findings': None, 'new_issues': []}
    before = [x for x in baseline if matches_target(x, case['rule'], path, base_span)]
    after = [x for x in candidate if matches_target(x, case['rule'], path, candidate_span)]
    base_counts = Counter(issue_signature(x) for x in baseline)
    new = []
    for issue in candidate:
        sig = issue_signature(issue)
        if base_counts[sig]:
            base_counts[sig] -= 1
        else:
            file, line = location(issue)
            new.append({'rule': issue.get('rule'), 'file': file, 'line': line,
                        'message': issue.get('message'), 'hash': issue.get('hash')})
    if not before:
        status = 'BASELINE_TARGET_NOT_REPRODUCED'
    elif len(before) > 1:
        status = 'MULTIPLE_BASELINE_TARGET_CANDIDATES'
    elif after:
        status = 'TARGET_STILL_REPORTED'
    else:
        status = 'TARGET_ABSENT_NEW_FINDINGS' if new else 'TARGET_ABSENT_CANDIDATE_FIX'
    return {'target_status': status, 'target_before': len(before), 'target_after': len(after),
            'possibly_new_findings': len(new), 'new_issues': new[:100]}


def sonar_scan(api: SonarAPI, work: Path, issue_id: int, cond: str, prefix: str,
               profile: str, timeout: int, sonar_goal: str) -> dict:
    key = f'llm50v3-{prefix}-{issue_id:03d}-{cond.lower()}'
    folder = work / cond
    selected = api.create_and_assign(key, f'LLM 50 {prefix} {issue_id} {cond}', profile)

    # test-compile generates .class files needed by Sonar without running unit tests
    cmd = v.maven_cmd(folder) + [
        '-B', '-ntp',
        'test-compile',
        sonar_goal,
        f'-Dsonar.projectKey={key}',
        f'-Dsonar.projectName=LLM_50_{prefix}_{issue_id}_{cond}',
        f'-Dsonar.host.url={api.host}',
        '-DskipTests=true',
        '-DskipITs=true',
        '-Dcheckstyle.skip=true',
        '-Denforcer.skip=true'
    ]

    cp = subprocess.run(cmd, cwd=folder, capture_output=True, text=True,
                        encoding='utf-8', errors='replace', timeout=timeout)

    logfile = OUTPUT / f'issue_{issue_id:03d}_{prefix}_{cond}_scan.log'
    logfile.parent.mkdir(parents=True, exist_ok=True)
    full_output = cp.stdout + '\n' + cp.stderr
    logfile.write_text(full_output, encoding='utf-8')

    if cp.returncode:
        # Extract meaningful error context from the log
        error_lines = [line for line in full_output.splitlines() if
                       '[ERROR]' in line or 'Exception' in line]
        summary = error_lines[-1] if error_lines else f'Exit code {cp.returncode}'
        raise RuntimeError(f'{summary} (see {logfile.name})')

    task_paths = list(folder.rglob('report-task.txt'))
    task_paths.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    task_id = ''
    if task_paths:
        entries = dict(line.strip().split('=', 1) for line in
                       task_paths[0].read_text(encoding='utf-8').splitlines() if '=' in line)
        task_id = entries.get('ceTaskId', '')
    if not task_id:
        match = re.search(r'ceTaskId=([A-Za-z0-9_-]+)', cp.stdout)
        if match:
            task_id = match.group(1)
    if not task_id:
        raise RuntimeError(
            'Sonar compute-engine task ID missing; refusing to compare stale results')

    status = api.wait_for_compute_engine(task_id)
    if status != 'SUCCESS':
        raise RuntimeError(f'Sonar compute-engine task status {status}')

    findings = api.issues(key)
    return {'project_key': key, 'profile_name': profile, 'profile_key': selected['key'],
            'compute_engine': 'SUCCESS', 'issue_count': len(findings), 'issues': findings}


def ensure_research_profile(api: SonarAPI, desired_name: str, all_cases: list[dict]) -> dict:
    data = api.call('/api/qualityprofiles/search')
    profiles = [x for x in data.get('profiles', []) if x.get('language') == 'java']
    found = [x for x in profiles if x.get('name') == desired_name]

    if len(found) > 1:
        raise RuntimeError(f'Multiple Java quality profiles named {desired_name}')
    if found:
        profile = found[0]
        if profile.get('isBuiltIn'):
            raise RuntimeError('Refusing to modify built-in profile')
    else:
        seed = [x for x in profiles if x.get('name') == 'LLM-Research-Java-v1']
        if not seed:
            seed = [x for x in profiles if x.get('name') == 'Sonar way']
        if not seed:
            raise RuntimeError('Cannot find base Java quality profile to copy')
        print(f'[PROFILE] Copying {seed[0]["name"]} to {desired_name}', flush=True)
        api.call('/api/qualityprofiles/copy', {'fromKey': seed[0]['key'], 'toName': desired_name},
                 post=True)
        profiles = [x for x in api.call('/api/qualityprofiles/search').get('profiles', [])
                    if x.get('language') == 'java' and x.get('name') == desired_name]
        profile = profiles[0]

    pkey = profile.get('key', '')
    unique_rules = sorted({'java:' + x['rule'].replace('java:', '') for x in all_cases})
    activated = []
    for rule in unique_rules:
        rule_sub = rule.split(':', 1)[1]
        if not api.is_rule_active(rule_sub, pkey):
            print(f'[PROFILE] Activating {rule}', flush=True)
            api.call('/api/qualityprofiles/activate_rule', {'key': pkey, 'rule': rule}, post=True)
            activated.append(rule)
        if not api.is_rule_active(rule_sub, pkey):
            raise RuntimeError(f'Rule activation could not be confirmed: {rule}')

    manifest = {'name': desired_name, 'key': pkey, 'study_rules': unique_rules,
                'activated_this_run': activated}
    write_json(RECOVERY / 'sonar_profile_manifest_v3.json', manifest)
    print(
        f'[PROFILE] {len(unique_rules)}/{len(unique_rules)} target rules active in {desired_name}',
        flush=True)
    return manifest


def main() -> int:
    parser = argparse.ArgumentParser(
        description='Batch Sonar comparison for validated Groq C1/C2 Java patches')
    parser.add_argument('--profile', default='LLM-Research-Java-v2', help='Quality profile name')
    parser.add_argument('--include-v1', action='store_true', help='Also scan prior V1 workspaces')
    parser.add_argument('--limit', type=int, default=50, help='First N frozen issues')
    parser.add_argument('--setup-only', action='store_true',
                        help='Create profile and activate rules only')
    parser.add_argument('--timeout', type=int, default=1800, help='Maven scan timeout per project')
    parser.add_argument('--sonar-goal', default=DEFAULT_SONAR_GOAL,
                        help='Custom Maven sonar plugin goal')
    args = parser.parse_args()

    token = os.environ.get('SONAR_TOKEN', '').strip()
    if not token:
        parser.error('SONAR_TOKEN missing. Set it in your environment before running.')

    api = SonarAPI(os.environ.get('SONAR_HOST_URL', 'http://localhost:9000'), token)
    server_version = api.version()
    print('SonarQube API connected. Server version:', server_version, flush=True)

    cases = v.loaded_cases()[:args.limit]
    ensure_research_profile(api, args.profile, v.loaded_cases())
    if args.setup_only:
        print('[SETUP ONLY] Profile setup complete.')
        return 0

    results = []
    OUTPUT.mkdir(parents=True, exist_ok=True)
    for case in cases:
        issue_id = case['issue_id']
        prior = BASE / 'workspaces' / f"issue_{case['ordinal']:02d}_id_{issue_id:03d}"
        recovered = RECOVERY / 'workspaces' / f"issue_{case['ordinal']:02d}_id_{issue_id:03d}"

        if (recovered / 'build_results.json').exists():
            work, prefix = recovered, 'r2'
        elif args.include_v1 and (prior / 'build_results.json').exists():
            work, prefix = prior, 'v1'
        else:
            continue

        build = json.loads((work / 'build_results.json').read_text(encoding='utf-8'))
        base = build.get('cases', {}).get('baseline', {})
        if base.get('compile') != 'PASS' or base.get('test') != 'PASS':
            continue

        prep = json.loads((work / 'preparation.json').read_text(encoding='utf-8'))
        source_path = prep.get('results', {}).get('baseline', {}).get('source_file', '')
        if not source_path:
            continue

        row = {'issue_id': issue_id, 'project': case['project'], 'rule': case['rule'],
               'workspace': prefix, 'reference_commit': prep['reference_commit'],
               'profile': args.profile, 'sonar_server_version': server_version,
               'status': 'NOT_SCANNED', 'conditions': {}}

        saved = OUTPUT / f'issue_{issue_id:03d}_{prefix}.json'
        if saved.exists():
            row = json.loads(saved.read_text(encoding='utf-8'))
            print(f'[ALREADY DONE] #{issue_id}', flush=True)
            results.append(row)
            continue

        print(f'\n[SONAR] #{issue_id} {case["project"]} ({prefix})', flush=True)
        findings = {}
        for cond in ('baseline', 'C1', 'C2'):
            condition = build.get('cases', {}).get(cond, {})
            if condition.get('compile') != 'PASS' or condition.get('test') != 'PASS':
                row['conditions'][cond] = {'status': 'SKIPPED_NOT_BUILD_TEST_PASS'}
                continue
            try:
                entry = sonar_scan(api, work, issue_id, cond, prefix, args.profile, args.timeout,
                                   args.sonar_goal)
                findings[cond] = entry['issues']
                entry['issues'] = []
                row['conditions'][cond] = {**entry, 'status': 'SCAN_COMPLETE'}
                write_json(OUTPUT / f'issue_{issue_id:03d}_{prefix}_{cond}_issues.json',
                           {'issues': findings[cond]})
                print(f'  {cond}: {len(findings[cond])} issues analyzed', flush=True)
            except Exception as exc:
                row['conditions'][cond] = {'status': 'SCAN_ERROR', 'error': str(exc)[:450]}
                print(f'  {cond}: SCAN_ERROR -> {exc}', flush=True)

        baseline_rec = row['conditions'].get('baseline', {})
        if baseline_rec.get('status') == 'SCAN_COMPLETE':
            try:
                active = api.is_rule_active(case['rule'], baseline_rec['profile_key'])
                baseline_span = target_span(work, case, 'baseline', source_path)
                for cond in ('C1', 'C2'):
                    if row['conditions'].get(cond, {}).get('status') == 'SCAN_COMPLETE':
                        change = compare_findings(findings['baseline'], findings[cond], case,
                                                  source_path,
                                                  baseline_span,
                                                  target_span(work, case, cond, source_path),
                                                  active)
                        row['conditions'][cond]['comparison'] = change
                row['status'] = 'COMPARED' if any(
                    'comparison' in x for x in row['conditions'].values()) else 'BASELINE_ONLY'
            except Exception as exc:
                row['status'] = 'COMPARISON_ERROR'
                row['comparison_error'] = str(exc)[:450]
        else:
            row['status'] = 'BASELINE_SCAN_FAILED'

        write_json(saved, row)
        results.append(row)

    report = []
    for r in results:
        for cond in ('C1', 'C2'):
            record = r['conditions'].get(cond, {})
            cmp = record.get('comparison', {})
            report.append({
                'issue_id': r['issue_id'], 'project': r['project'], 'rule': r['rule'],
                'workspace': r['workspace'], 'reference_commit': r['reference_commit'],
                'profile': r['profile'], 'condition': cond,
                'scan_status': record.get('status', 'NOT_RUN'),
                'target_status': cmp.get('target_status', 'NOT_EVALUATED'),
                'target_before': cmp.get('target_before', ''),
                'target_after': cmp.get('target_after', ''),
                'possibly_new_findings': cmp.get('possibly_new_findings', '')
            })

    rows_to_csv(RECOVERY / 'sonar_comparison_v3.csv', report)
    print('\nSONAR STATUS:', dict(Counter(x['target_status'] for x in report)))
    print('Report saved to:', RECOVERY / 'sonar_comparison_v3.csv')
    return 0


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        raise SystemExit(130)