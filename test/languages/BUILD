load("//openapi:openapi.bzl", "openapi_gen")

# The language smoke tests consume unpacked trees, not source archives.
[openapi_gen(
    name = language,
    codegen_cli = "@openapi_7//file",
    language = language,
    spec = "widgets.json",
    spec_refs = ["schemas/Widget.json"],
    tags = ["manual"],
) for language in ["go", "python", "typescript-fetch"]]
