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

def _provider(ctx, cli):
    if ctx.attr.codegen_cli_provider:
        return ctx.attr.codegen_cli_provider
    if "/swaggerv3/" in cli.path or "io_swagger_codegen_v3_swagger_codegen_cli" in cli.path:
        return "swaggerv3"
    if cli.basename.startswith("swagger-codegen-cli-"):
        return "swagger"
    return "openapi"

def _template_root(files):
    if len(files) == 1 and files[0].is_directory:
        return files[0].path
    # A top-level template anchors the directory, independent of filegroup order.
    root = min([f.dirname for f in files])
    if any([f.is_directory or (f.dirname != root and not f.dirname.startswith(root + "/")) for f in files]):
        fail("Expected one directory or template files under a common top-level template", attr = "template_dir")
    return root or "."

def _runtime_jars(dep):
    if JavaInfo in dep:
        return dep[JavaInfo].transitive_runtime_jars

    # allow_files only requires one matching output from a filegroup.
    for file in dep.files.to_list():
        if file.is_directory or file.extension != "jar":
            fail("%s: expected a JAR, got %s" % (dep.label, file.short_path), attr = "deps")
    return dep.files

def _impl(ctx):
    # Preserve --java_runtime_version unless the caller selects an execution JDK.
    if ctx.attr.java_runtime:
        runtime = ctx.attr.java_runtime[java_common.JavaRuntimeInfo]
    elif ctx.toolchains[_RUNTIME]:
        runtime = ctx.toolchains[_RUNTIME].java_runtime
    else:
        fail("No target Java runtime; set java_runtime to an execution JDK such as @rules_java//toolchains:current_java_runtime", attr = "java_runtime")
    if runtime.version and runtime.version < 11:
        fail("openapi_gen requires Java 11 or newer, got %s" % runtime.version, attr = "java_runtime")
    cli = ctx.file.codegen_cli
    tree = ctx.actions.declare_directory(ctx.label.name)
    jars = depset(direct = [cli], transitive = [_runtime_jars(dep) for dep in ctx.attr.deps], order = "preorder")
    args = ctx.actions.args()
    args.add_all(["-Duser.timezone=UTC", "-Dfile.encoding=UTF-8", "-Duser.language=en"])
    # The old Handlebars renderer reflects on java.util.Collections$EmptyMap.
    if cli.basename == "swagger-codegen-cli-3.0.0-rc1.jar":
        args.add("--add-opens=java.base/java.util=ALL-UNNAMED")
    separator = ";" if runtime.java_executable_exec_path.endswith(".exe") else ":"
    args.add_joined("-cp", jars, join_with = separator)
    properties = "-D"
    provider = _provider(ctx, cli)
    if ctx.attr.openapi_major_version < 0 or (ctx.attr.openapi_major_version and provider != "openapi"):
        fail("Expected a positive major version for OpenAPI Generator only", attr = "openapi_major_version")
    if provider == "swaggerv3":
        args.add_all(["io.swagger.codegen.v3.cli.SwaggerCodegen", "generate", "-l"])
    elif provider == "swagger":
        args.add_all(["io.swagger.codegen.SwaggerCodegen", "generate", "-l"])
    else:
        args.add_all(["org.openapitools.codegen.OpenAPIGenerator", "generate", "--log-to-stderr", "-g"])
        if ctx.attr.system_properties:
            major = ctx.attr.openapi_major_version
            if not major:
                version = cli.basename.removeprefix("openapi-generator-cli-").split(".")[0]
                if not version.isdigit():
                    fail("Cannot infer the OpenAPI Generator version from %r; set openapi_major_version" % cli.basename, attr = "codegen_cli")
                major = int(version)
            if major >= 5:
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
    if ctx.attr.template_dir:
        if not templates:
            fail("Template target contains no files", attr = "template_dir")
        args.add("--template-dir", _template_root(templates))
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
    # An explicit execution JDK does not need a matching target JDK.
    toolchains = [config_common.toolchain_type(_RUNTIME, mandatory = False)],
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
        "codegen_cli_provider": attr.string(values = ["", "openapi", "swagger", "swaggerv3"]),
        "openapi_major_version": attr.int(),
        "codegen_cli": attr.label(
            cfg = "exec",
            default = Label("@io_bazel_rules_openapi_cli//file"),
            allow_single_file = True,
        ),
    },
    outputs = {"codegen": "%{name}_codegen.srcjar"},
)
