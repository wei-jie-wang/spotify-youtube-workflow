import io
import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from app.api import APIError, request
from app.spotify import Spotify
from app.storage import read, write


class APITests(unittest.TestCase):
    def test_quota_error_does_not_expose_key(self):
        error = HTTPError('https://example.test?key=SECRET', 403, 'forbidden', {}, io.BytesIO())
        with patch('app.api.urlopen', side_effect=error):
            with self.assertRaises(APIError) as caught:
                request('https://example.test', {'key': 'SECRET'})
        self.assertNotIn('SECRET', str(caught.exception))
        self.assertEqual(caught.exception.status, 403)

    def test_rate_limit_retried(self):
        error = HTTPError('https://example.test', 429, 'rate limit', {'Retry-After': '0'}, io.BytesIO())
        with patch('app.api.urlopen', side_effect=[error, io.BytesIO(b'{"ok":true}')]) as send:
            with patch('app.api.time.sleep'):
                self.assertEqual(request('https://example.test'), {'ok': True})
        self.assertEqual(send.call_count, 2)

    def test_refresh_preserves_refresh_token(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            write(root / 'tokens/spotify.json', {'access_token': 'expired', 'refresh_token': 'refresh', 'expires_at': time.time() - 1}, private=True)
            with patch.dict('os.environ', {'SPOTIFY_CLIENT_ID': 'client'}):
                with patch('app.spotify.request', return_value={'access_token': 'new', 'expires_in': 3600}):
                    self.assertEqual(Spotify(root).token(), 'new')
            self.assertEqual(read(root / 'tokens/spotify.json')['refresh_token'], 'refresh')
            if os.name != 'nt':
                self.assertEqual((root / 'tokens/spotify.json').stat().st_mode & 0o777, 0o600)
