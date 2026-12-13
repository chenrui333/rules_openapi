import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.time.LocalDateTime;
import java.util.zip.ZipEntry;
import java.util.zip.ZipOutputStream;

/** Package a generated tree without host tools, filesystem order or mtimes. */
class Archive {
    public static void main(String[] args) throws IOException {
        Path root = Path.of(args[0]);
        try (var files = Files.walk(root);
             var zip = new ZipOutputStream(Files.newOutputStream(Path.of(args[1])))) {
            for (Path file : files.filter(Files::isRegularFile).sorted().toArray(Path[]::new)) {
                var entry = new ZipEntry(root.relativize(file).toString().replace('\\', '/'));
                entry.setTimeLocal(LocalDateTime.of(1980, 1, 2, 0, 0));
                zip.putNextEntry(entry);
                Files.copy(file, zip);
                zip.closeEntry();
            }
        }
    }
}
