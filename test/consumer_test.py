"""Exercise a downstream module without mutating the checkout or sharing its outputs."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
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
    @classmethod
    def setUpClass(cls):
        # Share the Bazel server and downloaded repositories, never the checkout.
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.work = Path(temp.name) / 'consumer'
        cls.work.mkdir()
        shutil.copy(ROOT / '.bazelversion', cls.work)
        cls.bazel = ['bazel', '--output_base=' + temp.name + '/output']
        # Bazel owns read-only tree artifacts and directory junctions on Windows.
        cls.addClassCleanup(subprocess.run, cls.bazel + ['clean', '--expunge'], cwd=cls.work, check=True)

    def setUp(self):
        # Restore the BUILD, module tags and edited schemas before every case.
        shutil.copytree(TEST / 'consumer', self.work, dirs_exist_ok=True)
        shutil.copy(TEST / 'petstore.yaml', self.work)
        (self.work / 'BUILD.bazel.in').replace(self.work / 'BUILD.bazel')

    def build(self, *flags, targets=('//:client', '//:unrelated'), invalid=False):
        result = subprocess.run(self.bazel + [
            'build', '--override_module=rules_openapi=' + str(ROOT),
            '--execution_log_json_file=actions.json', '--disk_cache=',
            *targets, *flags,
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
        start = original.index('cli.cli(')
        tag = original[start:original.index(')\n', start) + 2]
        invalid = tag.replace('consumer_generator', 'invalid')
        for extra, expected in [
            (tag, None),
            (tag.replace('5.0.0', '5.0.1'), 'Conflicting CLI pins'),
            (invalid.replace('5.0.0', 'bad/version'), 'expected a Maven version'),
            (invalid.replace('5.0.0', 'bad version'), 'expected a Maven version'),
            (invalid.replace('sha256 = "', 'sha256 = "x'), 'expected a 64-digit hexadecimal SHA-256'),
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

    @unittest.skipUnless(sys.platform == 'linux' and os.getenv('OPENAPI_TEST_JDKS') == '1',
                         'opt in on Linux to download both execution JDKs')
    def test_jdks(self):
        log = self.build('--noremote_accept_cached', targets=('//:java17', '//:java21'))
        # Bazel writes consecutive JSON objects, not a JSON array.
        decoder = json.JSONDecoder()
        offset = 0
        runtimes = {}
        while (start := log.find('{', offset)) != -1:
            action, offset = decoder.raw_decode(log, start)
            if action['mnemonic'] in ('OpenApiGenerate', 'OpenApiArchive'):
                runtimes[action['targetLabel'], action['mnemonic']] = action['commandArgs'][0]

        for jdk, version in [('17', b'5.0.0'), ('21', b'7.28.0')]:
            with self.subTest(jdk=jdk):
                for mnemonic in ('OpenApiGenerate', 'OpenApiArchive'):
                    self.assertIn(f'remotejdk{jdk}_', runtimes[f'//:java{jdk}', mnemonic])
                with ZipFile(self.work / f'bazel-bin/java{jdk}_codegen.srcjar') as sources:
                    self.assertEqual(sources.read('.openapi-generator/VERSION').strip(), version)
                    self.assertIn(b'class Pet ', sources.read('src/main/java/org/openapitools/client/model/Pet.java'))

    def test_invalid_inputs(self):
        (self.work / 'malformed.json').write_text('not JSON')
        (self.work / 'unresolved.json').write_text(
            (self.work / 'api.json').read_text().replace('./widget.yaml', './missing.yaml'))
        with (self.work / 'BUILD.bazel').open('a') as build:
            build.write('''
filegroup(name = "mixed", srcs = ["widget.yaml", "@consumer_generator//file"])
openapi_gen(name = "bad_plugin", spec = "petstore.yaml", language = "java", deps = [":mixed"])
[openapi_gen(name = name, spec = name + ".json", language = "java",
             codegen_cli = "@consumer_generator//file") for name in ["malformed", "unresolved"]]
''')
        for target, message in [('bad_plugin', 'expected a JAR'),
                                ('malformed', 'missing OpenAPI input'),
                                ('unresolved', 'missing.yaml')]:
            with self.subTest(target=target):
                result = subprocess.run(self.bazel + [
                    'build', '--override_module=rules_openapi=' + str(ROOT), '//:' + target,
                ], cwd=self.work, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, encoding='utf-8')
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(message, result.stdout)
                self.assertFalse((self.work / f'bazel-bin/{target}_codegen.srcjar').exists())

    def test_client(self):
        actions = self.build()
        self.assertEqual(actions.count('OpenApiGenerate'), 2)
        jar = self.work / 'bazel-bin/client_codegen.srcjar'
        model = 'src/main/java/demo/model/Widget.java'
        owner = 'src/main/java/demo/model/Owner.java'
        with ZipFile(jar) as sources:
            self.assertIn(b'getWidget(', sources.read('src/main/java/demo/api/DefaultApi.java'))
            sources.extract(model, self.work)
            sources.extract(owner, self.work)
        subprocess.run(['javac', '-d', '.', model, owner, 'Main.java'], cwd=self.work, check=True)
        output = subprocess.check_output(['java', '-cp', '.', 'Main'], cwd=self.work, text=True)
        self.assertEqual(output.strip(), 'safe $HOME value:123:42')

        warm = self.build('--nofetch')
        self.assertNotIn('OpenApiGenerate', warm)
        self.assertNotIn('OpenApiArchive', warm)
        for path, source, before, after in [
            ('schemas/Owner.yaml', owner, 'id', 'number'),
            ('widget.yaml', model, 'serial', 'revision'),
        ]:
            with self.subTest(ref=path):
                ref = self.work / path
                ref.write_text(ref.read_text().replace(before, after))
                changed = self.build('--nofetch')
                self.assertEqual(changed.count('OpenApiGenerate'), 1)
                self.assertEqual(changed.count('OpenApiArchive'), 1)
                with ZipFile(jar) as sources:
                    field_type = 'Long' if source == owner else 'String'
                    self.assertIn(f'{field_type} {after};'.encode(), sources.read(source))
                    self.assertNotIn(f'{field_type} {before};'.encode(), sources.read(source))

        spec = self.work / 'api.json'
        document = json.loads(spec.read_text())
        del document['info']
        spec.write_text(json.dumps(document))
        self.build('--nofetch', invalid=True)


if __name__ == '__main__':
    unittest.main()
