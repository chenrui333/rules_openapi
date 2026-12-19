# Changelog

## 0.1.0

First release of `rules_openapi`, [available on the Bazel Central Registry](https://registry.bazel.build/modules/rules_openapi/0.1.0).
The default generator remains Swagger Codegen 2.4.16. Bazel 7.7.3, 8.9.0 and
9.3.3 are tested with Bzlmod; use a full JDK 17 or 21. See the
[installation and migration guide](README.md#getting-started).

### Using the rules

- Install with Bzlmod and choose a checksum-pinned generator. Swagger Codegen
  2.4.16 remains the default. Bazel 7 WORKSPACE users can load `cli_repository`
  without first loading the Java rules. [#85](https://github.com/chenrui333/rules_openapi/pull/85), [#95](https://github.com/chenrui333/rules_openapi/pull/95)
- Select an execution JDK per client with `java_runtime`, or keep the configured
  runtime. The archive helper now compiles once per execution configuration.
  [#89](https://github.com/chenrui333/rules_openapi/pull/89), [#90](https://github.com/chenrui333/rules_openapi/pull/90)
- Declare referenced schemas and custom templates as inputs. Nested Mustache
  partials no longer depend on file order. Renamed CLI JARs can specify their
  provider and OpenAPI major version. [#85](https://github.com/chenrui333/rules_openapi/pull/85), [#91](https://github.com/chenrui333/rules_openapi/pull/91)

### Reproducibility and validation

- CLI downloads try a Maven Central mirror before the original endpoint and
  verify the same SHA-256 on both. Identical registrations share a download;
  conflicting registrations now fail. [#88](https://github.com/chenrui333/rules_openapi/pull/88), [#91](https://github.com/chenrui333/rules_openapi/pull/91)
- Generation no longer needs shell packaging tools. Source archives use stable
  timestamps and portable entry ordering, and reject unsafe links and names.
  [#85](https://github.com/chenrui333/rules_openapi/pull/85), [#93](https://github.com/chenrui333/rules_openapi/pull/93)
- Cross-compiling with an explicit execution JDK no longer requires a matching
  Java runtime for the target platform. NativeLink CI verifies remote execution
  and cache-only replay on separate runners. [#96](https://github.com/chenrui333/rules_openapi/pull/96)
- Packaging detects ambiguous portable paths. Generator dependency filegroups
  must contain only JARs; invalid Maven versions fail during registration.

### Compatibility coverage

- CI exercises Bazel 7–9, Linux, macOS and Windows. Downstream tests compile
  and run a Java model and check invalid specs, warm builds and incremental
  changes to referenced schemas. [#86](https://github.com/chenrui333/rules_openapi/pull/86), [#87](https://github.com/chenrui333/rules_openapi/pull/87), [#92](https://github.com/chenrui333/rules_openapi/pull/92)
- Added Go, Python and TypeScript checks for required and nullable fields in
  OpenAPI 3.1 models. OpenAPI Generator 7.28.0 still labels 3.1 support beta.
  [#94](https://github.com/chenrui333/rules_openapi/pull/94)
- Generated Python and TypeScript models run JSON round trips. The Java
  example tracks indirect schema changes and exercises two execution JDKs.
  [#97](https://github.com/chenrui333/rules_openapi/pull/97)
