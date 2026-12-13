"""Pinned standalone CLI repositories for Bzlmod and WORKSPACE."""

load("@bazel_tools//tools/build_defs/repo:http.bzl", "http_file")

_ARTIFACTS = {
    "swagger": "io/swagger/swagger-codegen-cli",
    "swaggerv3": "io/swagger/codegen/v3/swagger-codegen-cli",
    "openapi": "org/openapitools/openapi-generator-cli",
}

def cli_repository(name, provider, version, sha256):
    if not sha256:
        fail("A CLI sha256 is required")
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
    for mod in ctx.modules:
        for cli in mod.tags.cli:
            cli_repository(cli.name, cli.provider, cli.version, cli.sha256)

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
