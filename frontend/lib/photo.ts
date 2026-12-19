// Decode with the same orientation rules as the preview, including on Safari.
export async function preparePhoto(file: File, camera: boolean): Promise<File> {
  if (file.size > 32 * 1024 * 1024)
    throw new Error("Daha düşük çözünürlükte bir fotoğraf çekin.");
  const url = URL.createObjectURL(file);
  const img = new Image();
  try {
    img.src = url;
    try {
      await img.decode();
    } catch {
      throw new Error(
        "Bu fotoğraf açılamadı. JPG veya PNG seçin ya da kameradan yeniden çekin.",
      );
    }
    const w = img.naturalWidth,
      h = img.naturalHeight;
    if (!camera && w * h > 25000000)
      throw new Error("25 megapiksel veya daha küçük bir fotoğraf seçin.");
    if (
      !camera &&
      !/\.hei[cf]$/i.test(file.name) &&
      w * h <= 12000000 &&
      Math.max(w, h) <= 4096
    )
      return file;
    // Keep the editing canvas within mobile memory limits and discard EXIF metadata.
    const scale = Math.min(1, 3200 / Math.max(w, h));
    const canvas = document.createElement("canvas");
    canvas.width = Math.max(1, Math.round(w * scale));
    canvas.height = Math.max(1, Math.round(h * scale));
    const ctx = canvas.getContext("2d");
    if (!ctx)
      throw new Error("Fotoğraf işlenemedi. Daha küçük bir fotoğraf seçin.");
    ctx.fillStyle = "#fff";
    ctx.fillRect(0, 0, canvas.width, canvas.height);
    ctx.drawImage(img, 0, 0, canvas.width, canvas.height);
    const blob = await new Promise<Blob | null>((resolve) =>
      canvas.toBlob(resolve, "image/jpeg", 0.92),
    );
    canvas.width = canvas.height = 0;
    if (!blob || blob.size > 10485760)
      throw new Error("Daha düşük çözünürlükte bir fotoğraf çekin.");
    return new File(
      [blob],
      (file.name.replace(/\.[^.]*$/, "") || "Ders-fotografi") + ".jpg",
      { type: "image/jpeg" },
    );
  } finally {
    URL.revokeObjectURL(url);
  }
}
