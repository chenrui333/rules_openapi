import java.io.File;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.text.Normalizer;
import java.time.LocalDateTime;
import java.util.TreeMap;
import java.util.regex.Pattern;
import java.util.zip.ZipEntry;
import java.util.zip.ZipOutputStream;

/** Package a generated tree without host tools, filesystem order or mtimes. */
class Archive {
    private static final Pattern TRAILING = Pattern.compile("[ .]+(?=/|$)");

    public static void main(String[] args) throws IOException {
        Path root = Path.of(args[0]);
        // Sort portable entry names, not platform-specific Path objects.
        var entries = new TreeMap<String, Path>();
        var portable = new TreeMap<String, String>(String.CASE_INSENSITIVE_ORDER);
        try (var files = Files.walk(root)) {
            var paths = files.iterator();
            while (paths.hasNext()) {
                Path file = paths.next();
                // Bazel's symlink sandbox mirrors each file under the same exec path.
                if (Files.isSymbolicLink(file) && !file.toRealPath().endsWith(file)) {
                    throw new IOException("Unexpected link in generated sources: " + file);
                }
                if (file.equals(root)) {
                    continue;
                }
                String name = root.relativize(file).toString().replace(File.separatorChar, '/');
                // Never silently overwrite a different entry on extraction.
                String key = TRAILING.matcher(Normalizer.normalize(name, Normalizer.Form.NFC)).replaceAll("");
                String previous = portable.putIfAbsent(key, name);
                if (previous != null) {
                    throw new IOException("Conflicting archive paths: " + previous + " and " + name);
                }
                if (Files.isDirectory(file)) {
                    continue;
                }
                if (name.indexOf('\\') >= 0 || name.indexOf(':') >= 0 || !Files.isRegularFile(file)) {
                    throw new IOException("Non-portable generated file: " + name);
                }
                entries.put(name, file);
            }
        }
        try (var zip = new ZipOutputStream(Files.newOutputStream(Path.of(args[1])))) {
            for (var source : entries.entrySet()) {
                var entry = new ZipEntry(source.getKey());
                entry.setTimeLocal(LocalDateTime.of(1980, 1, 2, 0, 0));
                zip.putNextEntry(entry);
                Files.copy(source.getValue(), zip);
                zip.closeEntry();
            }
        }
    }
}
