import hashlib
import io
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
try:
    import botocore  # noqa: F401
    import evidence_move as em
except ImportError:  # boto3 is installed only in the workflow
    em = None


class FakeS3:
    def __init__(self, files, locks):
        self.files, self.locks = files, locks

    def get_object(self, Bucket, Key):
        from botocore.exceptions import ClientError
        if Key not in self.files:
            raise ClientError({"Error": {"Code": "NoSuchKey"}}, "GetObject")
        return {"Body": io.BytesIO(self.files[Key])}

    def get_object_retention(self, Bucket, Key):
        return {"Retention": self.locks[Key]}


@unittest.skipIf(em is None, "boto3 not installed")
class MoveTest(unittest.TestCase):
    def row(self, seq, path, data):
        return {"seq": seq, "storage_path": path, "content_sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)}

    def test_only_matching_locked_copies_pass(self):
        good, lock = b"page", {"Mode": "GOVERNANCE", "RetainUntilDate": datetime(2028, 12, 31, 20, 59, tzinfo=timezone.utc)}
        s3 = FakeS3({"radar/a.html": good, "radar/b.html": b"changed", "radar/c.html": good},
                    {"radar/a.html": lock, "radar/b.html": lock,
                     "radar/c.html": {"Mode": "GOVERNANCE", "RetainUntilDate": datetime(2027, 1, 1, tzinfo=timezone.utc)}})
        self.assertEqual(em.check_b2(s3, "b", self.row(1, "radar/a.html", good))[0], None)
        self.assertIn("does not match", em.check_b2(s3, "b", self.row(2, "radar/b.html", good))[0])
        self.assertIn("not locked until 2028", em.check_b2(s3, "b", self.row(3, "radar/c.html", good))[0])
        self.assertIn("no Backblaze copy", em.check_b2(s3, "b", self.row(4, "radar/d.html", good))[0])


if __name__ == "__main__":
    unittest.main()
