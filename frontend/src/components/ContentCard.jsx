import { useEffect, useRef } from "react";
import { motion } from "framer-motion";
import InteractionBar from "./InteractionBar";

const API_URL = import.meta.env.VITE_API_URL || "http://localhost:8000";

export default function ContentCard({
  item,
  index,
  observe,
  unobserve,
  onInteract,
}) {
  const cardRef = useRef(null);

  useEffect(() => {
    const el = cardRef.current;
    if (el) observe(el);
    return () => {
      if (el) unobserve(el);
    };
  }, [observe, unobserve]);

  const imageUrl = item.image_url.startsWith("http")
    ? item.image_url
    : `${API_URL}${item.image_url}`;

  return (
    <motion.div
      ref={cardRef}
      data-content-id={item.content_id}
      data-position={index}
      data-duration-ms={item.duration_sec * 1000}
      initial={{ opacity: 0, y: 20 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.3, delay: index * 0.05 }}
      className="bg-gray-900 rounded-xl overflow-hidden border border-gray-800"
    >
      <div className="relative">
        <img
          src={imageUrl}
          alt={item.title}
          className="w-full aspect-[16/9] object-cover"
          loading="lazy"
        />
        <span
          className="absolute top-3 left-3 px-2.5 py-1 rounded-full text-xs font-semibold text-white"
          style={{ backgroundColor: item.category_color }}
        >
          {item.category}
        </span>
        {item.reason === "exploration" && (
          <span className="absolute top-3 right-3 px-2 py-1 rounded-full text-xs bg-purple-600 text-white">
            Explorar
          </span>
        )}
      </div>

      <div className="p-4">
        <h3 className="font-semibold text-white text-sm leading-snug line-clamp-2">
          {item.title}
        </h3>
        <p className="text-gray-500 text-xs mt-1">
          {item.creator?.name} &middot; {item.duration_sec}s
        </p>

        <InteractionBar contentId={item.content_id} onInteract={onInteract} />
      </div>
    </motion.div>
  );
}
