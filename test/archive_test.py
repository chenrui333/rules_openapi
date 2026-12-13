"""Check the packager with inputs not produced by normal generators."""

import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from zipfile import ZipFile


class ArchiveTest(unittest.TestCase):
    def test_portable_entries(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / 'sources'
            (root / 'a').mkdir(parents=True)
            jar = Path(tmp) / 'client.srcjar'
            subprocess.run(['javac', '-d', tmp, 'openapi/Archive.java'], check=True)
            command = ['java', '-cp', tmp, 'Archive', root, jar]
            (root / 'a/model').write_text('model')
            (root / 'a.txt').write_text('metadata')
            subprocess.run(command, check=True)
            with ZipFile(jar) as archive:
                self.assertEqual(archive.namelist(), ['a.txt', 'a/model'])
                self.assertEqual(archive.read('a/model'), b'model')
            original = jar.read_bytes()
            os.utime(root / 'a/model', (1, 1))
            subprocess.run(['java', '-Duser.timezone=Asia/Tokyo', *command[1:]], check=True)
            self.assertEqual(original, jar.read_bytes())

            unicode_file = root / '資料.txt'
            unicode_file.write_text('café', encoding='utf-8')
            subprocess.run(command, check=True)
            with ZipFile(jar) as archive:
                self.assertEqual(archive.read('資料.txt').decode(), 'café')
            original = jar.read_bytes()

            # Case-sensitive hosts can produce archives that overwrite files
            # on other filesystems. Do not replace the last good archive.
            for alias in ['a.txt.', 'a.txt ', 'A.TXT']:
                with self.subTest(alias=alias):
                    path = root / alias
                    if path.exists():
                        self.assertTrue(path.samefile(root / 'a.txt'))
                        continue
                    path.write_text('different')
                    result = subprocess.run(command, stderr=subprocess.PIPE, text=True)
                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn('Conflicting archive paths', result.stderr)
                    self.assertEqual(original, jar.read_bytes())
                    path.unlink()

            for name in ['folder\\name', 'C:relative', 'link']:
                with self.subTest(name=name):
                    path = root / name
                    if name == 'link':
                        path.symlink_to(jar)
                    else:
                        path.touch()
                    result = subprocess.run(command, stderr=subprocess.PIPE, text=True)
                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn('Unexpected link' if name == 'link' else 'Non-portable', result.stderr)
                    self.assertEqual(original, jar.read_bytes())
                    path.unlink()


if __name__ == '__main__':
    unittest.main()
