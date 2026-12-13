# OpenAPI rules for Bazel <!-- omit in toc -->

[![Main](https://github.com/chenrui333/rules_openapi/actions/workflows/main.yml/badge.svg)](https://github.com/chenrui333/rules_openapi/actions/workflows/main.yml)

> [Bazel](https://bazel.build/) rules for generating sources and libraries from [openapi](https://www.openapis.org/) schemas.

- [Rules](#rules)
- [Getting started](#getting-started)
- [OpenAPI generator](#openapi-generator)
- [openapi_gen](#openapi_gen)

## Rules

* [openapi_gen](#openapi_gen)

## Compatibility policy

| Component | Current support and upgrade policy |
| --- | --- |
| Bazel | Bzlmod: 7.7.3, 8.9.0 and the pinned 9.x. The oldest CI lane is the tested floor. WORKSPACE is migration-only on Bazel 7. |
| Java | Use a full execution JDK 17 or 21. The archive tool targets Java 11 bytecode; individual generators and plugins can require newer JDKs. |
| Generators | Existing pins below are compatibility fixtures, not a promise that upstream still maintains them. Prefer explicit, SHA-256-pinned OpenAPI Generator versions for new clients. |

Keep the Bazel 7 consumer green on every dependency upgrade. `rules_java`
10 requires Bazel 8, so Renovate groups updates within 9.x. Major updates
require dashboard approval; merging is manual. Change generator versions and
their checksums together, verifying the exact standalone artifact against
the upstream distribution. Do not update behavior fixtures solely to make
a failing upgrade green.

Announce proposed removals in the changelog with a working replacement and
retain the old path for at least one published release before removing it
in an approved major release. Candidates are `native.bind`, the WORKSPACE
helper, pre-5 OpenAPI `-D` handling and the Swagger RC-specific JDK workaround.
None is removed on this line.

## Getting started

Use Bazelisk and a full JDK (17 or 21). For a local checkout next to your
project, add this to `MODULE.bazel`:

```python
bazel_dep(name = "rules_openapi")
local_path_override(module_name = "rules_openapi", path = "../rules_openapi")
```

In `BUILD.bazel`:

```python
load("@rules_openapi//openapi:openapi.bzl", "openapi_gen")

openapi_gen(
    name = "client",
    language = "java",
    spec = "petstore.yaml",
)
```

`bazel build //:client` produces `bazel-bin/client_codegen.srcjar`.
Use `--output_groups=sources` to request the unpacked tree instead.

### Bazel 7 WORKSPACE migration

When Bzlmod is disabled, loading the rule file during WORKSPACE evaluation
can introduce a cycle before `rules_java` is registered. Declare the CLI
using the repository-only entry point after adding the rules repository:

```python
local_repository(name = "io_bazel_rules_openapi", path = "../rules_openapi")
load("@io_bazel_rules_openapi//openapi:extensions.bzl", "cli_repository")

cli_repository(
    name = "io_bazel_rules_openapi_cli",
    provider = "swagger",
    version = "2.4.16",
    sha256 = "154b5a37254a3021a8cb669a1c57af78b45bb97e89e0425e3f055b1c79f74a93",
)
```

Load `openapi_gen` in BUILD files from `@io_bazel_rules_openapi`.
When migrating, `bazel_dep(name = "rules_openapi", repo_name = "io_bazel_rules_openapi")`
keeps these load statements working. New consumers should use Bzlmod.

### Testing a release candidate

From a clean checkout with Python 3.12+, Node, curl, Bazelisk and a full JDK,
run `python3 tools/release.py 0.0.1`. This example version is disposable.
The script packages **committed HEAD** twice, checks reproducibility, uses a
checksum-pinned `publish-to-bcr` CLI to generate an entry, and installs it
from a temporary file registry. The standalone `.bcr/test` module uses the
version from the archive, not a local override. No tag or release is created.
Use `USE_BAZEL_VERSION` to repeat on another supported Bazel line.

The [release workflow](.github/workflows/release.yml) defaults to a dry run.
Live operations are separate manual dispatches from `master`, each requiring
the exact operation and version confirmation plus a protected GitHub
environment with required reviewers. Before enabling either:

1. Confirm module-name ownership and the [BCR requirements](https://github.com/bazelbuild/bazel-central-registry/blob/main/docs/README.md).
   The unrelated `tomato-bazel` third-party registry also uses `rules_openapi`;
   check registry order before combining those ecosystems.
2. Review the [changelog](CHANGELOG.md), approve a version and restrict the
   `release` and `submit-bcr` environments to `master`. Require independent
   reviewers, disallow self-approval and restrict tag changes.
3. For BCR submission, provision the configured registry fork and an
   environment-only `publish_token` scoped to the required fork and PR work.
   Never add a repository-wide fallback token. Submission checks that the
   released tag points to the tested commit and its asset has the expected
   digest. It opens a draft registry PR, not an automatic registry merge.

## OpenAPI generator

The default is Swagger Codegen 2.4.16 for Swagger 2.0 specs. For OpenAPI 3.0,
register a separate CLI in `MODULE.bazel`:

```python
cli = use_extension("@rules_openapi//openapi:extensions.bzl", "generators")
cli.cli(
    name = "my_openapi",
    provider = "openapi",
    version = "5.0.0",
    sha256 = "839fade01e54ce1eecf012b8c33adb1413cff0cf2e76e23bc8d7673f09626f8e",
)
use_repo(cli, "my_openapi")
```

Set `codegen_cli = "@my_openapi//file"` on `openapi_gen`. Give each CLI a
unique repository name across the module graph. Identical declarations share
a download; conflicting pins fail rather than selecting a version silently.
The extension downloads SHA-256-checked standalone
JARs from Maven Central. See the [consumer fixture](test/consumer) for a
split specification and custom Java model template.

| Provider | Versions exercised | Clients |
| --- | --- | --- |
| `swagger` | 2.4.16 | Java, Go |
| `swagger` | 3.0.0-rc1 | Java only; Go rejection tested |
| `swaggerv3` | 3.0.43 | Java, Go |
| `openapi` | 3.3.4, 4.3.1, 5.0.0 | Java, Go; Scala STTP on 4 and 5 |
| `openapi` | 7.28.0 | Go, Python, TypeScript Fetch (OpenAPI 3.1 fixture) |

Run `bash test/languages/check.sh` with Go, Python 3 and npm to test a
required property and a nullable OpenAPI 3.1 field. On Linux x86-64 with
CPython 3.11–3.14, append `--python-runtime` to install hash-locked wheels
in a disposable virtual environment and run generated Python validation and
JSON round trips. The same script exercises Go JSON decoding and TypeScript
type checking and runs the generated TypeScript converters under Node.

Run `OPENAPI_TEST_JDKS=1 python3 test/consumer_test.py ConsumerTest` on Linux
to build the same specification with Generator 5 on JDK 17 and Generator 7
on JDK 21. The Java fixture follows `api.json` → `widget.yaml` →
`schemas/Owner.yaml`; declare every referenced file in `spec_refs`, including
indirect references, so changing the owner's ID invalidates the right action.

Generator 7.28.0 labels
3.1 support beta. This fixture is not a claim of complete JSON Schema support.

### Migrating from Swagger

For [#27](https://github.com/chenrui333/rules_openapi/issues/27), a future
major release could default to OpenAPI Generator. Do not assume a drop-in
replacement: the default Java Petstore outputs have no common Java paths
between Swagger 2.4.16 and OpenAPI Generator 5. Pin the current CLI to
preserve the old behavior, then compare a second `openapi_gen` target using
the new CLI. Set `model_package`, `api_package`, and `invoker_package`
explicitly where needed, update dependencies and templates, then switch the
consumer label. Reverting that label is the rollback.

The Java package default changes from `io.swagger.client` to
`org.openapitools.client`. Keep the old target until consumers compile and pass
their tests. The default remains Swagger 2.4.16. `language = "go"` selects
a JVM-based generator, not the native go-swagger tool.

The Bzlmod matrix covers Bazel 7.7.3, 8.9.0 and the pinned Bazel 9 version.
Run `make test` on Linux or macOS with Python 3, `unzip`, `shasum` and a
JDK on PATH. It performs a clean rebuild; use `bazel build //test/...` for
a fast incremental build. Windows CI builds both Java generators, then
compiles and runs the downstream model and checks incremental builds and
validation errors with `python test/consumer_test.py ConsumerTest`.

## openapi_gen

```python
openapi_gen(name, spec, language, **options)
```

This generates a `.srcjar` archive containing generated source files from a given openapi specification.

Declare local references in `spec_refs` and use relative `$ref` paths.
Treat specs, generator plugins and templates as trusted build inputs. Remote
references may bypass Bazel's input tracking and return stale cached output.
Vendor them locally, declare `spec_refs`, and enforce network isolation in
the sandbox or remote executor. `--nofetch` only controls repository fetching.
The archive step rejects ambiguous entries (including case, canonical Unicode
and trailing dot/space collisions); it does not isolate the generator. Use
unique model names across platforms. A case-insensitive filesystem can
already overwrite files during generation, before packaging sees them.

`template_dir` accepts a generated directory or a filegroup with at least one
top-level template and optional nested partials. `import_mappings` takes the
CLI's comma-separated string.
The CLI parses these strings, including commas, after Bazel passes each
argument literally. Only use trusted plugins. `deps` accepts Java targets
or filegroups containing exclusively JAR files.

### Troubleshooting references

If a URL changes but Bazel returns an older client, the response was not in
the action key. Replace the URL with a relative path, vendor the schema
and list every referenced file, including nested references, in `spec_refs`.
Run a sandboxed build with `--sandbox_default_allow_network=false` and check
the resulting model. A generator validation error about an unresolved
reference usually means a missing declared file or incorrect relative path.

For a renamed standalone JAR, set `codegen_cli_provider` to `swagger`,
`swaggerv3` or `openapi`. With OpenAPI Generator, also supply
`openapi_major_version` when using `system_properties` without a versioned
filename. Version 5 and later use `--global-property` instead of `-D`.

<table class="table table-condensed table-bordered table-params">
  <colgroup>
    <col class="col-param" />
    <col class="param-description" />
  </colgroup>
  <thead>
    <tr>
      <th colspan="2">Attributes</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td><code>name</code></td>
      <td>
        <code>Name, required</code>
        <p>A unique name for this rule.</p>
      </td>
    </tr>
    <tr>
      <td><code>spec</code></td>
      <td>
        <code>String, required</code>
        <p>
          Label of a <code>.yaml</code>, <code>.yml</code> or <code>.json</code> specification
        </p>
      </td>
    </tr>
    <tr>
      <td><code>language</code></td>
      <td>
        <code>String, required</code>
        <p>Name of language to generate.</p>
        <p>If you wish to use a custom language, you'll need to create a jar containing your <a href="https://github.com/swagger-api/swagger-codegen#making-your-own-codegen-modules">custom codegen module</a>, then use <code>deps</code> to add the custom codegen module to the classpath.</p>
        <p>
          Note, not all swagger codegen provided languages generate the exact same source given the exact same set of arguments.
          Be aware of this in cases where you expect bazel not to perform a previous executed action for the same sources.
        </p>
      </td>
    </tr>
    <tr>
      <td><code>api_package</code></td>
      <td>
        <code>String, optional</code>
        <p>package for api.</p>
      </td>
    </tr>
    <tr>
      <td><code>model_package</code></td>
      <td>
        <code>String, optional</code>
        <p>package for models.</p>
      </td>
    </tr>
    <tr>
      <td><code>invoker_package</code></td>
      <td>
        <code>String, optional</code>
        <p>package for invoker.</p>
      </td>
    </tr>
    <tr>
      <td><code>additional_properties</code></td>
      <td>
        <code>Dict of strings, optional</code>
        <p>Additional properties that can be referenced by the codegen
        templates. This allows setting parameters that you'd normally put in
        <code>config.json</code>, for example the Java library template:</p>
        <pre>
    language = "java",
    additional_properties = {
        "library": "feign",
    },</pre>
      </td>
    </tr>
    <tr>
      <td><code>system_properties</code></td>
      <td>
        <code>Dict of strings, optional</code>
        <p>System properties to pass to swagger-codegen.  This allows setting parameters that you'd normally
        set with <code>-D</code>, for example to disable test generation:</p>
        <pre>
    language = "java",
    system_properties = {
        "apiTests": "false",
        "modelTests": "false",
    },</pre>
      </td>
    </tr>
    <tr>
      <td><code>type_mappings</code></td>
      <td>
        <code>Dict of strings, optional</code>
        <p>Allows control of the types used in generated code with
        swagger-codegen's <code>--type-mappings</code> parameter. For example to
        use Java 8's LocalDateTime class:</p>
        <pre>
    language = "java",
    additional_properties = {
        "dateLibrary": "java8",
    },
    type_mappings = {
        "OffsetDateTime": "java.time.LocalDateTime",
    },</pre>
      </td>
    </tr>
  </tbody>
</table>

### Remote execution

[Remote execution CI](.github/workflows/remote.yml) runs a disposable NativeLink
worker on an internal Docker network, without a checkout mount. It builds the
Java consumer for a Windows target on Linux with an execution-platform JDK 17.
The first runner disables cache reads and local fallback. A different runner
restores the action cache, content store and verified worker distribution,
disables execution on the
server, and requires cache hits. Both compare the generated tree to the archive,
compile a model and execute it. This checks equivalent Linux x86-64 executors,
not cache sharing between different JDKs, OSes or architectures.

To test a **trusted, isolated** REAPI endpoint, run
`bash test/remote/check.sh execute grpc://127.0.0.1:50051`, then repeat with
`cache` instead of `execute`. Use only a private endpoint: the client uploads
the CLI, JDK, templates and schemas. The example cluster has no authentication
and must not be exposed publicly. CI blocks worker egress; remote `$ref` URLs
are not declared Bazel inputs. Vendor schema files and list them in `spec_refs`.

### Selecting a JDK

By default `openapi_gen` uses the configured Java runtime
(`--java_runtime_version`). When cross-compiling, the target JDK may not
run on the execution platform. Add `bazel_dep(name = "rules_java", version = "9.1.0")`
and set `java_runtime = "@rules_java//toolchains:current_java_runtime"` on
the rule to resolve the execution JDK (`--tool_java_runtime_version`).
To pin one target without changing other clients, use
`java_runtime = "@rules_java//toolchains:remotejdk_17"` instead.
Use a JDK compatible with your generator; the packager needs Java 11 or newer.

For custom generators, `deps` accepts Java targets exposing `JavaInfo`
or standalone JAR files. Include the generator's runtime dependencies.
