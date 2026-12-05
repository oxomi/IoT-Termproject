"""Start a fixed Tekton pipeline and propagate its final result to GitHub Actions."""
import json
import os
import re
import ssl
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path


def main():
    revision = os.environ['GITHUB_SHA']
    if not re.fullmatch(r'[0-9a-f]{40}', revision):
        raise ValueError('GITHUB_SHA must be a full commit SHA')
    if os.environ['GITHUB_REPOSITORY'] != 'oxomi/IoT-Termproject':
        raise ValueError('Unexpected repository')
    if os.environ['GITHUB_REF'] != 'refs/heads/feat/tekton-ci':
        raise ValueError('Only feat/tekton-ci is enabled during validation')
    run_id = os.environ['GITHUB_RUN_ID']
    attempt = os.environ['GITHUB_RUN_ATTEMPT']
    if not run_id.isdigit() or not attempt.isdigit():
        raise ValueError('Invalid GitHub run identity')
    server = os.environ['OPENSHIFT_SERVER'].strip().rstrip('/')
    token = os.environ['OPENSHIFT_TOKEN'].strip()
    if not server.startswith('https://') or not token:
        raise ValueError('Configure LABGPU_OPENSHIFT_SERVER and LABGPU_OPENSHIFT_TOKEN secrets')
    context = ssl.create_default_context()
    base = server + '/apis/tekton.dev/v1/namespaces/team2/pipelineruns'
    name = f'labgpu-gh-{run_id}-{attempt}'

    def request(url, body=None):
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(url, data=data, headers={
            'Authorization': 'Bearer ' + token,
            'Content-Type': 'application/json',
        })
        # Never disable TLS verification or print the credential/request headers.
        with urllib.request.urlopen(req, context=context, timeout=30) as response:
            return json.load(response)

    manifest = {
        'apiVersion': 'tekton.dev/v1', 'kind': 'PipelineRun',
        'metadata': {
            'name': name, 'namespace': 'team2',
            'labels': {'app.kubernetes.io/part-of': 'labgpu-ci'},
            'annotations': {
                'labgpu/github-run': f'https://github.com/oxomi/IoT-Termproject/actions/runs/{run_id}',
            },
        },
        'spec': {
            'pipelineRef': {'name': 'labgpu-ci'},
            'taskRunTemplate': {'serviceAccountName': 'labgpu-ci-runner'},
            'timeouts': {'pipeline': '45m0s', 'tasks': '40m0s'},
            'params': [{'name': 'revision', 'value': revision}],
        },
    }
    try:
        request(base, manifest)
    except urllib.error.HTTPError as error:
        if error.code != 409:
            raise
        existing = request(base + '/' + name)
        if existing['spec']['params'] != manifest['spec']['params']:
            raise ValueError('Existing PipelineRun has a different revision') from error
    print(f'Tekton PipelineRun: team2/{name}; commit: {revision}', flush=True)
    deadline = time.monotonic() + 46 * 60
    previous = None
    while time.monotonic() < deadline:
        try:
            run = request(base + '/' + name)
        except urllib.error.HTTPError as error:
            if error.code not in (429, 500, 502, 503, 504):
                raise
            time.sleep(10)
            continue
        except (urllib.error.URLError, TimeoutError):
            time.sleep(10)
            continue
        status = run.get('status', {})
        condition = next((c for c in status.get('conditions', []) if c['type'] == 'Succeeded'), {})
        message = condition.get('message', 'Waiting for Tekton controller')
        if message != previous:
            print(message, flush=True)
            previous = message
        outcome = condition.get('status')
        if outcome in ('True', 'False'):
            results = {r['name']: r['value'] for r in status.get('results', [])}
            if outcome == 'True':
                digest = results.get('image-digest', '')
                if not re.fullmatch(r'sha256:[0-9a-f]{64}', digest):
                    raise ValueError('Successful build did not return a valid image digest')
                if os.environ.get('GITHUB_OUTPUT'):
                    with Path(os.environ['GITHUB_OUTPUT']).open('a', encoding='utf-8') as out:
                        out.write(f'image_digest={digest}\n')
            summary = '\n'.join([
                '### Tekton CI', f'- PipelineRun: `{name}`',
                f'- Commit: `{revision}`', f'- Succeeded: **{outcome}**',
                f'- Build: `{results.get("build-name", "not produced")}`',
                f'- Image digest: `{results.get("image-digest", "not produced")}`',
                '- The publish-image job records this digest in Git for Argo CD.', '',
            ])
            if os.environ.get('GITHUB_STEP_SUMMARY'):
                with Path(os.environ['GITHUB_STEP_SUMMARY']).open('a', encoding='utf-8') as out:
                    out.write(summary)
            print(summary)
            return 0 if outcome == 'True' else 1
        time.sleep(10)
    raise TimeoutError(f'Check PipelineRun {name}; polling deadline exceeded')


if __name__ == '__main__':
    try:
        sys.exit(main())
    except Exception as error:
        # Error strings do not contain request headers or token values.
        print(f'CI dispatch failed: {error}', file=sys.stderr)
        sys.exit(1)
