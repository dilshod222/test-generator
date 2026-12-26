// Telefon rasmlari 4-12 MB bo'ladi. Yuborishdan oldin brauzerning o'zida
// kichraytirib, JPEG qilib siqamiz: yuklash 5-10 baravar tezlashadi, server ham
// tezroq ishlaydi. 2400 px tekshirish uchun yetarli (sinovlarda 100% aniqlik).

const MAX_SIDE = 2400;
const JPEG_QUALITY = 0.88;
// Bundan kichik rasmlar (masalan, scanner PNG) o'zgarishsiz yuboriladi.
const SKIP_BELOW_BYTES = 700 * 1024;

function isZip(file) {
  return /\.(zip|rar)$/i.test(file.name) || file.type === "application/zip";
}

async function loadBitmap(file) {
  if (typeof createImageBitmap === "function") {
    try {
      // imageOrientation: telefon rasmidagi EXIF burilishini hisobga oladi.
      return await createImageBitmap(file, { imageOrientation: "from-image" });
    } catch {
      // Ba'zi eski brauzerlar parametrni qo'llamaydi — pastdagi usulga o'tamiz.
    }
  }

  return new Promise((resolve, reject) => {
    const url = URL.createObjectURL(file);
    const img = new Image();
    img.onload = () => {
      URL.revokeObjectURL(url);
      resolve(img);
    };
    img.onerror = () => {
      URL.revokeObjectURL(url);
      reject(new Error("Rasmni ochib bo'lmadi"));
    };
    img.src = url;
  });
}

function canvasToBlob(canvas) {
  return new Promise((resolve) => {
    canvas.toBlob((blob) => resolve(blob), "image/jpeg", JPEG_QUALITY);
  });
}

export async function compressImageFile(file) {
  if (isZip(file)) {
    return file;
  }

  const isImage = file.type.startsWith("image/") || /\.(jpe?g|png|webp|heic|heif)$/i.test(file.name);
  if (!isImage) {
    return file;
  }

  try {
    const bitmap = await loadBitmap(file);
    const width = bitmap.width;
    const height = bitmap.height;
    const longest = Math.max(width, height);

    if (longest <= MAX_SIDE && file.size <= SKIP_BELOW_BYTES && file.type !== "image/heic") {
      bitmap.close?.();
      return file;
    }

    const scale = Math.min(1, MAX_SIDE / longest);
    const canvas = document.createElement("canvas");
    canvas.width = Math.round(width * scale);
    canvas.height = Math.round(height * scale);

    const context = canvas.getContext("2d");
    context.imageSmoothingQuality = "high";
    context.drawImage(bitmap, 0, 0, canvas.width, canvas.height);
    bitmap.close?.();

    const blob = await canvasToBlob(canvas);
    if (!blob || blob.size >= file.size) {
      return file;
    }

    const baseName = file.name.replace(/\.[^.]+$/, "") || "rasm";
    return new File([blob], `${baseName}.jpg`, { type: "image/jpeg", lastModified: Date.now() });
  } catch {
    // Siqib bo'lmasa — asl faylni yuboramiz, server o'zi hal qiladi.
    return file;
  }
}

export async function compressImageFiles(files, onProgress) {
  const output = [];
  for (let index = 0; index < files.length; index += 1) {
    output.push(await compressImageFile(files[index]));
    onProgress?.(index + 1, files.length);
  }
  return output;
}
