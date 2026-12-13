"""Pinned standalone CLI repositories for Bzlmod and WORKSPACE."""

load("@bazel_tools//tools/build_defs/repo:http.bzl", "http_file")

_ARTIFACTS = {
    "swagger": "io/swagger/swagger-codegen-cli",
    "swaggerv3": "io/swagger/codegen/v3/swagger-codegen-cli",
    "openapi": "org/openapitools/openapi-generator-cli",
}

def cli_repository(name, provider, version, sha256):
    if provider not in _ARTIFACTS:
        fail("Unknown CLI provider %r; expected one of %s" % (provider, _ARTIFACTS.keys()))
    if len(sha256) != 64 or not all([c in "0123456789abcdef" for c in sha256.lower().elems()]):
        fail("%s: expected a 64-digit hexadecimal SHA-256" % name)
    if not version or version in [".", ".."] or not all([c.isalnum() or c in "._+-" for c in version.elems()]):
        fail("%s: expected a Maven version, got %r" % (name, version))
    artifact = _ARTIFACTS[provider]
    jar = "%s-%s.jar" % (artifact.split("/")[-1], version)
    path = "%s/%s/%s" % (artifact, version, jar)
    http_file(
        name = name,
        urls = [
            "https://maven-central.storage-download.googleapis.com/maven2/" + path,
            "https://repo.maven.apache.org/maven2/" + path,
        ],
        downloaded_file_path = provider + "/" + jar,
        sha256 = sha256,
    )

def _impl(ctx):
    # Extension repositories share one namespace across the dependency graph.
    requests = {}
    for mod in ctx.modules:
        for cli in mod.tags.cli:
            pin = (cli.provider, cli.version, cli.sha256.lower())
            if cli.name in requests:
                previous, owner = requests[cli.name]
                if previous != pin:
                    fail("Conflicting CLI pins for %r in %s and %s; use distinct repository names" % (cli.name, owner, mod.name))
            else:
                requests[cli.name] = (pin, mod.name)
    for name, (pin, _) in requests.items():
        cli_repository(name, *pin)
    return ctx.extension_metadata(reproducible = True)

generators = module_extension(
    implementation = _impl,
    tag_classes = {
        "cli": tag_class(attrs = {
            "name": attr.string(mandatory = True),
            "provider": attr.string(values = _ARTIFACTS.keys(), mandatory = True),
            "version": attr.string(mandatory = True),
            "sha256": attr.string(mandatory = True),
        }),
    },
)
