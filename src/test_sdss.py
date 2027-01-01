"""Offline SDSS regression tests. Run python -m unittest discover -s src."""

import os
import sys
import unittest
from unittest.mock import MagicMock, patch

import pandas as pd

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt5.QtWidgets import QApplication, QDialog

# Keep the catalogue clients offline, including during module initialisation.
with patch.dict(sys.modules, {name: MagicMock() for name in (
    "SciServer", "astroquery.gaia", "pyvo.dal", "astropy.io.votable", "osformat"
)}):
    from qcatalogues import cats
    import domecat


class SDSSJobTests(unittest.TestCase):
    def setUp(self):
        self.job = dict(JobID=1, Status=4, Message="Connection failed",
                        Target="test", Created_Table=None, Rows=None,
                        TimeSubmit="2023-03-12 09:00:00", TimeStart=None, TimeEnd=None)

    def test_failure_before_start(self):
        result = cats.jobDescriber(self.job)
        self.assertEqual(result["status_word"], "Failed")
        self.assertEqual(result["Message"], "Connection failed")
        self.assertIsNone(result["wait_time"])
        self.assertIsNone(result["Query_duration"])

    def test_incomplete_job_keeps_known_wait(self):
        self.job.update(Status=1, TimeStart="2023-03-12 09:00:12")
        del self.job["TimeEnd"]
        result = cats.jobDescriber(self.job)
        self.assertEqual(result["wait_time"], 12)
        self.assertIsNone(result["Query_duration"])

    def test_missing_submit_time_keeps_known_duration(self):
        self.job.update(TimeSubmit=pd.NaT, TimeStart="2023-03-12 09:00:12",
                        TimeEnd="2023-03-12 09:00:15")
        result = cats.jobDescriber(self.job)
        self.assertIsNone(result["wait_time"])
        self.assertEqual(result["Query_duration"], 3)

    def test_finished_job(self):
        self.job.update(Status=5, TimeStart="2023-03-12 09:00:00",
                        TimeEnd="2023-03-13 09:00:02")
        result = cats.jobDescriber(self.job)
        self.assertEqual(result["wait_time"], 0)
        self.assertEqual(result["Query_duration"], 86402)

    def test_failed_download_is_not_accepted(self):
        self.app = QApplication.instance() or QApplication([])
        self.job["TimeSubmit"] = pd.Timestamp(self.job["TimeSubmit"])
        with patch.object(cats, "find_table_sdss", return_value=False), \
             patch.object(cats, "download", return_value=self.job), \
             patch.object(cats, "fetch_sdss_table") as fetch, \
             patch.object(domecat, "QMessageBox") as message:
            screen = domecat.loadingScreen(catalogue="SDSS", filename="test.csv")
            self.assertEqual(screen.exec_(), QDialog.Rejected)
            fetch.assert_not_called()
            message.return_value.setText.assert_called_once_with(self.job["Message"])
            message.return_value.exec_.assert_called_once()
            self.assertIn(self.job["Message"], message.return_value.setDetailedText.call_args[0][0])

    def test_finished_download_is_accepted(self):
        self.app = QApplication.instance() or QApplication([])
        self.job.update(Status=5, Message="Finished")
        with patch.object(cats, "find_table_sdss", return_value=False), \
             patch.object(cats, "download", return_value=self.job), \
             patch.object(cats, "fetch_sdss_table") as fetch, \
             patch.object(domecat, "QMessageBox") as message:
            screen = domecat.loadingScreen(catalogue="SDSS", filename="test.csv")
            self.assertEqual(screen.exec_(), QDialog.Accepted)
            fetch.assert_called_once_with("test.csv", "test")
            message.assert_not_called()
