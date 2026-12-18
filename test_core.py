"""Автотесты ядра: python -m unittest -v"""
import os
import sqlite3
import tempfile
import unittest

import crypto_utils as cu
import generator
from storage import Entry, Vault, VaultError, VaultLockedError, WrongPasswordError

FAST_N = 2 ** 10  # быстрый KDF только для тестов
MASTER = "correct horse battery"


class CryptoTests(unittest.TestCase):
    def setUp(self):
        self.key = cu.derive_key("pw", cu.new_salt(), n=FAST_N)

    def test_roundtrip(self):
        blob = cu.encrypt(self.key, "секрет", b"f")
        self.assertEqual(cu.decrypt(self.key, blob, b"f"), "секрет")

    def test_nonce_is_random(self):
        self.assertNotEqual(cu.encrypt(self.key, "a"), cu.encrypt(self.key, "a"))

    def test_wrong_key(self):
        blob = cu.encrypt(self.key, "x")
        other = cu.derive_key("other", cu.new_salt(), n=FAST_N)
        with self.assertRaises(cu.DecryptError):
            cu.decrypt(other, blob)

    def test_tampered_data(self):
        blob = bytearray(cu.encrypt(self.key, "x"))
        blob[-1] ^= 1
        with self.assertRaises(cu.DecryptError):
            cu.decrypt(self.key, bytes(blob))

    def test_wrong_aad(self):
        blob = cu.encrypt(self.key, "x", b"password")
        with self.assertRaises(cu.DecryptError):
            cu.decrypt(self.key, blob, b"username")

    def test_short_blob(self):
        with self.assertRaises(cu.DecryptError):
            cu.decrypt(self.key, b"short")


class VaultTests(unittest.TestCase):
    def setUp(self):
        fd, self.path = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        self.vault = Vault(self.path, kdf_n=FAST_N)
        self.vault.create(MASTER)

    def tearDown(self):
        os.remove(self.path)

    def test_create_and_unlock(self):
        self.vault.lock()
        self.assertFalse(self.vault.is_unlocked)
        self.vault.unlock(MASTER)
        self.assertTrue(self.vault.is_unlocked)

    def test_wrong_master_password(self):
        self.vault.lock()
        with self.assertRaises(WrongPasswordError):
            self.vault.unlock("wrong password")
        self.assertFalse(self.vault.is_unlocked)

    def test_short_master_password_rejected(self):
        fd, path = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        try:
            with self.assertRaises(VaultError):
                Vault(path, kdf_n=FAST_N).create("short")
        finally:
            os.remove(path)

    def test_create_twice_rejected(self):
        with self.assertRaises(VaultError):
            self.vault.create("another master")

    def test_locked_vault_denies_access(self):
        self.vault.lock()
        with self.assertRaises(VaultLockedError):
            self.vault.list_entries()
        with self.assertRaises(VaultLockedError):
            self.vault.add_entry(Entry(title="x", password="y"))

    def test_crud(self):
        eid = self.vault.add_entry(Entry(title="GitHub", username="alice", password="p1",
                                         url="https://github.com", notes="note"))
        e = self.vault.get_entry(eid)
        self.assertEqual((e.title, e.username, e.password, e.notes), ("GitHub", "alice", "p1", "note"))

        e.password = "p2"
        e.title = "GitHub 2"
        self.vault.update_entry(e)
        e2 = self.vault.get_entry(eid)
        self.assertEqual((e2.title, e2.password), ("GitHub 2", "p2"))

        self.vault.delete_entry(eid)
        with self.assertRaises(VaultError):
            self.vault.get_entry(eid)

    def test_validation(self):
        with self.assertRaises(VaultError):
            self.vault.add_entry(Entry(title="  ", password="p"))
        with self.assertRaises(VaultError):
            self.vault.add_entry(Entry(title="t", password=""))

    def test_delete_missing(self):
        with self.assertRaises(VaultError):
            self.vault.delete_entry(9999)

    def test_search(self):
        self.vault.add_entry(Entry(title="Gmail", username="bob@mail.com", password="a", url="mail.google.com"))
        self.vault.add_entry(Entry(title="Банк", username="ivan", password="b"))
        self.assertEqual([e.title for e in self.vault.list_entries("gma")], ["Gmail"])
        self.assertEqual([e.title for e in self.vault.list_entries("bob")], ["Gmail"])
        self.assertEqual([e.title for e in self.vault.list_entries("БАНК")], ["Банк"])
        self.assertEqual(self.vault.list_entries("нет такого"), [])
        self.assertEqual(len(self.vault.list_entries("")), 2)

    def test_list_has_no_passwords(self):
        self.vault.add_entry(Entry(title="T", username="u", password="secret-pass", notes="n"))
        e = self.vault.list_entries()[0]
        self.assertEqual((e.password, e.notes), ("", ""))

    def test_no_plaintext_in_file(self):
        self.vault.add_entry(Entry(title="GitHub", username="alice_login",
                                   password="SuperSecret123", notes="private_note"))
        with open(self.path, "rb") as f:
            raw = f.read()
        for secret in (b"SuperSecret123", b"alice_login", b"private_note", MASTER.encode()):
            self.assertNotIn(secret, raw)
        self.assertIn(b"GitHub", raw)  # название хранится открыто по замыслу

    def test_field_swap_detected(self):
        eid = self.vault.add_entry(Entry(title="T", username="u", password="p"))
        conn = sqlite3.connect(self.path)
        conn.execute("UPDATE entries SET username = password WHERE id = ?", (eid,))
        conn.commit()
        conn.close()
        with self.assertRaises(cu.DecryptError):
            self.vault.get_entry(eid)

    def test_persistence_between_sessions(self):
        eid = self.vault.add_entry(Entry(title="T", password="persist"))
        again = Vault(self.path)
        self.assertTrue(again.is_initialized())
        again.unlock(MASTER)
        self.assertEqual(again.get_entry(eid).password, "persist")


class GeneratorTests(unittest.TestCase):
    def test_length_and_sets(self):
        for _ in range(50):
            p = generator.generate_password(12)
            self.assertEqual(len(p), 12)
            self.assertTrue(any(c in generator.LOWER for c in p))
            self.assertTrue(any(c in generator.UPPER for c in p))
            self.assertTrue(any(c in generator.DIGITS for c in p))
            self.assertTrue(any(c in generator.SYMBOLS for c in p))

    def test_only_digits(self):
        p = generator.generate_password(20, lower=False, upper=False, symbols=False)
        self.assertTrue(p.isdigit())

    def test_invalid_params(self):
        with self.assertRaises(ValueError):
            generator.generate_password(4)
        with self.assertRaises(ValueError):
            generator.generate_password(100)
        with self.assertRaises(ValueError):
            generator.generate_password(16, False, False, False, False)

    def test_uniqueness(self):
        self.assertEqual(len({generator.generate_password(16) for _ in range(100)}), 100)

    def test_strength_labels(self):
        self.assertEqual(generator.estimate_strength("")[1], "пусто")
        self.assertEqual(generator.estimate_strength("abc")[1], "слабый")
        self.assertEqual(generator.estimate_strength(generator.generate_password(32))[1], "сильный")


if __name__ == "__main__":
    unittest.main()
