import { useState } from "react";
import { motion } from "framer-motion";
import { AiOutlineHeart, AiFillHeart } from "react-icons/ai";
import { FiShare2, FiBookmark } from "react-icons/fi";
import { MdOutlineNotInterested } from "react-icons/md";

export default function InteractionBar({ contentId, onInteract }) {
  const [liked, setLiked] = useState(false);
  const [saved, setSaved] = useState(false);

  const handleAction = (type) => {
    if (type === "like") {
      setLiked((prev) => !prev);
      if (!liked) onInteract("like", contentId);
    } else if (type === "save") {
      setSaved((prev) => !prev);
      if (!saved) onInteract("save", contentId);
    } else {
      onInteract(type, contentId);
    }
  };

  const btnClass =
    "flex items-center gap-1.5 px-3 py-1.5 rounded-full text-sm transition-colors";

  return (
    <div className="flex items-center gap-2 mt-3">
      <motion.button
        whileTap={{ scale: 0.9 }}
        className={`${btnClass} ${
          liked
            ? "bg-red-500/20 text-red-400"
            : "bg-white/5 text-gray-400 hover:bg-white/10"
        }`}
        onClick={() => handleAction("like")}
      >
        {liked ? <AiFillHeart size={18} /> : <AiOutlineHeart size={18} />}
        <span>Me gusta</span>
      </motion.button>

      <motion.button
        whileTap={{ scale: 0.9 }}
        className={`${btnClass} bg-white/5 text-gray-400 hover:bg-white/10`}
        onClick={() => handleAction("share")}
      >
        <FiShare2 size={16} />
        <span>Compartir</span>
      </motion.button>

      <motion.button
        whileTap={{ scale: 0.9 }}
        className={`${btnClass} ${
          saved
            ? "bg-blue-500/20 text-blue-400"
            : "bg-white/5 text-gray-400 hover:bg-white/10"
        }`}
        onClick={() => handleAction("save")}
      >
        <FiBookmark size={16} />
        <span>Guardar</span>
      </motion.button>

      <motion.button
        whileTap={{ scale: 0.9 }}
        className={`${btnClass} bg-white/5 text-gray-400 hover:bg-red-500/10 hover:text-red-400`}
        onClick={() => handleAction("not_interested")}
      >
        <MdOutlineNotInterested size={16} />
      </motion.button>
    </div>
  );
}
