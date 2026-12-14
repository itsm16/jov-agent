import os
import unittest
from unittest.mock import patch

from api.config import (
    DEFAULT_CORS_ORIGINS,
    cors_allow_credentials,
    cors_origins,
)


class CorsTests(unittest.TestCase):
    def test_defaults_to_local_clients(self):
        with patch.dict(os.environ, {"CORS_ORIGINS": ""}):
            self.assertEqual(cors_origins(), list(DEFAULT_CORS_ORIGINS))

    def test_parses_comma_separated_origins(self):
        with patch.dict(
            os.environ,
            {
                "CORS_ORIGINS": (
                    " https://client.example.com/ , "
                    "https://admin.example.com "
                )
            },
        ):
            self.assertEqual(
                cors_origins(),
                [
                    "https://client.example.com",
                    "https://admin.example.com",
                ],
            )

    def test_wildcard_disables_credentials(self):
        with patch.dict(os.environ, {"CORS_ORIGINS": "*"}):
            origins = cors_origins()
            self.assertEqual(origins, ["*"])
            self.assertFalse(cors_allow_credentials(origins))

    def test_explicit_origins_keep_credentials(self):
        origins = ["https://client.example.com"]
        self.assertTrue(cors_allow_credentials(origins))


if __name__ == "__main__":
    unittest.main()
