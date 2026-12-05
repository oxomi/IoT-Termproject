"""Publish a tested image to Git without overwriting newer branch commits."""
import json
import os
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

BRANCH = 'feat/tekton-ci'
REPOSITORY = 'oxomi/IoT-Termproject'
MANIFEST = 'labgpu-app/gitops/kustomization.yaml'


def replace_digest(content, digest):
    if not re.fullmatch(r'sha256:[0-9a-f]{64}', digest):
        raise ValueError('Invalid image digest')
    updated, count = re.subn(r'(?m)^(    digest: )sha256:[0-9a-f]{64}$',
                             lambda m: m[1] + digest, content)
    if count != 1:
        raise ValueError('Expected exactly one GitOps image digest')
    return updated


def api(path, body=None, method=None):
    request = urllib.request.Request(
        f'https://api.github.com/repos/{REPOSITORY}/{path}',
        data=json.dumps(body).encode() if body is not None else None,
        method=method,
        headers={
            'Authorization': 'Bearer ' + os.environ['GITHUB_TOKEN'],
            'Accept': 'application/vnd.github+json',
            'Content-Type': 'application/json',
            'X-GitHub-Api-Version': '2022-11-28',
        },
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.load(response)


def report(message):
    print(message)
    if os.environ.get('GITHUB_STEP_SUMMARY'):
        with Path(os.environ['GITHUB_STEP_SUMMARY']).open('a', encoding='utf-8') as out:
            out.write('### GitOps image update\n' + message + '\n')


def main():
    if os.environ['GITHUB_REPOSITORY'] != REPOSITORY or os.environ['GITHUB_REF'] != 'refs/heads/' + BRANCH:
        raise ValueError('Only the authorized repository and working branch can be updated')
    revision = os.environ['GITHUB_SHA']
    if not re.fullmatch(r'[0-9a-f]{40}', revision):
        raise ValueError('Invalid source revision')
    content = Path(MANIFEST).read_text(encoding='utf-8')
    updated = replace_digest(content, os.environ['IMAGE_DIGEST'])
    if api('git/ref/heads/' + BRANCH)['object']['sha'] != revision:
        report('Skipped: the branch advanced during CI; a stale build will not be deployed.')
        return 0
    if content == updated:
        report('The tested image digest is already recorded in Git.')
        return 0
    source = api('git/commits/' + revision)
    tree = api('git/trees', {
        'base_tree': source['tree']['sha'],
        'tree': [{'path': MANIFEST, 'mode': '100644', 'type': 'blob', 'content': updated}],
    })
    commit = api('git/commits', {
        'message': f'ci: 검증된 이미지 배포 버전 갱신 ({revision[:7]})',
        'tree': tree['sha'], 'parents': [revision],
    })
    # Non-fast-forward rejection protects a concurrent push between the check and this update.
    try:
        api('git/refs/heads/' + BRANCH, {'sha': commit['sha'], 'force': False}, method='PATCH')
    except urllib.error.HTTPError as error:
        if error.code in (409, 422) and api('git/ref/heads/' + BRANCH)['object']['sha'] != revision:
            report('Skipped: another commit arrived before publication; no branch history was overwritten.')
            return 0
        raise
    report(f'Published `{os.environ["IMAGE_DIGEST"]}` in commit `{commit["sha"]}`. '
           'Argo CD will reconcile it; check Synced / Healthy to confirm deployment.')
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main())
    except Exception as error:
        print(f'GitOps image publication failed: {error}', file=sys.stderr)
        sys.exit(1)
