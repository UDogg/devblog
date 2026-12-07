import unittest
from devjournal.crypto import create_key, encrypt_articles, decrypt_articles
from devjournal.store import validate_articles, new_article


class CoreTests(unittest.TestCase):
    def test_encrypt_round_trip(self):
        key = create_key()
        articles = [new_article("A title", "A description", "Hello **world**")]
        encrypted = encrypt_articles(articles, key)
        self.assertEqual(decrypt_articles(encrypted, key), articles)
        self.assertNotIn("Hello", str(encrypted))

    def test_hard_cap_three(self):
        articles = [new_article(f"Title {i}", "Description", "Content") for i in range(3)]
        validate_articles(articles)
        articles.append(new_article("Fourth", "Description", "Content"))
        with self.assertRaises(ValueError):
            validate_articles(articles)

    def test_tampering_is_rejected(self):
        key = create_key()
        envelope = encrypt_articles([], key)
        envelope["ciphertext"] = envelope["ciphertext"][:-4] + "AAAA"
        with self.assertRaises(Exception):
            decrypt_articles(envelope, key)


if __name__ == "__main__":
    unittest.main()
