from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch

from scripts import upload_validated_to_s3 as upload
from scripts.run_reconciliation_pipeline import exclusive_run


class Operations(TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.a, self.b = [self.root / f"cm0{i}Apr2022bhav.csv" for i in (1, 2)]
        self.a.write_bytes(b"first")
        self.b.write_bytes(b"second")

    def test_cursor(self):
        self.assertEqual(upload.selected_files(self.root, 1), [self.a])
        self.assertEqual(upload.selected_files(self.root, 1, self.a.name), [self.b])
        with self.assertRaises(ValueError):
            upload.selected_files(self.root, 1, "unknown")

    def test_archive_is_separate(self):
        first = upload.revision_key(self.a, b"first")
        self.assertNotEqual(first, upload.revision_key(self.a, b"correction"))
        self.assertTrue(first.startswith("validated/nse_revisions/year=2022/month=04/day=01/"))
        self.assertTrue(upload.build_s3_key(self.a).startswith("validated/nse_bhavcopy/"))

    @patch.object(upload, "BUCKET_NAME", "test")
    @patch.object(upload, "object_exists", side_effect=[False, True])
    def test_conditional_put_and_skip(self, exists):
        client = Mock()
        self.assertEqual(upload.upload_file_to_s3(client, self.a, True), "Uploaded")
        self.assertEqual(upload.upload_file_to_s3(client, self.a, True), "Skipped")
        client.put_object.assert_called_once()
        self.assertEqual(client.put_object.call_args.kwargs["IfNoneMatch"], "*")
        self.assertEqual(client.put_object.call_args.kwargs["Body"], b"first")

    def test_exclusive_writer_and_release_on_failure(self):
        with self.assertRaises(ValueError), exclusive_run(self.root):
            with self.assertRaises(RuntimeError), exclusive_run(self.root):
                self.fail("Second writer entered")
            raise ValueError("Simulated interruption")
        with exclusive_run(self.root):
            self.assertTrue(self.root.exists())

    def test_provider_output_and_correction(self):
        from datetime import date
        from scripts.load_bhavcopy_data import download, schedule
        day = date(2022, 4, 1)
        self.assertEqual(list(schedule(day, date(2022, 4, 2), {date(2022, 4, 2)})), [day])
        provider = Mock()
        self.assertEqual(download(day, self.root, provider), "present")
        provider.assert_not_called()
        with self.assertRaises(ValueError):
            download(day, self.root, provider, True)
        self.assertEqual(self.a.read_bytes(), b"first")
        provider.side_effect = lambda _, dest: (Path(dest) / self.a.name).write_bytes(b"new")
        self.assertEqual(download(day, self.root, provider, True), "downloaded")
        self.assertEqual(self.a.read_bytes(), b"new")
        self.assertEqual(next(self.root.glob("revisions/*/*.csv")).read_bytes(), b"first")
