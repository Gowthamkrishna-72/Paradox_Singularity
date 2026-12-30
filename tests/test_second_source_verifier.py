import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "data" / "scripts"))
from verify_second_source import compare_sources


class TestSecondSourceVerifier(unittest.TestCase):
    def test_compare_sources_detects_match_and_mismatch(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            primary = root / "primary.csv"
            second = root / "second.csv"
            disc = root / "disc.csv"
            rep = root / "rep.txt"

            primary.write_text(
                "date,ticker,open,high,low,close,volume\n"
                "2024-07-01,RELIANCE,3000,3050,2990,3020,100000\n"
                "2024-07-01,TCS,3900,3950,3880,3920,50000\n",
                encoding="utf-8",
            )
            second.write_text(
                "date,ticker,open,high,low,close,volume,source_name\n"
                "01-Jul-2024,reliance,3000,3050,2990,3020,100000,TEST_FEED\n"
                "2024-07-01,TCS,3900,3950,3880,3925,50000,TEST_FEED\n",
                encoding="utf-8",
            )

            stats = compare_sources(primary, second, disc, rep)
            self.assertEqual(stats["matched"], 2)
            self.assertEqual(stats["missing_in_primary"], 0)
            self.assertEqual(stats["discrepancies"], 1)

    def test_missing_second_source_raises_blocked(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with self.assertRaises(FileNotFoundError):
                compare_sources(
                    root / "primary.csv",
                    root / "missing.csv",
                    root / "disc.csv",
                    root / "rep.txt",
                )


if __name__ == "__main__":
    unittest.main()
