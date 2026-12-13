load("//openapi:openapi.bzl", "openapi_gen")

load(":clients.bzl", "clients")

clients("petstore", "@io_bazel_rules_openapi_cli//file")
# This prerelease rejects Go; test.sh asserts the error explicitly.
clients("swagger_rc", "@swagger_rc//file", go = False)
clients("openapi_3", "@openapi_3//file")
clients("openapi_4", "@openapi_4//file")
clients("openapi_5", "@openapi_5//file")
clients("swagger_3", "@swagger_3//file")

openapi_gen(
    name = "petstore_scala_openapi_5",
    language = "scala-sttp",
    spec = "petstore.yaml",
    codegen_cli = "@openapi_5//file",
    additional_properties = {
        "jsonLibrary": "circe",
        "sttpClientVersion": "2.2.0"
    },
)

openapi_gen(
    name = "petstore_scala_openapi_4",
    language = "scala-sttp",
    spec = "petstore.yaml",
    codegen_cli = "@openapi_4//file",
    additional_properties = {
        "jsonLibrary": "circe",
        "sttpClientVersion": "2.2.0"
    },
)

alias(name = "petstore_java_swagger3", actual = ":swagger_3_java")