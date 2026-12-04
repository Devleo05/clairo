import { useEffect, useState } from "react";
import Icon from "./Icon";

const previewMime: Record<string, string> = {
  pdf: "application/pdf", png: "image/png", jpg: "image/jpeg", jpeg: "image/jpeg", txt: "text/plain",
};

export default function SelectedFiles({ files }: { files: File[] }) {
  const [previews, setPreviews] = useState<{ file: File; url: string }[]>([]);
  useEffect(() => {
    const urls = files.flatMap((file) => {
      const type = previewMime[file.name.toLowerCase().split(".").at(-1) ?? ""];
      return type ? [{ file, url: URL.createObjectURL(file.slice(0, file.size, type)) }] : [];
    });
    // Blob URLs represent the current browser selection only.
    const frame = requestAnimationFrame(() => setPreviews(urls));
    return () => {
      cancelAnimationFrame(frame);
      urls.forEach(({ url }) => URL.revokeObjectURL(url));
    };
  }, [files]);

  if (!files.length) return null;
  return (
    <ul aria-label="Selected files" className="selected-files">
      {files.map((file, index) => {
        const preview = previews.find((item) => item.file === file);
        return <li key={`${file.name}-${index}`}>
          <Icon name="file-text" />
          <span className="mono file-name">{file.name}</span>
          {preview && (
            <a href={preview.url} target="_blank" rel="noreferrer" aria-label={`Preview ${file.name} in a new tab`}>Preview</a>
          )}
        </li>;
      })}
    </ul>
  );
}
