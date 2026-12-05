"""Check that GitHub sees the actual Tekton outcome without contacting the cluster."""
import contextlib
import io
import json
import os
import unittest
import urllib.error
from unittest.mock import patch

import dispatch


class DispatchTests(unittest.TestCase):
    def setUp(self):
        env = {
            'GITHUB_SHA': 'a' * 40,
            'GITHUB_REPOSITORY': 'oxomi/IoT-Termproject',
            'GITHUB_REF': 'refs/heads/feat/tekton-ci',
            'GITHUB_RUN_ID': '123', 'GITHUB_RUN_ATTEMPT': '1',
            'OPENSHIFT_SERVER': 'https://cluster.example',
            'OPENSHIFT_TOKEN': 'test-token-not-a-credential',
        }
        self.env = patch.dict(os.environ, env, clear=True)
        self.env.start()
        self.addCleanup(self.env.stop)

    def run_with_status(self, outcome):
        responses = [io.BytesIO(b'{}'), io.BytesIO(json.dumps({
            'status': {
                'conditions': [{'type': 'Succeeded', 'status': outcome}],
                'results': [{'name': 'image-digest', 'value': 'sha256:' + 'b' * 64}],
            },
        }).encode())]
        with patch('urllib.request.urlopen', side_effect=responses) as http:
            with contextlib.redirect_stdout(io.StringIO()) as output:
                result = dispatch.main()
        request = http.call_args_list[0].args[0]
        manifest = json.loads(request.data)
        self.assertEqual(manifest['spec']['params'][0]['value'], 'a' * 40)
        self.assertEqual(manifest['spec']['pipelineRef']['name'], 'labgpu-ci')
        self.assertEqual(manifest['spec']['taskRunTemplate']['serviceAccountName'], 'labgpu-ci-runner')
        self.assertNotIn('test-token-not-a-credential', output.getvalue())
        return result

    def test_success_returns_zero(self):
        self.assertEqual(self.run_with_status('True'), 0)

    def test_pipeline_failure_returns_nonzero(self):
        self.assertEqual(self.run_with_status('False'), 1)

    def test_main_branch_is_rejected_before_request(self):
        os.environ['GITHUB_REF'] = 'refs/heads/main'
        with patch('urllib.request.urlopen') as http:
            with self.assertRaises(ValueError):
                dispatch.main()
            http.assert_not_called()

    def test_authorization_failure_is_not_treated_as_success(self):
        error = urllib.error.HTTPError('https://cluster.example', 403, 'Forbidden', {}, None)
        with patch('urllib.request.urlopen', side_effect=error):
            with self.assertRaises(urllib.error.HTTPError):
                dispatch.main()


if __name__ == '__main__':
    unittest.main()
