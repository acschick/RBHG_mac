"""Byte-preserving merge, seed provenance, and preservation on failure."""

import hashlib
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from rbhg_gui.merge import merge_vectors, MergeCancelled


class MergeTest(unittest.TestCase):
    def part(self, directory, number, data, events):
        path = Path(directory) / f"worker_{number:03d}/vectors/vectors_{number}.txt"
        path.parent.mkdir(parents=True)
        path.write_bytes(data)
        return {"job": number, "seed": 123 + number, "stage": "Complete", "events": events, "requested": events}, path

    def test_numeric_order_exact_bytes_and_seed_event_ranges(self):
        with tempfile.TemporaryDirectory() as directory:
            ten, path10 = self.part(directory, 10, b" 4.1,2,.3,0,1.8,1.5,-.1,0,1.2,1,0,0,0\n", 1)
            two, path2 = self.part(directory, 2, b" 4.02,2,.3,0,1.8,1.5,-.1,0,1.2,1,0,0,0\n" * 2, 2)
            expected = path2.read_bytes() + path10.read_bytes()
            result = merge_vectors(directory, [ten, two])
            self.assertEqual((Path(directory) / "vectors.txt").read_bytes(), expected)
            self.assertEqual(result["sha256"], hashlib.sha256(expected).hexdigest())
            self.assertEqual(result["events"], 3)
            self.assertEqual([(p["job"], p["seed"], p["first_event"], p["last_event"]) for p in result["parts"]],
                             [(2, 125, 1, 2), (10, 133, 3, 3)])
            for part in result["parts"]:
                chunk = expected[part["byte_offset"]:part["byte_offset"] + part["byte_length"]]
                self.assertEqual(hashlib.sha256(chunk).hexdigest(), part["sha256"])
            self.assertTrue(path2.exists() and path10.exists())  # caller removes after saving provenance

    def test_truncated_or_wrong_count_input_keeps_originals(self):
        for data, count in ((b"complete\nincomplete", 2), (b"one\n", 2)):
            with self.subTest(data=data), tempfile.TemporaryDirectory() as directory:
                job, path = self.part(directory, 0, data, count)
                with self.assertRaises(ValueError):
                    merge_vectors(directory, [job])
                self.assertEqual(path.read_bytes(), data)
                self.assertFalse((Path(directory) / "vectors.txt").exists())
                self.assertFalse((Path(directory) / ".vectors.txt.merging").exists())

    def test_failed_verification_keeps_all_inputs(self):
        with tempfile.TemporaryDirectory() as directory:
            job, path = self.part(directory, 0, b"event\n", 1)
            with patch("rbhg_gui.merge.file_sha256", return_value="wrong checksum"):
                with self.assertRaises(IOError):
                    merge_vectors(directory, [job])
            self.assertTrue(path.exists())
            self.assertFalse((Path(directory) / "vectors.txt").exists())

    def test_multiple_chunks_and_existing_destination(self):
        with tempfile.TemporaryDirectory() as directory:
            data = (b"1," * 12 + b"1\n") * 100000
            job, path = self.part(directory, 0, data, 100000)
            result = merge_vectors(directory, [job])
            self.assertEqual(result["bytes"], len(data))
            with self.assertRaises(FileExistsError):
                merge_vectors(directory, [job])
            self.assertEqual((Path(directory) / "vectors.txt").read_bytes(), data)

    def test_cancelled_merge_keeps_interim_files(self):
        with tempfile.TemporaryDirectory() as directory:
            job, path = self.part(directory, 0, b"event\n", 1)
            with self.assertRaises(MergeCancelled):
                merge_vectors(directory, [job], cancelled=lambda: True)
            self.assertTrue(path.is_file())
            self.assertFalse((Path(directory) / "vectors.txt").exists())


if __name__ == "__main__":
    unittest.main()
