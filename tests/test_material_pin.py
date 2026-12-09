"""Verify that altered executable bytes are rejected before subprocess invocation."""
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import verify_material


class MaterialPinTest(unittest.TestCase):
    def test_changed_checker_is_rejected_before_invocation(self):
        with tempfile.TemporaryDirectory() as scratch:
            root=Path(scratch).resolve()
            contract=root/"contracts/paving"
            shutil.copytree(verify_material.CONTRACT,contract)
            checker=contract/"scripts/paving_material_review.py"
            checker.write_bytes(checker.read_bytes()+b"\n")
            with patch.object(verify_material,"ROOT",root), patch.object(verify_material,"CONTRACT",contract):
                with patch.object(verify_material.subprocess,"run") as child:
                    with self.assertRaisesRegex(ValueError,"before checker invocation"):
                        verify_material.main()
                    child.assert_not_called()


if __name__=="__main__":
    unittest.main()
