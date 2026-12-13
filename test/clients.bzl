"""Exercise the same generator options for every pinned CLI."""

load("//openapi:openapi.bzl", "openapi_gen")

def clients(name, cli, go = True):
    for suffix, options in [
        ("", {}),
        ("_java", {}),
        ("_java_feign", {"additional_properties": {"library": "feign"}}),
        ("_java_no_tests", {"system_properties": {"apiTests": "false", "modelTests": "false"}}),
        ("_java_bigdecimal", {"type_mappings": {"Integer": "java.math.BigDecimal"}}),
    ]:
        openapi_gen(
            tags = ["manual"] if not suffix and not go else [],
            name = name + suffix,
            language = "java" if suffix else "go",
            codegen_cli = cli,
            spec = "petstore.yaml",
            **options
        )
