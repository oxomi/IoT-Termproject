import contextlib
import io
import os
import unittest
import urllib.error
from unittest.mock import patch

import promote


class PromotionTests(unittest.TestCase):
    def setUp(self):
        self.revision = 'a' * 40
        self.digest = 'sha256:' + 'b' * 64
        self.env = patch.dict(os.environ, {
            'GITHUB_REPOSITORY': promote.REPOSITORY,
            'GITHUB_REF': 'refs/heads/' + promote.BRANCH,
            'GITHUB_SHA': self.revision, 'IMAGE_DIGEST': self.digest,
        }, clear=True)
        self.env.start()
        self.addCleanup(self.env.stop)
        self.read = patch.object(promote.Path, 'read_text', return_value='    digest: sha256:' + 'c' * 64 + '\n')
        self.read.start()
        self.addCleanup(self.read.stop)

    def test_invalid_digest_is_rejected(self):
        with self.assertRaises(ValueError):
            promote.replace_digest('    digest: sha256:' + 'c' * 64, 'latest')

    def test_main_branch_cannot_be_updated(self):
        os.environ['GITHUB_REF'] = 'refs/heads/main'
        with patch.object(promote, 'api') as api:
            with self.assertRaises(ValueError):
                promote.main()
            api.assert_not_called()

    def test_stale_build_is_not_published(self):
        with patch.object(promote, 'api', return_value={'object': {'sha': 'd' * 40}}) as api:
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(promote.main(), 0)
            self.assertEqual(api.call_count, 1)

    def test_publication_is_non_forced_and_based_on_tested_commit(self):
        replies = [{'object': {'sha': self.revision}}, {'tree': {'sha': 'old-tree'}},
                   {'sha': 'new-tree'}, {'sha': 'new-commit'}, {}]
        with patch.object(promote, 'api', side_effect=replies) as api:
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(promote.main(), 0)
            self.assertEqual(api.call_args_list[3].args[1]['parents'], [self.revision])
            self.assertEqual(api.call_args_list[4].args[1], {'sha': 'new-commit', 'force': False})
            self.assertIn(self.digest, api.call_args_list[2].args[1]['tree'][0]['content'])

    def test_racing_push_is_not_overwritten(self):
        error = urllib.error.HTTPError('https://api.github.com', 422, 'Not fast-forward', {}, None)
        replies = [{'object': {'sha': self.revision}}, {'tree': {'sha': 'old-tree'}},
                   {'sha': 'new-tree'}, {'sha': 'new-commit'}, error, {'object': {'sha': 'd' * 40}}]
        with patch.object(promote, 'api', side_effect=replies) as api:
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(promote.main(), 0)
            self.assertEqual(api.call_count, 6)


if __name__ == '__main__':
    unittest.main()
