"""Generate source archives with Swagger Codegen or OpenAPI Generator."""

load("@rules_java//java/common:java_common.bzl", "java_common")
load("@rules_java//java/common:java_info.bzl", "JavaInfo")
load(":extensions.bzl", "cli_repository")

_RUNTIME = "@bazel_tools//tools/jdk:runtime_toolchain_type"

def openapi_repositories(codegen_cli_version = "2.4.16", codegen_cli_sha256 = "154b5a37254a3021a8cb669a1c57af78b45bb97e89e0425e3f055b1c79f74a93", prefix = "io_bazel_rules_openapi", codegen_cli_provider = "swagger"):
    """Bazel 7 WORKSPACE entry point, including the original //external alias."""
    name = prefix + "_cli"
    cli_repository(name, codegen_cli_provider, codegen_cli_version, codegen_cli_sha256)
    native.bind(name = prefix + "/dependency/openapi-cli", actual = "@%s//file" % name)

def _pairs(values):
    return ",".join(["%s=%s" % (k, v) for k, v in values.items()])

def _impl(ctx):
    # Preserve --java_runtime_version unless the caller selects an execution JDK.
    runtime = ctx.attr.java_runtime[java_common.JavaRuntimeInfo] if ctx.attr.java_runtime else ctx.toolchains[_RUNTIME].java_runtime
    if runtime.version and runtime.version < 11:
        fail("openapi_gen requires Java 11 or newer, got %s" % runtime.version, attr = "java_runtime")
    cli = ctx.file.codegen_cli
    tree = ctx.actions.declare_directory(ctx.label.name)
    jars = depset(direct = [cli], transitive = [
        dep[JavaInfo].transitive_runtime_jars if JavaInfo in dep else dep.files
        for dep in ctx.attr.deps
    ], order = "preorder")
    args = ctx.actions.args()
    args.add_all(["-Duser.timezone=UTC", "-Dfile.encoding=UTF-8", "-Duser.language=en"])
    # The old Handlebars renderer reflects on java.util.Collections$EmptyMap.
    if cli.basename == "swagger-codegen-cli-3.0.0-rc1.jar":
        args.add("--add-opens=java.base/java.util=ALL-UNNAMED")
    separator = ";" if runtime.java_executable_exec_path.endswith(".exe") else ":"
    args.add_joined("-cp", jars, join_with = separator)
    properties = "-D"
    if "/swaggerv3/" in cli.path or "io_swagger_codegen_v3_swagger_codegen_cli" in cli.path:
        args.add_all(["io.swagger.codegen.v3.cli.SwaggerCodegen", "generate", "-l"])
    elif cli.basename.startswith("swagger-codegen-cli-"):
        args.add_all(["io.swagger.codegen.SwaggerCodegen", "generate", "-l"])
    else:
        args.add_all(["org.openapitools.codegen.OpenAPIGenerator", "generate", "--log-to-stderr", "-g"])
        if int(cli.basename.removeprefix("openapi-generator-cli-").split(".")[0]) >= 5:
            properties = "--global-property"
    args.add(ctx.attr.language)
    args.add("-i", ctx.file.spec)
    args.add("-o", tree.path)
    additional = dict(ctx.attr.additional_properties)
    if ctx.attr.language == "java":
        additional.setdefault("hideGenerationTimestamp", "true")
    for flag, value in [
        (properties, _pairs(ctx.attr.system_properties)),
        ("--additional-properties", _pairs(additional)),
        ("--type-mappings", _pairs(ctx.attr.type_mappings)),
        ("--import-mappings", ctx.attr.import_mappings),
        ("--api-package", ctx.attr.api_package),
        ("--model-package", ctx.attr.model_package),
        ("--invoker-package", ctx.attr.invoker_package),
    ]:
        if value:
            args.add(flag, value)
    templates = ctx.files.template_dir
    if templates:
        root = templates[0].path if templates[0].is_directory else templates[0].dirname
        if any([not f.path.startswith(root + "/") for f in templates[1:]]):
            fail("template_dir must contain files in one template directory")
        args.add("--template-dir", root)
    ctx.actions.run(
        mnemonic = "OpenApiGenerate",
        executable = runtime.java_executable_exec_path,
        arguments = [args],
        inputs = depset([ctx.file.spec] + ctx.files.spec_refs + templates, transitive = [jars, runtime.files]),
        outputs = [tree],
        toolchain = _RUNTIME,
    )
    ctx.actions.run(
        mnemonic = "OpenApiArchive",
        executable = runtime.java_executable_exec_path,
        arguments = ["-cp", ctx.file._archive.dirname, "Archive", tree.path, ctx.outputs.codegen.path],
        inputs = depset([tree, ctx.file._archive], transitive = [runtime.files]),
        outputs = [ctx.outputs.codegen],
        toolchain = _RUNTIME,
    )
    return [
        DefaultInfo(files = depset([ctx.outputs.codegen])),
        OutputGroupInfo(sources = depset([tree])),
    ]

openapi_gen = rule(
    implementation = _impl,
    toolchains = [_RUNTIME],
    attrs = {
        "java_runtime": attr.label(
            cfg = "exec",
            providers = [java_common.JavaRuntimeInfo],
            doc = "Execution JDK for generation and packaging. Defaults to the configured Java runtime.",
        ),
        "deps": attr.label_list(allow_files = [".jar"]),
        "spec": attr.label(mandatory = True, allow_single_file = [".json", ".yaml", ".yml"]),
        "spec_refs": attr.label_list(allow_files = [".json", ".yaml", ".yml"]),
        "template_dir": attr.label(allow_files = True),
        "language": attr.string(mandatory = True),
        "api_package": attr.string(),
        "invoker_package": attr.string(),
        "model_package": attr.string(),
        "additional_properties": attr.string_dict(),
        "system_properties": attr.string_dict(),
        "type_mappings": attr.string_dict(),
        "import_mappings": attr.string(),
        "_archive": attr.label(default = Label("//openapi:archive_tool"), cfg = "exec", allow_single_file = True),
        "codegen_cli": attr.label(
            cfg = "exec",
            default = Label("@io_bazel_rules_openapi_cli//file"),
            allow_single_file = True,
        ),
    },
    outputs = {"codegen": "%{name}_codegen.srcjar"},
)
