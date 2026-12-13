"""Exercise a downstream module without mutating the checkout or sharing its outputs."""

import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from zipfile import ZipFile

TEST = Path(__file__).resolve().parent
ROOT = TEST.parent


class GeneratorOptionsTest(unittest.TestCase):
    def test_options(self):
        def api(suffix):
            with ZipFile(ROOT / f'bazel-bin/test/petstore_java{suffix}_codegen.srcjar') as jar:
                return jar.read('src/main/java/io/swagger/client/api/PetsApi.java'), jar.namelist()

        default, files = api('')
        self.assertIn(b'listPets(Integer limit)', default)
        self.assertIn('src/test/java/io/swagger/client/api/PetsApiTest.java', files)
        self.assertIn(b'import feign.', api('_feign')[0])
        self.assertIn(b'listPets(java.math.BigDecimal limit)', api('_bigdecimal')[0])
        self.assertFalse(any(path.startswith('src/test/') for path in api('_no_tests')[1]))


class ConsumerTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.work = Path(temp.name) / 'consumer'
        shutil.copytree(TEST / 'consumer', self.work)
        shutil.copy(TEST / 'petstore.yaml', self.work)
        shutil.copy(ROOT / '.bazelversion', self.work)
        (self.work / 'BUILD.bazel.in').rename(self.work / 'BUILD.bazel')
        self.bazel = ['bazel', '--output_base=' + temp.name + '/output']
        # Bazel owns read-only tree artifacts and directory junctions on Windows.
        self.addCleanup(subprocess.run, self.bazel + ['clean', '--expunge'], cwd=self.work, check=True)

    def build(self, *flags, invalid=False):
        result = subprocess.run(self.bazel + [
            'build', '--override_module=rules_openapi=' + str(ROOT),
            '--execution_log_json_file=actions.json', '--disk_cache=',
            '//:client', '//:unrelated', *flags,
        ], cwd=self.work, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, encoding='utf-8')
        if invalid:
            self.assertNotEqual(result.returncode, 0)
            self.assertIn('SpecValidationException', result.stdout)
            self.assertIn('info', result.stdout)
        else:
            self.assertEqual(result.returncode, 0, result.stdout)
        return (self.work / 'actions.json').read_text(encoding='utf-8')

    def test_cli_pins(self):
        module = self.work / 'MODULE.bazel'
        original = module.read_text()
        tag = original[original.index('cli.cli('):original.index('use_repo(')]
        for extra, expected in [
            (tag, None),
            (tag.replace('5.0.0', '5.0.1'), 'Conflicting CLI pins'),
            (tag.replace('consumer_generator', 'invalid').replace('5.0.0', 'bad/version'), 'expected a Maven version'),
        ]:
            with self.subTest(expected=expected):
                module.write_text(original + extra)
                result = subprocess.run(self.bazel + [
                    'build', '--override_module=rules_openapi=' + str(ROOT),
                    '@consumer_generator//file',
                ], cwd=self.work, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, encoding='utf-8')
                if expected:
                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn(expected, result.stdout)
                else:
                    self.assertEqual(result.returncode, 0, result.stdout)

    def test_client(self):
        actions = self.build()
        self.assertEqual(actions.count('OpenApiGenerate'), 2)
        jar = self.work / 'bazel-bin/client_codegen.srcjar'
        model = 'src/main/java/demo/model/Widget.java'
        with ZipFile(jar) as sources:
            self.assertIn(b'getWidget(', sources.read('src/main/java/demo/api/DefaultApi.java'))
            sources.extract(model, self.work)
        subprocess.run(['javac', '-d', '.', model, 'Main.java'], cwd=self.work, check=True)
        output = subprocess.check_output(['java', '-cp', '.', 'Main'], cwd=self.work, text=True)
        self.assertEqual(output.strip(), 'safe $HOME value:123')

        warm = self.build('--nofetch')
        self.assertNotIn('OpenApiGenerate', warm)
        self.assertNotIn('OpenApiArchive', warm)
        ref = self.work / 'widget.yaml'
        ref.write_text(ref.read_text().replace('serial', 'revision'))
        changed = self.build('--nofetch')
        self.assertEqual(changed.count('OpenApiGenerate'), 1)
        self.assertEqual(changed.count('OpenApiArchive'), 1)
        with ZipFile(jar) as sources:
            self.assertIn(b'String revision;', sources.read(model))
            self.assertNotIn(b'String serial;', sources.read(model))

        spec = self.work / 'api.json'
        document = json.loads(spec.read_text())
        del document['info']
        spec.write_text(json.dumps(document))
        self.build('--nofetch', invalid=True)


if __name__ == '__main__':
    unittest.main()
