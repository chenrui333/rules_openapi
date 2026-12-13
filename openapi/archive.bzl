"""Compile the standalone packager once using only the execution JDK."""

_RUNTIME = "@bazel_tools//tools/jdk:runtime_toolchain_type"

def _compile(ctx):
    runtime = ctx.toolchains[_RUNTIME].java_runtime
    out = ctx.actions.declare_file("Archive.class")
    ctx.actions.run(
        mnemonic = "OpenApiCompileArchive",
        executable = runtime.java_executable_exec_path,
        arguments = [
            "-m", "jdk.compiler/com.sun.tools.javac.Main",
            "--release", "11", "-proc:none", "-d", out.dirname, ctx.file.src.path,
        ],
        inputs = depset([ctx.file.src], transitive = [runtime.files]),
        outputs = [out],
        toolchain = _RUNTIME,
    )
    return [DefaultInfo(files = depset([out]))]

archive_tool = rule(
    implementation = _compile,
    attrs = {"src": attr.label(allow_single_file = [".java"], mandatory = True)},
    toolchains = [_RUNTIME],
)
