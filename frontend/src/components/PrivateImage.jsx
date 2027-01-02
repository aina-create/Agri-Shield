import { useEffect, useState } from "react";
import { detectionsApi } from "../api/client";

export default function PrivateImage({
  imageUrl,
  alt = "Detection capture",
  className = "",
  fallbackText = "No image",
}) {
  const [imageState, setImageState] = useState({
    sourceUrl: "",
    objectUrl: "",
    failed: false,
  });

  useEffect(() => {
    if (!imageUrl) return undefined;

    let active = true;
    let createdUrl = "";

    detectionsApi
      .fetchImageBlob(imageUrl)
      .then((blob) => {
        if (!active) return;
        createdUrl = URL.createObjectURL(blob);
        setImageState({ sourceUrl: imageUrl, objectUrl: createdUrl, failed: false });
      })
      .catch(() => {
        if (!active) return;
        setImageState({ sourceUrl: imageUrl, objectUrl: "", failed: true });
      });

    return () => {
      active = false;
      if (createdUrl) {
        URL.revokeObjectURL(createdUrl);
      }
    };
  }, [imageUrl]);

  const objectUrl =
    imageUrl && imageState.sourceUrl === imageUrl && !imageState.failed
      ? imageState.objectUrl
      : "";

  if (!objectUrl) {
    return (
      <div className={`private-img-fallback ${className}`} role="img" aria-label={alt}>
        <span>{fallbackText}</span>
      </div>
    );
  }

  return <img className={className} src={objectUrl} alt={alt} />;
}
